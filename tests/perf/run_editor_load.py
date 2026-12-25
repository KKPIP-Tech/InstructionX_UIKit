# -*- coding: utf-8 -*-
"""分批载入基准。分开记录 API 调用、事件循环、定时器间隔、完成和回滚。"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, Qt, QTimer, qVersion
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit.code_editor import CodeEditor, DiffEditor
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import passive, dispose
from tests.perf.run_diff_editor import documents, timed


def series(samples):
    assert samples
    return {
        "n": len(samples),
        "p95_ms": float(np.percentile(samples, 95)),
        "p99_ms": float(np.percentile(samples, 99)),
        "max_ms": max(samples),
        "over_100ms": sum(t >= 100 for t in samples),
        "samples_ms": samples,
    }


def measure(editor, text, changed, args):
    """测到旧文档全部释放后的首个定时器事件，保留完成通知前后的长间隔。"""
    app = QApplication.instance()
    errors, completed = [], []
    previous = editor.findChildren(QTextDocument)
    released = None
    expected_docs = 1 if isinstance(editor, CodeEditor) else 3
    links = (editor.load_failed.connect(errors.append),
             editor.load_cancelled.connect(lambda: errors.append("任务意外取消")),
             editor.load_finished.connect(lambda: completed.append(perf_counter())))
    elapsed = []
    ticks = []
    timer = QTimer(editor)
    timer.setTimerType(Qt.PreciseTimer)
    timer.setInterval(4)
    timer.timeout.connect(lambda: ticks.append(perf_counter()))
    timer.start()
    app.processEvents()
    start = perf_counter()
    ticks[:] = [start]
    try:
        if isinstance(editor, CodeEditor):
            editor.set_text_async(text)
        else:
            editor.set_documents_async(text, changed)
        submitted = perf_counter()
        assert editor.is_loading()
        while released is None or ticks[-1] < released:
            assert not errors, errors
            before = perf_counter()
            assert before - start < 90, "分批载入超时"
            app.processEvents(QEventLoop.WaitForMoreEvents)
            elapsed.append((perf_counter() - before) * 1000)
            if completed and released is None:
                assert perf_counter() - completed[0] < 2, "旧文档超时未释放"
                if (not any(isValid(doc) for doc in previous)
                        and len(editor.findChildren(QTextDocument)) == expected_docs):
                    released = perf_counter()
        assert len(completed) == 1 and not editor.is_loading()
        gaps = [(right - left) * 1000 for left, right in zip(ticks, ticks[1:])]
        assert len(gaps) >= 2, "载入期间没有处理定时器事件"
        result = {
            "request_ms": (submitted - start) * 1000,
            "finished_ms": (completed[0] - start) * 1000,
            "released_ms": (released - start) * 1000,
            "through_next_tick_ms": (ticks[-1] - start) * 1000,
            "events": series(elapsed), "heartbeat": series(gaps),
        }
    finally:
        timer.stop()
        timer.deleteLater()
        for link in links:
            editor.disconnect(link)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    docs = editor.findChildren(QTextDocument)
    if isinstance(editor, CodeEditor):
        assert editor.text() == text and len(docs) == 1
        assert editor.text_area().blockCount() == args.lines + 1
        editor.text_area().textCursor().insertText("输入")
        assert editor.text().startswith("输入")
        editor.text_area().undo()
        assert editor.text() == text
    else:
        assert editor.old_text() == text and editor.new_text() == changed and len(docs) == 3
        assert editor.hunk_count() == args.changes + 2 and editor.current_hunk() == 0
        for ed in editor.side_editors():
            assert ed.text_area().blockCount() == args.lines + 2
            assert ed.text_area().textCursor().blockNumber() == editor._hunks[0].side_line
        editor.next_hunk()
        editor.set_view_mode("inline")
        app.processEvents()
        inline = editor.inline_editor().text_area()
        assert inline.blockCount() == args.lines + args.changes + 2
        assert inline.textCursor().blockNumber() == editor._hunks[1].inline_line
        editor.set_view_mode("side-by-side")
        app.processEvents()
        result["revert"] = timed(lambda: editor.revert_hunk(1))
        assert editor.hunk_count() == args.changes + 1
        expected = changed.split("\n")
        index = 2 * (args.lines // (args.changes + 3))
        expected[index] = expected[index].replace("新值", "原值")
        assert editor.new_text() == "\n".join(expected)
    result["documents"] = len(docs)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lines", type=int, default=200000)
    parser.add_argument("--changes", type=int, default=20)
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--editor", choices=["code", "diff", "both"], default="both")
    parser.add_argument("--output", type=Path, default=ROOT / "temp/editor-load.json")
    args = parser.parse_args()
    if args.changes < 2 or args.lines < max(5000, 4 * (args.changes + 3)) or args.cycles < 1:
        parser.error("至少 5000 行、2 处修改、1 轮，修改间隔至少四行")
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    old, new = documents(args.lines, args.changes)
    data = {
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(),
        "os": platform.platform(), "python": platform.python_version(),
        "qpa": app.platformName(), "lines": args.lines,
        "changes": args.changes, "cycles": args.cycles,
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "scope": "分批请求至旧文档销毁后的首次四毫秒定时器通知。含平台调度等待，不测显示呈现和进程资源。",
        "windows": {}, "results": [], "status": "incomplete",
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)

    def save():
        args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    with checked_callbacks():
        for name, cls in (("code", CodeEditor), ("diff", DiffEditor)):
            if args.editor not in (name, "both"):
                continue
            before = len(app.allWidgets())
            ed = cls()
            passive(ed)
            ed.resize(1200, 800)
            ed.show()
            try:
                if app.platformName() not in ("offscreen", "minimal"):
                    assert QTest.qWaitForWindowExposed(ed, 4000)
                QTest.qWait(35)
                data["windows"][name] = {"size": ed.size().toTuple(), "dpr": ed.devicePixelRatioF()}
                for i in range(args.cycles):
                    row = measure(ed, old, new, args)
                    row.update(editor=name, cycle=i + 1)
                    data["results"].append(row)
                    revert = f"，回滚 {row['revert']['call_ms']:.2f} 毫秒" if "revert" in row else ""
                    label = "代码编辑器" if name == "code" else "差异编辑器"
                    print(f"{label} 第 {i + 1} 轮，载入 {row['finished_ms']:.2f} 毫秒，"
                          f"最长事件循环 {row['events']['max_ms']:.2f} 毫秒，"
                          f"最长定时器间隔 {row['heartbeat']['max_ms']:.2f} 毫秒{revert}", flush=True)
                    save()
            finally:
                dispose(ed)
            assert not isValid(ed) and len(app.allWidgets()) == before
            data["windows"][name]["released"] = True
    data["status"] = "functional_pass"
    data["intervals_below_100ms"] = all(
        row[key]["max_ms"] < 100 for row in data["results"] for key in ("events", "heartbeat"))
    save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
