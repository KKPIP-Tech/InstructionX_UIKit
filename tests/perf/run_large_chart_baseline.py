# -*- coding: utf-8 -*-
"""150 万和 500 万点图表的可复现离屏诊断。

该脚本只验证大数据输入、采样、布局和有限帧绘制的可复现结果。它不把
离屏 QPainter 时间解释为真实窗口呈现 FPS，也不改变 Kit 或 Demo 的运行时。
默认使用 ``NumericBuffer`` 可接受的 NumPy 数组，避免把大数组复制成 Python
列表。报告写入 ``temp/performance``，不会进入版本库。
"""

from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager

SEED = 20261218


def make_values(count: int) -> np.ndarray:
    """生成固定、数值稳定且不依赖 Demo 的大数据输入。"""
    rng = np.random.default_rng(SEED + count)
    x = np.arange(count, dtype=np.float64)
    return np.sin(x / max(1.0, count / 40.0)) \
        + 0.25 * np.cos(x / 190.0) \
        + rng.normal(0.0, 0.015, count)


def measure(chart: ChartWidget, frames: int) -> tuple[list[float], dict[str, float | int]]:
    image = QImage(1400, 500, QImage.Format_ARGB32_Premultiplied)
    times: list[float] = []

    def frame() -> None:
        chart._layout_all(force=True)
        image.fill(0)
        painter = QPainter(image)
        chart._paint_contents(painter)
        painter.end()

    frame()
    for _ in range(frames):
        started = time.perf_counter()
        frame()
        times.append((time.perf_counter() - started) * 1000.0)

    renderer = chart.series_renderers[0]
    points = [point for point in renderer._points if point is not None]
    plot = chart.primary_coord().plot
    x_span = max(point.x() for point in points) - min(point.x() for point in points)
    y_span = max(point.y() for point in points) - min(point.y() for point in points)
    geometry = {
        "rendered_points": len(points),
        "plot_width": float(plot.width()),
        "plot_height": float(plot.height()),
        "x_span": float(x_span),
        "y_span": float(y_span),
    }
    return times, geometry


def run_case(app: QApplication, count: int, frames: int) -> dict[str, object]:
    values = make_values(count)
    chart = ChartWidget()
    chart.resize(1400, 500)
    chart.set_option({
        "animation": False,
        "xAxis": {"type": "value"},
        "yAxis": {"type": "value", "min": -2, "max": 2},
        "series": [{"type": "line", "name": "大数据固定负载", "data": values,
                    "showSymbol": False}],
    })
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart.show()
    app.processEvents()
    times, geometry = measure(chart, frames)
    snapshot = chart._perf_snapshot()
    result = {
        "count": count,
        "dtype": str(values.dtype),
        "bytes": int(values.nbytes),
        "sha256": hashlib.sha256(values.tobytes()).hexdigest(),
        "frame_ms": times,
        "frame_mean_ms": float(np.mean(times)),
        "frame_p95_ms": float(np.percentile(times, 95)),
        "geometry": geometry,
        "snapshot": snapshot,
    }
    chart.close()
    chart.deleteLater()
    app.processEvents()
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--counts", nargs="+", type=int,
                        default=[1_500_000, 5_000_000])
    parser.add_argument("--frames", type=int, default=3)
    args = parser.parse_args()
    if not args.counts or any(count <= 0 for count in args.counts):
        parser.error("counts 必须全部大于 0")
    if args.frames <= 0:
        parser.error("frames 必须大于 0")

    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    source_sha = subprocess.check_output(
        ["git", "rev-parse", "uniform_style"], cwd=ROOT, text=True).strip()
    output: dict[str, object] = {
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha": source_sha,
        "test_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "scope": "150 万和 500 万点图表离屏诊断",
        "note": "离屏诊断，不是实际窗口呈现 FPS 或最终 4K 门禁",
        "frames": args.frames,
        "cases": [],
    }
    for count in args.counts:
        started = time.perf_counter()
        result = run_case(app, count, args.frames)
        result["wall_ms"] = (time.perf_counter() - started) * 1000.0
        output["cases"].append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)

    destination = ROOT / "temp" / "performance" / source_sha / "large-chart"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "report.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"原始报告：{path}", flush=True)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
