# -*- coding: utf-8 -*-
"""CodeEditor 大文件离屏基线脚本。

脚本只生成基准文本，不属于 UIKit 运行时，也不向组件或 Demo 写入业务数据。
输出用于比较文档载入、首帧事件处理、滚动和 Python 分配峰值。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import tracemalloc
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.code_editor import CodeEditor


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 CodeEditor 大文件基线")
    parser.add_argument("--lines", type=int, default=200_000)
    parser.add_argument("--scroll-steps", type=int, default=60)
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.lines <= 0 or args.scroll_steps <= 0:
        raise SystemExit("lines 和 scroll-steps 必须为正数")

    app = QApplication.instance() or QApplication([])
    text = "".join(
        f"line_{index:06d} = value_{index % 1000}\n"
        for index in range(args.lines)
    )
    editor = CodeEditor()
    editor.resize(1200, 800)
    editor.set_language("plain")

    tracemalloc.start()
    load_wall_start = time.perf_counter()
    load_cpu_start = time.process_time()
    editor.set_text(text)
    load_cpu = time.process_time() - load_cpu_start
    load_wall = time.perf_counter() - load_wall_start

    first_frame_wall_start = time.perf_counter()
    app.processEvents()
    first_frame_wall = time.perf_counter() - first_frame_wall_start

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

    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    editor.close()
    app.processEvents()

    report = {
        "lines": args.lines,
        "scroll_steps": args.scroll_steps,
        "document_blocks": editor.text_area().document().blockCount(),
        "load_wall_seconds": round(load_wall, 6),
        "load_cpu_seconds": round(load_cpu, 6),
        "first_frame_wall_seconds": round(first_frame_wall, 6),
        "scroll_wall_seconds": round(scroll_wall, 6),
        "scroll_cpu_seconds": round(scroll_cpu, 6),
        "scroll_wall_ms_per_step": round(
            scroll_wall * 1000 / args.scroll_steps, 6
        ),
        "python_current_bytes": current_bytes,
        "python_peak_bytes": peak_bytes,
        "python_peak_mib": round(peak_bytes / 1024 / 1024, 3),
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
