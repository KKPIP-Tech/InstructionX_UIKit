# -*- coding: utf-8 -*-
"""缺失值、非有限值和大数组横纵轴范围回归。"""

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

from InstructionX_UIKit.charts import ChartWidget, parse_data_point
from InstructionX_UIKit.charts.axes import _grid_value_extent, _series_extent
from InstructionX_UIKit.charts.data import NumericBuffer
from InstructionX_UIKit.theme import ThemeManager

app = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(app)
_FAILURES = []


def check(name):
    def decorate(function):
        try:
            function()
            print(f"[通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"[失败] {name}")
            traceback.print_exc()
    return decorate


def make_chart(data, **series):
    chart = ChartWidget()
    chart.resize(640, 350)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value"},
                      "series": [{"type": "line", "showSymbol": False,
                                  "data": data, **series}]})
    chart._layout_all(force=True)
    return chart


@check("极值按列过滤，缺值不会把横坐标或点径混到纵轴")
def _():
    missing = [None, np.nan, np.inf, -np.inf]
    rows = [[10000 + i, y, 90000] for i, y in enumerate(missing)]
    for data in (missing, rows, [{"value": row} for row in rows],
                 np.asarray(rows, dtype=np.float64), np.full(5000, np.nan)):
        assert _series_extent(data, "y") is None
        assert _grid_value_extent([{"type": "line", "data": data}]) == (0., 1.)
        assert _grid_value_extent([{"type": "line", "data": data},
                                   {"type": "line", "data": [-7., 4.]}]) == (-7., 4.)
    rows.extend([[np.inf, -4, 12000], [-np.inf, 10, 8500], [np.nan, 7, 3200]])
    for data in (rows, [{"value": row} for row in rows], np.asarray(rows, dtype=np.float64)):
        assert _series_extent(data, "x") == (10000., 10003.)
        assert _series_extent(data, "y") == (-4., 10.)
    mixed = [None, {"value": [10, -3, 200]}, np.array([12, 7]), [np.nan, None]]
    assert _series_extent(mixed, "x") == (10., 12.)
    assert _series_extent(mixed, "y") == (-3., 7.)


