# -*- coding: utf-8 -*-
"""对比大文本的行差异、首屏、导航、滚动、模式切换、回滚与资源释放。"""

import argparse
from datetime import datetime, timezone
import gc
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter, process_time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, Qt, qVersion
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit.code_editor import DiffEditor
from InstructionX_UIKit.code_editor.diff_editor import diff_opcodes, stats_from_opcodes
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


def documents(count: int, changes: int):
    """固定数量的分散修改，另含一次插入和一次删除，保留尾换行。"""
    old = [f"字段_{i:06d} = 原值_{i % 211:03d}" for i in range(count)]
    new = old.copy()
    stride = count // (changes + 3)
    for i in range(1, changes + 1):
        new[i * stride] = new[i * stride].replace("原值", "新值")
    del new[(changes + 1) * stride]
    new.insert((changes + 2) * stride, "独立新增的文本行")
    return "\n".join(old) + "\n", "\n".join(new) + "\n"


def timed(operation):
    start = perf_counter()
    cpu = process_time()
    operation()
    elapsed = perf_counter() - start
    QCoreApplication.processEvents()
    return {"call_ms": elapsed * 1000, "including_events_ms": (perf_counter() - start) * 1000,
            "cpu_ms": (process_time() - cpu) * 1000}


def scroll(editor, steps, other=None):
    bar = editor.text_area().verticalScrollBar()
    assert bar.maximum() > 0
    times = []
    for i in range(steps):
        pos = round(bar.maximum() * i / (steps - 1))
        times.append(timed(lambda: bar.setValue(pos))["including_events_ms"])
        if other is not None:
            assert other.text_area().verticalScrollBar().value() == bar.value()
    return {"steps": steps, "p95_ms": float(np.percentile(times, 95)),
            "p99_ms": float(np.percentile(times, 99)), "max_ms": max(times),
            "samples_ms": times}


def measure(old, new, args):
    app = QApplication.instance()
    stats = {"widgets_before": len(app.allWidgets())}

    def sample(stage):
        if args.resources:
            from tests.perf.run_realtime import process_sample
            stats[stage] = process_sample()

    sample("before")
    diff = DiffEditor()
    diff.setAttribute(Qt.WA_ShowWithoutActivating)
    diff.setWindowFlag(Qt.WindowTransparentForInput)
    diff.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    diff.resize(1200, 800)
    diff.show()
    app.processEvents()
    assert diff.isVisible()
    try:
        stats["load"] = timed(lambda: diff.set_documents(old, new))
        sample("loaded")
        assert diff.old_text() == old and diff.new_text() == new
        assert diff.hunk_count() == args.changes + 2
        assert (diff._adds, diff._dels) == (args.changes + 1, args.changes + 1)
        stats["hunks"] = diff.hunk_count()
        left, right = diff.side_editors()
        assert left.text_area().isReadOnly() and right.text_area().isReadOnly()
        assert left.text_area().blockCount() == right.text_area().blockCount() == args.lines + 2
        assert diff.side_line_labels()[0].count(None) == 1
        stats["side_scroll"] = scroll(left, args.steps, other=right)
        stats["navigate"] = timed(diff.next_hunk)
        assert diff.current_hunk() == 1
        assert left.text_area().textCursor().blockNumber() == diff._hunks[1].side_line
        stats["inline"] = timed(lambda: diff.set_view_mode("inline"))
        inline = diff.inline_editor()
        assert inline.text_area().isReadOnly()
        assert inline.text_area().blockCount() == args.lines + args.changes + 2
        assert inline.text_area().textCursor().blockNumber() == diff._hunks[1].inline_line
        assert diff.inline_prefixes().count("+") == args.changes + 1
        stats["inline_scroll"] = scroll(inline, args.steps)
        sample("both_modes")
        stats["side_again"] = timed(lambda: diff.set_view_mode("side-by-side"))
        assert diff.current_hunk() == 1
        changed = []
        diff.hunk_reverted.connect(changed.append)
        stats["revert"] = timed(lambda: diff.revert_hunk(1))
        assert changed == [1] and diff.hunk_count() == args.changes + 1
        expected = new.split("\n")
        line = 2 * (args.lines // (args.changes + 3))
        expected[line] = expected[line].replace("新值", "原值")
        assert diff.new_text() == "\n".join(expected)
        sample("reverted")
        stats["replace"] = timed(lambda: diff.set_documents("甲\n", "甲\n"))
        assert diff.hunk_count() == 0 and diff.current_hunk() == -1
        for ed in (left, right, diff.inline_editor()):
            assert ed.text() == "甲\n"
            assert not ed.region_manager()._custom.get("diff_char")
    finally:
        diff.close()
        diff.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        gc.collect()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    stats["released"] = not isValid(diff)
    stats["widgets_after"] = len(app.allWidgets())
    sample("after")
    assert stats["released"] and stats["widgets_after"] == stats["widgets_before"]
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lines", type=int, default=200_000)
    parser.add_argument("--changes", type=int, default=20)
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--no-resources", action="store_false", dest="resources",
                        help="只检查功能、计时与控件释放，不采样进程资源")
    parser.add_argument("--output", type=Path, default=ROOT / "temp/diff-editor.json")
    args = parser.parse_args()
    if (args.steps < 2 or args.cycles < 1 or args.changes < 2
            or args.lines < max(200, 4 * (args.changes + 3))):
        parser.error("至少 2 处修改、2 步滚动、1 轮对比和 200 行，修改间隔至少四行")
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    app.setQuitOnLastWindowClosed(False)
    old, new = documents(args.lines, args.changes)
    start = perf_counter()
    ops = diff_opcodes(old.split("\n"), new.split("\n"))
    model_ms = (perf_counter() - start) * 1000
    assert stats_from_opcodes(ops) == (args.changes + 1, args.changes + 1)
    report = {
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "os": platform.platform(), "python": platform.python_version(), "qt": qVersion(),
        "time": datetime.now(timezone.utc).isoformat(), "qpa": app.platformName(),
        "lines": args.lines, "changes": args.changes, "steps": args.steps,
        "cycles": args.cycles, "model_ms": model_ms, "results": [],
        "resources": args.resources,
        "scope": ("同步 API、一次事件处理、进程与 Qt 对象计数，不测外部呈现"
                  if args.resources else "同步 API、一次事件处理与控件释放，不采样进程资源和外部呈现"),
        "status": "incomplete",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def save():
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                               encoding="utf-8")

    save()
    for i in range(args.cycles):
        result = measure(old, new, args)
        report["results"].append(result)
        save()
        print(f"第 {i + 1} 轮，载入 {result['load']['call_ms']:.2f} 毫秒，"
              f"导航 {result['navigate']['call_ms']:.2f} 毫秒，"
              f"还原 {result['revert']['call_ms']:.2f} 毫秒，"
              f"并排滚动 P95 {result['side_scroll']['p95_ms']:.2f} 毫秒", flush=True)
    report["status"] = "functional_pass"
    save()


if __name__ == "__main__":
    with checked_callbacks():
        main()
