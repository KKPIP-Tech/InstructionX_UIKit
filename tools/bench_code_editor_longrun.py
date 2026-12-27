# -*- coding: utf-8 -*-
"""CodeEditor 大文件重复生命周期基准。

脚本只生成基准文本，不属于 UIKit 运行时，也不向组件或 Demo 写入业务数据。
它覆盖大文件重复载入、滚动、替换、事件处理和销毁重建，结果用于识别
长期运行中的墙钟、CPU、Python 分配和 QWidget 残留。offscreen 结果不能替代
真实窗口帧率、输入法和显示器合成证据。
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
import time
import tracemalloc
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from InstructionX_UIKit.code_editor import CodeEditor


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 CodeEditor 长期生命周期基准")
    parser.add_argument("--lines", type=int, default=200_000)
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--scroll-steps", type=int, default=60)
    return parser


def _close_editor(app: QApplication, editor: CodeEditor) -> bool:
    """关闭并处理延迟删除，返回 Qt 对象是否已失效。"""
    editor.close()
    editor.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    released = not isValid(editor)
    del editor
    gc.collect()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    return released


def main() -> int:
    args = _parser().parse_args()
    if args.lines <= 0 or args.cycles <= 0 or args.scroll_steps <= 0:
        raise SystemExit("lines、cycles 和 scroll-steps 必须为正数")

    app = QApplication.instance() or QApplication([])
    text = "".join(
        f"line_{index:06d} = value_{index % 1000:03d}\n"
        for index in range(args.lines)
    )
    replacement = text.replace("value_001", "updated_001", 1)
    baseline_widgets = len(app.allWidgets())
    cycles: list[dict[str, object]] = []
    tracemalloc.start()
    total_wall_start = time.perf_counter()
    total_cpu_start = time.process_time()

    for cycle in range(args.cycles):
        editor = CodeEditor()
        editor.resize(1200, 800)
        editor.set_language("plain")
        load_wall_start = time.perf_counter()
        load_cpu_start = time.process_time()
        editor.set_text(text)
        load_cpu = time.process_time() - load_cpu_start
        load_wall = time.perf_counter() - load_wall_start
        app.processEvents()

        scroll_bar = editor.text_area().verticalScrollBar()
        maximum = scroll_bar.maximum()
        scroll_wall_start = time.perf_counter()
        scroll_cpu_start = time.process_time()
        for step in range(args.scroll_steps):
            value = maximum * step // max(1, args.scroll_steps - 1)
            scroll_bar.setValue(value)
            app.processEvents()
        scroll_cpu = time.process_time() - scroll_cpu_start
        scroll_wall = time.perf_counter() - scroll_wall_start

        replace_wall_start = time.perf_counter()
        editor.set_text(replacement)
        app.processEvents()
        replace_wall = time.perf_counter() - replace_wall_start
        timer_count = len(editor.findChildren(QTimer))
        block_count = editor.text_area().document().blockCount()
        released = _close_editor(app, editor)
        cycles.append(
            {
                "cycle": cycle + 1,
                "document_blocks": block_count,
                "load_wall_seconds": round(load_wall, 6),
                "load_cpu_seconds": round(load_cpu, 6),
                "scroll_wall_seconds": round(scroll_wall, 6),
                "scroll_cpu_seconds": round(scroll_cpu, 6),
                "replace_wall_seconds": round(replace_wall, 6),
                "editor_timer_count_before_close": timer_count,
                "editor_wrapper_released": released,
                "widgets_after_close_delta": len(app.allWidgets()) - baseline_widgets,
            }
        )

    total_cpu = time.process_time() - total_cpu_start
    total_wall = time.perf_counter() - total_wall_start
    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    report = {
        "lines": args.lines,
        "cycles": args.cycles,
        "scroll_steps": args.scroll_steps,
        "total_wall_seconds": round(total_wall, 6),
        "total_cpu_seconds": round(total_cpu, 6),
        "python_current_bytes": current_bytes,
        "python_peak_bytes": peak_bytes,
        "python_peak_mib": round(peak_bytes / 1024 / 1024, 3),
        "baseline_widget_count": baseline_widgets,
        "final_widget_count_delta": len(app.allWidgets()) - baseline_widgets,
        "all_editor_wrappers_released": all(
            bool(cycle["editor_wrapper_released"]) for cycle in cycles
        ),
        "cycles_report": cycles,
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
