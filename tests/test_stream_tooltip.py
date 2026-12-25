# -*- coding: utf-8 -*-
"""回归：实时滚动数据 tooltip 的轴反查、采样与原始数据取值。"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np  # noqa: E402
from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.charts import ChartWidget  # noqa: E402
from InstructionX_UIKit.charts.core import format_value  # noqa: E402
from InstructionX_UIKit.theme import ThemeManager  # noqa: E402

app = QApplication(sys.argv)
ThemeManager.instance().apply(app)
errors = []


def check_stream(count, target):
    chart = ChartWidget()
    chart.resize(1000, 420)
    chart.set_option({
        "animation": False,
        "tooltip": {"trigger": "axis"},
        "xAxis": {"type": "category", "data": []},
        "yAxis": {"type": "value", "min": 0, "max": count - 1},
        "series": [{"type": "line", "name": "stream", "data": [],
                    "showSymbol": False}],
    })
    chart.show()
    app.processEvents()
    session = chart.stream(series="stream", window=count,
                           interval=0.01, auto_scale=False)
    session.write(np.arange(count, dtype=np.float64))
    session._on_tick()
    app.processEvents()
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart._layout_all(force=True)
    chart.grab()
    coord = chart.primary_coord()
    x = coord.x_axis.map(target, coord.plot.left(), coord.plot.right())
    point = QPointF(x, coord.plot.center().y())

    chart._update_tooltip(point)
    direct_lines = chart.tooltip._lines
    direct = direct_lines[-1][2] if direct_lines else None
    QTest.mouseMove(chart._viewport, point.toPoint())
    app.processEvents()
    lines = chart.tooltip._lines
    actual = lines[-1][2] if lines else None
    expected = format_value(float(target))
    print(f"点数={count} 目标下标={target} 期望={expected} 精确坐标={direct} "
          f"整数像素={actual} 采样项数={len(chart.series_renderers[0]._entries)}",
          flush=True)
    if direct != expected:
        errors.append(f"{count} 点精确坐标：{direct!r} != {expected!r}")
    if actual is None or abs(int(actual.replace(",", "")) - target) > 1:
        errors.append(f"{count} 点真实像素超出相邻 band：{actual!r}")
    session.close()
    chart.close()
    app.processEvents()


def check_numeric_axis():
    """按最近原始横坐标聚合，不能拿数值轴刻度当数组序号。"""
    chart = ChartWidget()
    chart.resize(536, 264)

    def values_at(x, y):
        chart._update_tooltip(chart.primary_coord().map_point(x, y))
        return [line[2] for line in chart.tooltip._lines]

    try:
        for kind in ("line", "scatter"):
            for n in (3, 20000):
                values = np.arange(n, dtype=np.float64)
                chart.set_option({"animation": False, "tooltip": {"trigger": "axis"},
                                  "xAxis": {"type": "value"}, "yAxis": {"min": -10, "max": n},
                                  "series": [{"type": kind, "name": "信号", "data": values}]})
                i = 1 if n == 3 else 2001
                assert values_at(i + .91, 0) == [str(i + 1)]
                assert chart.tooltip._marker_pos == chart.primary_coord().map_point(i + 1, i + 1)
                if kind == "scatter" and n > 3:
                    assert chart.series_renderers[0]._aggregated
                    continue
                data = np.column_stack((values * 2.5 + 100.5, values))
                assert chart.set_stream_data(data)
                chart._layout_all()
                x = data[i, 0]
                assert values_at(x, 0) == [str(i)]
                assert chart.tooltip._marker_pos == chart.primary_coord().map_point(x, i)
                # 同一数组再次提交，必须刷新横坐标的单调性判断。
                data[:] = data[::-1].copy()
                assert chart.set_stream_data(data)
                chart._layout_all()
                assert values_at(x, 0) == [str(i)]
                data[[0, 1]] = data[[1, 0]]
                assert chart.set_stream_data(data)
                chart._layout_all()
                assert values_at(data[0, 0], 0) == [str(n - 2)]

        chart.set_option({"animation": False, "tooltip": {"trigger": "axis"},
                          "xAxis": {"type": "value"}, "yAxis": {"min": -10, "max": 300},
                          "series": [{"type": "line", "data": [[4, 17], [12, 29]]},
                                     {"type": "scatter", "data": np.array([[6, 77], [12, 34]])}]})
        assert values_at(4.1, 50) == ["17"]
        assert values_at(6.2, 50) == ["77"]
        assert values_at(12, 50) == ["29", "34"]
        for order in ([50, 40, 40, 36, 15], [15, 36, 40, 40, 50], [15, 40, 50, 40, 36]):
            table = np.column_stack((order, np.arange(len(order)) + 60))
            for rows in (table, table.tolist()):
                chart.set_option({"animation": False, "tooltip": {"trigger": "axis"},
                                  "xAxis": {"min": 25, "max": 44},
                                  "series": [{"type": "line", "data": rows}]})
                for x in (39.9, 40, 40.1):
                    assert values_at(x, 61) == [str(order.index(40) + 60)]
                assert values_at(25, 61) == [str(order.index(36) + 60)]
        print("[通过] 数值轴原始点、不同采样频率、乱序和同一数组替换")
    finally:
        chart.close()


def check_stationary_mouse():
    """鼠标静止时随布局同步浮层，不在布局里发起下一次重绘。"""
    chart = ChartWidget()
    chart.resize(536, 264)
    chart.show()
    try:
        for trigger in ("item", "axis"):
            option = {"animation": False, "tooltip": {"trigger": trigger},
                      "xAxis": {"type": "category", "data": list("甲乙丙")},
                      "yAxis": {"min": 0, "max": 5},
                      "series": [{"type": "line", "data": [1, 3, 2], "name": "信号"}]}
            chart.set_option(option)
            coord = chart.primary_coord()
            chart._update_tooltip(coord.map_point(1, 3))
            assert chart.tooltip._lines[-1][2] == "3"
            assert chart.set_stream_data([4, 2, 3])
            with patch.object(chart, "update") as update:
                chart._layout_all()
                update.assert_not_called()
            if trigger == "axis":
                assert chart.tooltip._lines[-1][2] == "2"
                assert chart.tooltip._marker_pos == coord.map_point(1, 2)
            else:
                assert not chart.tooltip.active
            for action in ("legend", "hide", "disable", "clear"):
                chart.set_option(option)
                chart.set_series_visible("信号", True)
                chart._layout_all()
                chart._update_tooltip(chart.primary_coord().map_point(1, 3))
                assert chart.tooltip.active
                if action == "legend":
                    chart.set_series_visible("信号", False)
                elif action == "hide":
                    chart.hide()
                    chart.show()
                elif action == "disable":
                    chart.update_option({"tooltip": {"show": False}})
                else:
                    chart.set_option({"animation": False, "series": []})
                chart._layout_all()
                assert not chart.tooltip.active and not chart.tooltip._lines, (trigger, action)
                assert chart.tooltip._marker_pos is None
        print("[通过] 鼠标静止时提示随实时数据更新，失效后清空")
    finally:
        chart.close()


check_stationary_mouse()
check_numeric_axis()
check_stream(20, 7)
check_stream(20000, 10000)
if errors:
    print("[失败] " + "；".join(errors))
    sys.exit(1)
print("[通过] 实时流在未采样与采样场景均返回正确原始数据值")
