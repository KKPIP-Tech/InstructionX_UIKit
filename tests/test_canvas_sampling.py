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
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_viewport import CanvasLineChartViewport
from InstructionX_UIKit.charts.sampling import bucket_count, bucket_sample, sample_indices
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


@check("放大后窗口内的 800 个点全部保留，命中原始下标且排除窗外邻点")
def _():
    chart = ChartWidget()
    chart.resize(480, 320)
    n = 20000
    values = np.sin(np.arange(n) * .129).astype(np.float32)
    values[9674] = 1.25
    values[9599] = 1.9
    for kind in ("value", "category", "named", "pair", "reverse", "direct"):
        xs = np.arange(n)
        axis = {"type": "category" if kind in ("category", "named") else "value"}
        if kind == "named":
            axis["data"] = [str(i % 40) for i in range(n)]
        if kind in ("pair", "reverse"):
            xs = xs * 3 + 10241
            if kind == "reverse":
                xs = xs[::-1]
            data = np.column_stack((xs, values))
        else:
            data = values
        chart.set_option({"animation": False, "xAxis": axis, "yAxis": {"min": -2, "max": 2},
                          "dataZoom": [{"type": "inside", "start": 48, "end": 52}],
                          "series": [{"type": "line", "showSymbol": False,
                                      "sampling": None, "data": data}]})
        coord = chart.primary_coord()
        renderer = chart.series_renderers[0]
        if kind == "direct":
            assert CanvasLineChartViewport.layout_line(chart._viewport, renderer, QRectF(chart.rect()))
            indices = renderer._gpu_entries[0]
            px = renderer._gpu_geometry[0]
        else:
            indices = renderer._data_indices
            px = np.array([p.x() for p in renderer._points])
        assert list(indices) == list(range(9599, 10401)), kind
        mask = (px >= coord.plot.left()) & (px <= coord.plot.right())
        assert np.array_equal(np.asarray(indices)[mask], np.arange(9600, 10400)), kind
        point = coord.map_point(xs[9674], values[9674])
        hit = renderer.hit_test(point)
        assert hit["dataIndex"] == 9674 and hit["x"] == xs[9674], (kind, hit)
        outside = coord.map_point(xs[9599], values[9599])
        edge = coord.plot.right() if kind == "reverse" else coord.plot.left()
        assert renderer.hit_test(outside) is None
        assert renderer.hit_test(QPointF(edge, outside.y())) is None
    chart.close()


@check("按窗口独立分桶，边界相邻点不改变桶内极值，空窗和跨窗线段区分处理")
def _():
    chart = ChartWidget()
    chart.resize(480, 320)
    values = np.random.default_rng(834).normal(size=20000)
    for low, high in ((-30, -20), (21000, 22200), (125.2, 125.8), (0, .7),
                      (19799.1, 20500), (1020.9, 13929), (499.2, 1315.8)):
        for smooth in (False, True):
            chart.set_option({"animation": False,
                              "xAxis": {"type": "value", "min": low, "max": high},
                              "yAxis": {"min": -5, "max": 5},
                              "series": [{"type": "line", "smooth": smooth, "data": values}]})
            coord = chart.primary_coord()
            renderer = chart.series_renderers[0]
            buckets = bucket_count(coord.plot.width())
            lo, hi = np.clip([int(np.ceil(low)), int(np.floor(high)) + 1], 0, len(values))
            margin = 2 if smooth else 1
            if high < 0 or low > len(values) - 1:
                expected = []
            else:
                middle = np.arange(lo, hi)
                if hi - lo > 2 * buckets:
                    sampled, _ = bucket_sample(values[lo:hi], buckets)
                    middle = [i + lo for i, _ in _pin_endpoints(sampled, values[lo:hi])]
                expected = [*range(max(0, lo - margin), lo), *middle,
                            *range(hi, min(len(values), hi + margin))]
            assert list(renderer._data_indices) == expected, (low, high, smooth)
            for i, point in zip(expected, renderer._points, strict=True):
                assert (coord.map_point(i, values[i]) - point).manhattanLength() < 1e-8
    chart.close()


@check("未请求回读时不创建离屏画布")
def _():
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
