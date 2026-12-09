# -*- coding: utf-8 -*-
"""DockManager 复杂布局基线脚本。

脚本只生成临时面板和标签，用于测量 20 个面板的布局保存与恢复，不属于
UIKit 运行时，也不包含 Demo 业务内容。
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

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

from InstructionX_UIKit import DockManager, DockPanelSpec


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 DockManager 复杂布局基线")
    parser.add_argument("--panels", type=int, default=20)
    parser.add_argument("--cycles", type=int, default=30)
    return parser


def main() -> int:
    args = _parser().parse_args()
    if args.panels < 2 or args.cycles <= 0:
        raise SystemExit("panels 至少为 2，cycles 必须为正数")

    app = QApplication.instance() or QApplication([])
    window = QMainWindow()
    manager = DockManager(window, "benchmark")
    tracemalloc.start()
    build_wall_start = time.perf_counter()
    build_cpu_start = time.process_time()
    for index in range(args.panels):
        area = ("left", "right", "top", "bottom")[index % 4]
        manager.add_panel(
            DockPanelSpec(
                f"panel-{index}",
                f"面板 {index}",
                owner="benchmark",
                area=area,
            ),
            QLabel(f"内容 {index}"),
        )
    for index in range(1, args.panels):
        orientation = "vertical" if index % 2 else "horizontal"
        manager.split_panel(f"panel-{index}", "panel-0", orientation)
    snapshot = manager.save_layout()
    build_cpu = time.process_time() - build_cpu_start
    build_wall = time.perf_counter() - build_wall_start

    window.show()
    app.processEvents()
    restore_wall_start = time.perf_counter()
    restore_cpu_start = time.process_time()
    diagnostics = ()
    for _ in range(args.cycles):
        diagnostics = manager.restore_layout(snapshot)
        app.processEvents()
    restore_cpu = time.process_time() - restore_cpu_start
    restore_wall = time.perf_counter() - restore_wall_start
    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    window.close()
    app.processEvents()

    report = {
        "panels": args.panels,
        "restore_cycles": args.cycles,
        "diagnostics": list(diagnostics),
        "build_wall_seconds": round(build_wall, 6),
        "build_cpu_seconds": round(build_cpu, 6),
        "restore_wall_seconds": round(restore_wall, 6),
        "restore_cpu_seconds": round(restore_cpu, 6),
        "restore_wall_ms_per_cycle": round(
            restore_wall * 1000 / args.cycles, 6
        ),
        "python_current_bytes": current_bytes,
        "python_peak_bytes": peak_bytes,
        "python_peak_mib": round(peak_bytes / 1024 / 1024, 3),
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not diagnostics else 1


if __name__ == "__main__":
    raise SystemExit(main())
