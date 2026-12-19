# -*- coding: utf-8 -*-
"""Canvas 数值屏幕坐标与兼容几何回归（直接运行，不使用 pytest）。"""

import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_viewport import CanvasLineChartViewport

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


@check("数组直供路径与按需兼容几何逐点一致")
def _():
    values = np.sin(np.arange(20000) / 700)
    values[0] = 0.01
    chart = ChartWidget()
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value", "min": -2, "max": 2},
                      "series": [{"type": "line", "data": values, "showSymbol": False}]})
    chart.resize(1268, 850)
    chart.show()
    viewport = CanvasLineChartViewport(chart, parent=chart)
    old = chart._viewport
    chart._viewport = viewport
    old.close()
    old.deleteLater()
    viewport.show()
    try:
        for tick in range(3):
            assert chart.set_stream_data(np.roll(values, tick * 17))
            viewport._sync_now()
            renderer = chart.series_renderers[0]
            model = viewport._line_views[0]
            geometry = renderer._gpu_geometry
            assert geometry is not None and model._screen_geometry is geometry
            plot = chart.primary_coord().plot
            assert abs(geometry[0][0] - plot.left()) < 1e-9, geometry[0][0]
            assert abs(geometry[0][-1] - plot.right()) < 1e-9, geometry[0][-1]
            assert np.all(geometry[0][1:] >= geometry[0][:-1]), "屏幕折线不得回连左边界"
            assert [path.commandsSize() for path in model._paths] == [len(geometry[0])]
            renderer._points = []
            indices, sampled = renderer._gpu_entries
            mid = len(indices) // 2
            probe = QPointF(geometry[0][mid], geometry[1][mid])
            hit = renderer.hit_test(probe)
            assert hit["dataIndex"] == int(indices[mid])
            assert hit["x"] == int(indices[mid]) and hit["value"] == sampled[mid]
            assert renderer.hit_test(QPointF(-100, -100)) is None
            assert renderer._gpu_geometry is geometry and not renderer._points
            assert chart._perf_snapshot()["screen_points"] == len(geometry[0])
            assert chart.benchmark(frames=1)["points"] == len(geometry[0]) > 0
            renderer._ensure_legacy_geometry()
            assert all(abs(point.x() - x) < 1e-9 and abs(point.y() - y) < 1e-9
                       for point, x, y in zip(renderer._points, *geometry))
            assert renderer.hit_test(probe) == hit
            assert renderer._gpu_geometry is None
            viewport._sync_now()
            assert all(model._points == renderer._points for model in viewport._line_views)
    finally:
        viewport.close()
        chart.close()


@check("类目和数值轴在缓冲阈值、采样阈值及四种实时窗口上保留坐标和命中")
def _():
    from InstructionX_UIKit.charts.sampling import sample_indices

    chart = ChartWidget()
    chart.resize(1268, 850)
    chart.show()
    old = chart._viewport
    viewport = CanvasLineChartViewport(chart, parent=chart)
    chart._viewport = viewport
    old.close()
    old.deleteLater()
    viewport.setGeometry(chart.rect())
    viewport.show()
    try:
        for axis in ("value", "category"):
            chart.set_option({"animation": False, "xAxis": {"type": axis, "data": []},
                              "yAxis": {"min": -2, "max": 2},
                              "series": [{"type": "line", "showSymbol": False, "data": []}]})
            renderer = chart.series_renderers[0]
            coord = chart.primary_coord()
            columns = int(coord.plot.width())
            for n in (255, 256, 500, 2000, 2 * columns, 2 * columns + 1, 20000, 100000, 4):
                values = np.sin(np.arange(n) / 17.)
                assert chart.set_stream_data(values)
                viewport._sync_now()
                model = viewport._line_views[0]
                if n < 256:
                    assert model._screen_geometry is renderer._gpu_geometry is None
                    assert len(model._points) == n
                    continue
                indices = np.arange(n) if n <= 2 * columns else sample_indices(values, columns)
                geometry = renderer._gpu_geometry
                assert model._screen_geometry is geometry and geometry is not None
                assert model._source_points is None
                assert not renderer._points and not renderer._prev_points and not renderer._entries
                assert np.array_equal(renderer._gpu_entries[0], indices)
                expected = np.array([coord.map_point(int(i), float(values[i])).toTuple()
                                     for i in indices])
                assert np.max(abs(np.asarray(geometry).T - expected)) < 1e-8, (axis, n)
                mid = len(indices) // 2
                hit = renderer.hit_test(QPointF(*expected[mid]))
                assert hit["dataIndex"] == indices[mid] and hit["value"] == values[indices[mid]]
                assert renderer.value_at_index(int(indices[mid]))["value"] == hit["value"]
                assert chart._perf_snapshot()["screen_points"] == len(indices)
            for style in ({"showSymbol": True}, {"smooth": True}, {"step": "end"},
                          {"areaStyle": True}, {"lineStyle": {"type": "dashed"}}):
                chart.set_option({"animation": False, "xAxis": {"type": axis},
                                  "series": [{"type": "line", "showSymbol": False,
                                              "data": np.arange(500), **style}]})
                viewport._sync_now()
                assert chart.series_renderers[0]._gpu_geometry is None, style
    finally:
        viewport.close()
        chart.close()


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
