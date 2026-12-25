# -*- coding: utf-8 -*-
"""DataGrid 大数据量滚动基线脚本。

脚本只生成临时基准数据，不参与 UIKit 运行时，也不把数据写入组件或 Demo。
输出包含模型构建、离屏滚动处理和 Python 分配峰值，供后续优化对比。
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

from InstructionX_UIKit import DataColumn, DataModel
from InstructionX_UIKit.components import DataGrid


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 DataGrid 大数据量基线")
    parser.add_argument("--rows", type=int, default=100_000)
    parser.add_argument("--scroll-steps", type=int, default=120)
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.rows <= 0 or args.scroll_steps <= 0:
        raise SystemExit("rows 和 scroll-steps 必须为正数")

    app = QApplication.instance() or QApplication([])
    tracemalloc.start()
    build_wall_start = time.perf_counter()
    build_cpu_start = time.process_time()
    rows = [
        [f"row-{index}", index, index * 2, f"group-{index % 10}"]
        for index in range(args.rows)
    ]
    model = DataModel(
        [
            DataColumn("id", "ID"),
            DataColumn("value", "值"),
            DataColumn("double", "两倍值"),
            DataColumn("group", "分组"),
        ],
        rows,
    )
    build_cpu = time.process_time() - build_cpu_start
    build_wall = time.perf_counter() - build_wall_start

    grid = DataGrid(model=model)
    grid.resize(960, 720)
    grid.show()
    app.processEvents()
    scroll_bar = grid.verticalScrollBar()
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
    grid.close()
    app.processEvents()

    report = {
        "rows": args.rows,
        "columns": 4,
        "scroll_steps": args.scroll_steps,
        "scrollbar_maximum": maximum,
        "build_wall_seconds": round(build_wall, 6),
        "build_cpu_seconds": round(build_cpu, 6),
        "scroll_wall_seconds": round(scroll_wall, 6),
        "scroll_cpu_seconds": round(scroll_cpu, 6),
        "scroll_wall_ms_per_step": round(scroll_wall * 1000 / args.scroll_steps, 6),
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
