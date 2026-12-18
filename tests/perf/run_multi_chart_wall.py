# -*- coding: utf-8 -*-
"""十六图同屏长稳与资源边界诊断。

测试数据全部由本脚本生成。脚本通过 ``ChartWidget`` 公共 API 创建 4×4
图表，连续刷新指定时长，记录帧信号、同步／绘制耗时和 QWidget 数量。
它用于补齐路线图中的 16 图同屏可复现报告，不替代 PresentMon 或真实 4K
发布门禁。
"""

from datetime import datetime, timezone
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QGridLayout, QMainWindow, QWidget

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from run_realtime import SEED, frame_metrics, timing_summary


def make_chart(index: int, parent: QWidget) -> tuple[ChartWidget, list[np.ndarray]]:
    rng = np.random.default_rng(SEED + index)
    x = np.arange(2_000, dtype=np.float64)
    data: list[np.ndarray] = []
    series = []
    for series_index in range(2):
        values = (np.sin(x / (70 + series_index * 13) + index)
                  + 0.25 * np.cos(x / 19 + series_index)
                  + rng.normal(0, 0.015, len(x)))
        data.append(values)
        series.append({"type": "line", "name": f"图 {index + 1}/系列 {series_index + 1}",
                       "data": values, "showSymbol": False})
    chart = ChartWidget(parent)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value", "min": -2, "max": 2},
                      "series": series})
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart.setMinimumSize(180, 120)
    return chart, data


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--warmup", type=float, default=1.0)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--interval", type=int, default=16)
    args = parser.parse_args()
    if args.warmup < 0 or args.seconds <= 0 or args.interval <= 0:
        parser.error("warmup、seconds 和 interval 必须有效")

    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    window = QMainWindow()
    central = QWidget(window)
    layout = QGridLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    window.setCentralWidget(central)
    charts: list[tuple[ChartWidget, list[np.ndarray]]] = []
    for index in range(16):
        chart, data = make_chart(index, central)
        layout.addWidget(chart, index // 4, index % 4)
        charts.append((chart, data))
    window.resize(1600, 1000)
    window.show()
    app.processEvents()

    state = {"recording": False, "frames": {index: [] for index in range(16)},
             "tick": 0, "widget_before": len(window.findChildren(QWidget)),
             "sync_times": {index: [] for index in range(16)},
             "paint_times": {index: [] for index in range(16)}}
    for index, (chart, _data) in enumerate(charts):
        viewport = chart._viewport
        if hasattr(viewport, "sync_times"):
            viewport.sync_times.clear()
        if hasattr(viewport, "paint_times"):
            viewport.paint_times.clear()
        if hasattr(viewport, "frameSubmitted"):
            viewport.frameSubmitted.connect(
                lambda index=index: state["frames"][index].append(time.perf_counter())
                if state["recording"] else None)

    def update() -> None:
        tick = state["tick"]
        for index, (chart, data) in enumerate(charts):
            for series_index, values in enumerate(data):
                chart.set_stream_data(np.roll(values, tick + index + series_index),
                                      series=series_index)
        state["tick"] += 1

    producer = QTimer(window)
    producer.setTimerType(Qt.PreciseTimer)
    producer.setInterval(args.interval)
    producer.timeout.connect(update)
    producer.start()
    QTimer.singleShot(int(args.warmup * 1000), lambda: state.update(recording=True))

    def finish() -> None:
        state["recording"] = False
        producer.stop()
        app.exit(0)

    QTimer.singleShot(int((args.warmup + args.seconds) * 1000), finish)
    QTimer.singleShot(int((args.warmup + args.seconds + 15) * 1000),
                      lambda: app.exit(2))
    exit_code = app.exec()
    app.processEvents()
    widget_after = len(window.findChildren(QWidget))
    metrics = {str(index): frame_metrics(f"chart_{index}", frames)
               for index, frames in state["frames"].items()}
    output_metrics = list(metrics.values())
    for index, (chart, _data) in enumerate(charts):
        viewport = chart._viewport
        state["sync_times"][index] = list(getattr(viewport, "sync_times", ()))
        state["paint_times"][index] = list(getattr(viewport, "paint_times", ()))
    functional_pass = bool(exit_code == 0 and len(charts) == 16
                           and state["tick"] > 0 and output_metrics
                           and all(metric["frames"] > 0 for metric in output_metrics)
                           and state["widget_before"] == widget_after)
    performance_pass = bool(output_metrics and all(metric["pass"] for metric in output_metrics))
    report = {
        "source_sha": subprocess.check_output(
            ["git", "rev-parse", "uniform_style"], cwd=ROOT, text=True).strip(),
        "test_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Demo 外测试数据驱动的 4×4、16 图同屏流式诊断",
        "warmup_seconds": args.warmup,
        "record_seconds": args.seconds,
        "producer_interval_ms": args.interval,
        "producer_ticks": state["tick"],
        "widget_before": state["widget_before"],
        "widget_after": widget_after,
        "widget_stable": state["widget_before"] == widget_after,
        "metrics": metrics,
        "sync_timing_ms": {str(index): timing_summary(values)
                            for index, values in state["sync_times"].items()},
        "paint_timing_ms": {str(index): timing_summary(values)
                             for index, values in state["paint_times"].items()},
        "all_frame_samples": sum(metric["frames"] for metric in output_metrics),
        "functional_pass": functional_pass,
        "performance_pass": performance_pass,
        "note": "诊断结果，不是 PresentMon、真实 4K 或跨平台发布门禁",
        "pass": functional_pass and performance_pass,
    }
    destination = ROOT / "temp" / "performance" / report["source_sha"] / "multi-chart-wall"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    window.close()
    print(json.dumps(report, ensure_ascii=False), flush=True)
    print(f"原始报告：{path}", flush=True)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