@check("列表、数组、只读跨步数据和缓冲在重新提交时按当前数值重新取范围")
def _():
    for n in (9, 255, 256, 500, 20000):
        for sign in (-1, 1):
            values = sign * (40. + np.arange(n * 2) % 15)[::-2]
            values[[0, n // 2, n - 1]] = (np.nan, np.inf, -np.inf)
            values.setflags(write=False)
            valid = values[np.isfinite(values)]
            for data in (values, values.tolist(), NumericBuffer(values),
                         np.column_stack((np.arange(n), values))):
                assert _series_extent(data, "y") == (valid.min(), valid.max())
    samples = np.arange(20000) % 15 + 40.
    chart = make_chart(samples)
    try:
        for sign in (1, -1, 1):
            samples[:] = (np.arange(20000) % 15 + 40.) * sign
            samples[len(samples) // 2] = sign * np.inf
            assert chart.set_stream_data(samples)
            chart._layout_all()
            coord = chart.primary_coord()
            assert coord.y_axis.vmin <= 54 * sign <= coord.y_axis.vmax
            points = chart.series_renderers[0]._points
            assert sum(p is not None and coord.plot.contains(p) for p in points) > 1000
            assert coord.x_axis.vmax == len(samples) - 1
        chart.update_option({"yAxis": {"min": 0, "max": 42}})
        assert chart.set_stream_data(samples)
        assert chart.primary_coord().y_axis.vmax == 42
    finally:
        chart.close()


@check("普通折线的断点、坐标对和悬停在缓冲区切换前后语义一致")
def _():
    for invalid in (None, np.nan, np.inf, -np.inf, 10 ** 400):
        assert parse_data_point(invalid, 12) == (12, None)
        assert parse_data_point({"value": ["甲", invalid]}, 10) == ("甲", None)
        assert parse_data_point([invalid, 12], 10)[1] is None
    assert parse_data_point({"value": ["乙", 3.]}) == ("乙", 3.)
    chart = make_chart([4.] * 8)
    try:
        for size in (8, 255, 256, 500):
            for invalid in (None, np.nan, np.inf, -np.inf):
                values = [4.] * size
                values[size // 2] = invalid
                for data in (values, np.asarray(values, dtype=float),
                             [[i, value] for i, value in enumerate(values)]):
                    assert chart.set_stream_data(data)
                    chart._layout_all()
                    renderer = chart.series_renderers[0]
                    assert len(renderer._points) == size and renderer._points[size // 2] is None
                    assert renderer.value_at_index(size // 2) is None
                    assert renderer.value_at_index(size // 2 + 1)["value"] == 4.
                    assert renderer.hit_test(chart.primary_coord().map_point(size // 2, 0)) is None
    finally:
        chart.close()


@check("长序列分桶保留有限极值和缺测位置，不跨缺口连线或退回全量点")
def _():
    from InstructionX_UIKit.charts.sampling import _line_sample_indices, sample_indices

    rng = np.random.default_rng(4624)
    for size, columns in ((3, 2), (50, 22), (256, 43), (2056, 160), (20000, 257)):
        for fraction in (0., 0.02, 0.5, 0.95, 1.):
            for invalid in (np.nan, np.inf, -np.inf):
                data = rng.integers(-6, 7, size).astype(float)
                data[rng.random(size) < fraction] = invalid
                xs = np.arange(size, dtype=float)
                xs[rng.random(size) < fraction] = invalid
                for values, x in ((data, None), (data[::-1], None), (data, xs)):
                    values.setflags(write=False)
                    idx = _line_sample_indices(values, columns, x)
                    assert idx.size <= 15 * columns and idx[0] >= 0 and idx[-1] < size
                    assert (np.diff(idx) > 0).all()
                    good = np.isfinite(values)
                    if x is not None:
                        good &= np.isfinite(x)
                    if good.all():
                        assert np.array_equal(idx, sample_indices(values, columns))
                    kept = np.zeros(size, dtype=bool)
                    kept[idx] = True
                    for k in range(columns):
                        start = -(-k * size // columns)
                        stop = -(-(k + 1) * size // columns)
                        valid = np.flatnonzero(good[start:stop]) + start
                        assert kept[start:stop].any()
                        if len(valid):
                            assert kept[valid[values[valid].argmin()]]
                            assert kept[valid[values[valid].argmax()]]
                    for i, j in zip(idx, idx[1:]):
                        if good[i] and good[j]:
                            assert good[i:j].all()
    alternating = np.resize([1., np.nan, -1., np.inf], 1500000)
    assert len(_line_sample_indices(alternating, 1328)) <= 15 * 1328


@check("坐标对、类目、单轴、缩放和样式切换保留断点及原始命中下标")
def _():
    values = np.full(20000, 45.)
    values[8000:12000] = np.nan
    values[12050:12054] = [-np.inf, np.inf, 54., 33.]
    chart = make_chart(values)
    try:
        for mode in ("value", "category", "singleAxis"):
            for pairs in (False, True):
                data = np.column_stack((np.arange(len(values)), values)) if pairs else values
                series = {"type": "line", "data": data, "showSymbol": False, "sampling": None}
                if mode == "singleAxis":
                    series["coordinateSystem"] = mode
                chart.set_option({"animation": False, "singleAxis": {},
                                  "xAxis": {"type": "value" if mode == "value" else "category"},
                                  "yAxis": {"type": "value"}, "series": [series]})
                chart._layout_all(force=True)
                renderer = chart.series_renderers[0]
                idx = renderer._data_indices
                assert idx is not None and len(idx) < 20000
                assert 12052 in idx and 12053 in idx
                for original, point in zip(idx, renderer._points, strict=True):
                    assert (point is None) == (not np.isfinite(values[original]))
                assert renderer.value_at_index(8500) is None
                if mode == "value":
                    point = chart.primary_coord().map_point(12052, 54.)
                    assert renderer.hit_test(point)["dataIndex"] == 12052
                    chart.update_option({"xAxis": {"min": 12025, "max": 12085},
                                         "series": [dict(series, smooth=True, areaStyle=True)]})
                    renderer = chart.series_renderers[0]
                    chart._layout_all(force=True)
                    assert list(renderer._data_indices) == list(range(12023, 12088))
                    assert [i for i, p in zip(renderer._data_indices, renderer._points)
                            if p is None] == [12050, 12051]
    finally:
        chart.close()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
