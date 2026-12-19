# -*- coding: utf-8 -*-
"""Canvas 数值采样与按需回读回归（直接运行，不使用 pytest）。"""

import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts.canvas_viewport import CanvasLineChartViewport
from InstructionX_UIKit.charts.sampling import bucket_sample, sample_indices
from InstructionX_UIKit.charts.series_cartesian import _pin_endpoints

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


@check("数值采样下标逐项保持原像素桶与端点语义")
def _():
    rng = np.random.default_rng(20261115)
    for n, buckets in ((20000, 1197), (20001, 997), (997, 331), (3, 2)):
        values = rng.normal(size=n)
        if n > 10:
            values[[0, 4, -1]] = np.nan
        entries, _count = bucket_sample(values, buckets)
        expected = [x for x, _y in _pin_endpoints(entries, values, None)]
        actual = sample_indices(values, buckets).tolist()
        assert actual == expected, (n, buckets, actual[:20], expected[:20])


@check("采样命中返回原始下标，重复、折返的横坐标和首尾点保留原始顺序")
def _():
    from InstructionX_UIKit.charts import ChartWidget
    from InstructionX_UIKit.charts.sampling import bucket_count

    chart = ChartWidget()
    chart.resize(480, 320)
    n = 20000
    values = np.sin(np.arange(n) * .129)
    values[[0, -1, 12345]] = [.25, .125, 1.25]
    xs = np.arange(n) // 2 + 600
    xs[9000:11000] = xs[9000:11000][::-1]
    pairs = list(map(list, zip(xs.tolist(), values.tolist())))
    for kind, data in (("value", values), ("category", values), ("value", pairs)):
        chart.set_option({"animation": False, "xAxis": {"type": kind},
                          "yAxis": {"type": "value", "min": -2, "max": 2},
                          "series": [{"type": "line", "sampling": None, "data": data}]})
        renderer = chart.series_renderers[0]
        coord = chart.primary_coord()
        expected = sample_indices(values, bucket_count(coord.plot.width())).tolist()
        assert 2 < len(expected) < n and expected[0] == 0 and expected[-1] == n - 1
        assert list(renderer._data_indices) == expected
        for i, (x, y) in zip(expected, renderer._entries, strict=True):
            assert x == (xs[i] if data is pairs else i) and y == values[i]
        x = int(xs[12345]) if data is pairs else 12345
        hit = renderer.hit_test(coord.map_point(x, 1.25))
        assert hit["dataIndex"] == 12345 and hit["x"] == x and hit["value"] == 1.25
        assert chart.set_stream_data([2, 1, 0])
        chart._layout_all()
        assert renderer.hit_test(renderer._points[1])["dataIndex"] == 1
    chart.close()


@check("未请求回读时不创建离屏画布")
def _():
    from InstructionX_UIKit.charts import ChartWidget
    chart = ChartWidget()
    chart.set_option({"series": [{"type": "line", "data": [1, 2, 3]}]})
    viewport = CanvasLineChartViewport(chart, parent=chart)
    try:
        viewport.prePaint(None)
        assert viewport._canvas is None
    finally:
        viewport.close()
        chart.close()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
