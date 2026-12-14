# -*- coding: utf-8 -*-
"""DataGrid 大数据量滚动与生命周期基线。

脚本中的行数据只属于测试证据。DataGrid 仍然只消费调用方提供的
``QAbstractItemModel``，不生成或解释任何业务数据。

默认使用离屏平台，``--windowed`` 用于真实窗口短测。结果中的滚动耗时
和 ``grab`` 数据属于诊断证据，不能单独替代真实呈现帧率门禁。
"""

from __future__ import annotations

import argparse
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "perf"))

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel
from PySide6.QtWidgets import QApplication, QMainWindow

from InstructionX_UIKit import DataColumn, DataModel
from InstructionX_UIKit.components import DataGrid
from InstructionX_UIKit.theme import ThemeManager
from run_realtime import process_sample


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=100_000)
    parser.add_argument("--steps", type=int, default=120)
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--proxy", action="store_true")
    parser.add_argument("--source-sha")
    args = parser.parse_args()
    if args.rows <= 0 or args.steps < 2 or args.cycles <= 0:
        parser.error("rows 必须大于 0，steps 至少为 2，cycles 必须大于 0")
    if args.width <= 0 or args.height <= 0:
        parser.error("width 和 height 必须大于 0")
    return args


def build_model(rows: int) -> DataModel:
    """生成仅供基线使用的固定宽度测试行。"""
    columns = [
        DataColumn("id", "编号"),
        DataColumn("name", "名称"),
        DataColumn("value", "数值"),
        DataColumn("status", "状态"),
        DataColumn("detail", "说明"),
    ]
    data = (
        (index, f"记录 {index:06d}", index * 0.125,
         "正常" if index % 7 else "关注", f"测试行 {index}")
        for index in range(rows)
    )
    return DataModel(columns, data)


def collect_scroll_samples(app: QApplication, grid: DataGrid,
                           steps: int, cycles: int) -> dict:
    scrollbar = grid.verticalScrollBar()
    maximum = scrollbar.maximum()
    samples: list[float] = []
    grabs: list[dict[str, object]] = []
    positions: list[int] = []
    for cycle in range(cycles):
        sequence = range(steps) if cycle % 2 == 0 else range(steps - 1, -1, -1)
        for step in sequence:
            value = round(maximum * step / (steps - 1))
            started = time.perf_counter()
            scrollbar.setValue(value)
            grid.viewport().update()
            app.processEvents()
            image = grid.viewport().grab()
            elapsed = (time.perf_counter() - started) * 1000
            samples.append(elapsed)
            positions.append(scrollbar.value())
            if step in (0, steps - 1):
                grabs.append({
                    "cycle": cycle + 1,
                    "step": step,
                    "position": scrollbar.value(),
                    "width": image.width(),
                    "height": image.height(),
                    "has_alpha": image.hasAlphaChannel(),
                })
    return {
        "count": len(samples),
        "mean_ms": sum(samples) / len(samples),
        "min_ms": min(samples),
        "max_ms": max(samples),
        "p95_ms": percentile(samples, 95),
        "p99_ms": percentile(samples, 99),
        "first_position": positions[0],
        "last_position": positions[-1],
        "grab_samples": grabs,
    }


def percentile(values: list[float], percentile_value: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * percentile_value / 100.0
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def main() -> int:
    args = parse_args()
    if not args.windowed and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    source_model = build_model(args.rows)
    model = source_model
    proxy = None
    if args.proxy:
        proxy = QSortFilterProxyModel()
        proxy.setDynamicSortFilter(True)
        proxy.setFilterKeyColumn(1)
        proxy.setFilterRegularExpression("记录")
        proxy.setSourceModel(source_model)
        model = proxy
    window = QMainWindow()
    window.setWindowTitle("DataGrid 性能基线")
    grid = DataGrid(model=model)
    grid.set_frozen_columns([0])
    grid.resize(args.width, args.height)
    window.setCentralWidget(grid)
    window.resize(args.width, args.height)
    window.show()
    app.processEvents()

    before_resources = process_sample()
    before_widgets = len(QApplication.allWidgets())
    started = time.perf_counter()
    metrics = collect_scroll_samples(app, grid, args.steps, args.cycles)
    elapsed = time.perf_counter() - started
    after_resources = process_sample()
    after_widgets = len(QApplication.allWidgets())
    index = model.index(model.rowCount(QModelIndex()) - 1, 0)
    metrics.update({
        "source_rows": args.rows,
        "rows": model.rowCount(QModelIndex()),
        "columns": model.columnCount(QModelIndex()),
        "scroll_maximum": grid.verticalScrollBar().maximum(),
        "last_row_valid": index.isValid(),
        "elapsed_seconds": elapsed,
        "windowed": bool(args.windowed),
        "proxy": bool(args.proxy),
        "widget_count_before": before_widgets,
        "widget_count_after": after_widgets,
        "widget_count_delta": after_widgets - before_widgets,
        "resources_before": before_resources,
        "resources_after": after_resources,
    })
    source_sha = args.source_sha
    if source_sha is None:
        source_sha = subprocess.check_output(
            ["git", "rev-parse", "uniform_style"], cwd=ROOT, text=True
        ).strip()
    output = {
        "source_sha": source_sha,
        "test_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "DataGrid 大数据量滚动与生命周期基线",
        "metrics": metrics,
        "diagnostic_only": True,
    }
    destination = ROOT / "temp" / "performance" / source_sha / "datagrid"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "report.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False), flush=True)

    window.close()
    grid.close()
    if proxy is not None:
        proxy.deleteLater()
    source_model.deleteLater()
    app.processEvents()
    gc.collect()
    return 0 if metrics["last_row_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
