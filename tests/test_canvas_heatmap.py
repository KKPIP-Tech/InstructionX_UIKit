# -*- coding: utf-8 -*-
"""Canvas heatmap、日历与 visualMap 的真实 RHI 回归。"""

import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "perf"))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import T, ThemeManager
from run_canvas_line_features import series_ink_bbox
from tests.perf.backend_policy import verify_rhi
from tests.perf.qt_window_check import checked_callbacks, grab_canvas as grab, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)


def check(name):
    def decorate(function):
        try:
            print(f"  [开始] {name}", flush=True)
            with checked_callbacks():
                function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_view(chart):
    from InstructionX_UIKit.charts.canvas_series import CanvasHeatmapChartViewport
    passive(chart)
    chart.show()
    assert QTest.qWaitForWindowExposed(chart, 3000), "热力图窗口未显示"
    viewport = chart._viewport
    assert isinstance(viewport, CanvasHeatmapChartViewport)
    wait_for_scene(lambda: viewport.paint_times, "热力图首次绘制")
    verify_rhi(viewport, viewport.rhi_api())
    viewport._sync_now()
    return viewport


def reference(chart, dpr):
    image = QImage(round(chart.width() * dpr), round(chart.height() * dpr),
                   QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    chart._static_pixmap_cache = None
    chart._series_pixmap_cache = None
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    chart._paint_contents(painter)
    painter.end()
    return image.convertToFormat(QImage.Format_RGBA8888)


def pixels(image):
    return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)


def center_rgb(image, point):
    dpr = image.devicePixelRatioF()
    return pixels(image)[round(point.y() * dpr), round(point.x() * dpr), :3]


def ink_bbox(image, rect):
    dpr = image.devicePixelRatioF()
    cropped = image.copy(round(rect.left() * dpr), round(rect.top() * dpr),
                         max(1, round(rect.width() * dpr)),
                         max(1, round(rect.height() * dpr)))
    return series_ink_bbox(cropped)


def assert_matches(viewport, chart, name):
    print(f"  [回读] {name}，{viewport.rhi_api()}，DPR {viewport.devicePixelRatioF()}", flush=True)
    actual = grab(viewport)
    expected = reference(chart, viewport.devicePixelRatioF())
    destination = ROOT / "temp" / "canvas_heatmap"
    destination.mkdir(parents=True, exist_ok=True)
    actual.save(str(destination / f"{name}.png"))
    expected.save(str(destination / f"{name}_reference.png"))
    renderer = chart.series_renderers[0]
    assert len(renderer._cells) == len(viewport._line_views[0]._areas)
    bounds = None
    for index, cell in enumerate(renderer._cells):
        rect = cell["rect"].adjusted(-1, -1, 1, 1)
        bounds = rect if bounds is None else bounds.united(rect)
        actual_bbox = ink_bbox(actual, rect)
        expected_bbox = ink_bbox(expected, rect)
        assert actual_bbox is not None and expected_bbox is not None, (name, index)
        assert all(abs(a - b) <= 2 for a, b in zip(actual_bbox, expected_bbox)), (
            name, index, actual_bbox, expected_bbox)
        center = cell["rect"].center()
        # 直角坐标的网格线在格心交叉，半透明动画会透出抗锯齿边缘。
        # 在交叉点两侧逐一对照真实填色，日历小格仍在格心取样。
        samples = [center] if viewport._line_views[0]._calendar else [
            center + QPointF(dx, dy) for dx in (-4, 4) for dy in (-4, 4)]
        for sample in samples:
            assert cell["rect"].contains(sample)
            actual_center = center_rgb(actual, sample)
            expected_center = center_rgb(expected, sample)
            assert np.max(np.abs(actual_center.astype(int) - expected_center.astype(int))) <= 2, (
                name, index, sample, actual_center, expected_center)
    if bounds is not None:
        actual_bbox = ink_bbox(actual, bounds)
        expected_bbox = ink_bbox(expected, bounds)
        assert actual_bbox is not None and expected_bbox is not None
        assert all(abs(a - b) <= 2 for a, b in zip(actual_bbox, expected_bbox)), (
            name, actual_bbox, expected_bbox)
    for component in chart.components:
        if component.option_key != "visualMap":
            continue
        bar = component._bar
        for box in [bar] + [rect for _, rect, _ in component._labels()]:
            assert not box.intersects(chart._content_rect())
            assert all(not cell["rect"].intersects(box) for cell in renderer._cells)
        for fraction in (0.15, 0.5, 0.85):
            point = bar.center() if component.orient == "vertical" else None
            if point is None:
                point = bar.center()
                point.setX(bar.left() + bar.width() * fraction)
            else:
                point.setY(bar.top() + bar.height() * fraction)
            delta = np.abs(center_rgb(actual, point).astype(int)
                           - center_rgb(expected, point).astype(int))
            assert int(delta.max()) <= 2, (name, "visualMap", fraction, delta)


def hover(viewport, pos):
    global_pos = viewport.mapToGlobal(QPoint(round(pos.x()), round(pos.y())))
    event = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(pos),
                        QPointF(global_pos), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QCoreApplication.sendEvent(viewport, event)
    viewport._sync_now()


def gradient_command(viewport):
    assert viewport._component_scene is not None
    commands = [command for command in viewport._component_scene.commands
                if command[0] == "gradient_path"]
    assert len(commands) == 1
    return commands[0]


def assert_gradient(viewport, component, *colors):
    _, bar, _, gradient, _, _ = gradient_command(viewport)
    assert bar == component._bar
    assert gradient.start == bar.topLeft()
    assert gradient.end == (bar.bottomLeft() if component.orient == "vertical" else bar.topRight())
    assert gradient.colors == tuple(QColor(color) for color in colors)
    # 不能读取已传给 setFillStyle 的原生渐变。复用参数，每次取得独立的画刷。
    first, second = gradient.build(), gradient.build()
    assert first is not second
    return gradient


@check("直角热力格、动画、visualMap 与更新")
def _():
    from InstructionX_UIKit.charts.canvas_series import CanvasHeatmapChartViewport
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({
        "animation": True,
        "xAxis": {"type": "category", "data": ["一", "二", "三"]},
        "yAxis": {"type": "category", "data": ["上", "下"]},
        "visualMap": {"min": 0, "max": 10,
                      "inRange": {"colors": ["#EBEFF5", "#3F5E8C"]}},
        "series": [{"type": "heatmap", "name": "热度",
                    "data": [[0, 0, 0], [1, 0, 9], [2, 0, 2],
                             [0, 1, 3], [1, 1, 10], [2, 1, 8]]}],
    })
    chart.resize(800, 500)
    try:
        viewport = make_view(chart)
        chart.anim.stop()
        chart.anim.set_progress(0.5)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert isinstance(viewport, CanvasHeatmapChartViewport)
        assert len(model._areas) == 6
        for (_path, color), cell in zip(model._areas, renderer._cells):
            expected = QColor(cell["color"])
            expected.setAlpha(127)
            assert color.getRgb() == expected.getRgb(), (color.getRgb(), expected.getRgb())
        component = next(comp for comp in chart.components
                         if comp.option_key == "visualMap")
        assert component.orient == "vertical"
        gradient = assert_gradient(viewport, component, "#3f5e8c", "#ebeff5")
        assert_matches(viewport, chart, "grid_half")
        assert_matches(viewport, chart, "grid_half_repeat")
        assert assert_gradient(viewport, component, "#3f5e8c", "#ebeff5") is gradient
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        assert_matches(viewport, chart, "grid")
        cached = viewport._static_scene
        first = renderer._cells[0]
        hover(viewport, first["rect"].center())
        assert chart.tooltip.active and viewport._tooltip_scene is not None
        assert viewport._static_scene is cached
        assert chart.tooltip._lines == [(QColor(first["color"]), "一, 上", "0")], chart.tooltip._lines
        assert any(command[0] == "text" and command[1] == "一, 上: 0"
                   for command in viewport._tooltip_scene.commands), chart.tooltip._lines
        assert_matches(viewport, chart, "grid_tooltip")
        chart.update_option({
            "visualMap": {"min": 0, "max": 20,
                          "inRange": {"colors": ["#fff7bc", "#fec44f", "#d95f0e"]}},
            "series": [{"type": "heatmap", "name": "热度",
                        "data": [[0, 0, 0], [1, 0, 20], [2, 0, 4],
                                 [0, 1, 6], [1, 1, 15], [2, 1, 8]]}],
        })
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert model._source_cells is renderer._cells
        assert len(model._areas) == 6
        component = next(comp for comp in chart.components
                         if comp.option_key == "visualMap")
        assert_gradient(viewport, component, "#d95f0e", "#fec44f", "#fff7bc")
        assert component.max == 20 and any(command[0] == "text" and command[1] == "20"
                                            for command in viewport._component_scene.commands)
        assert_matches(viewport, chart, "grid_update")
        chart.set_series_visible("热度", False)
        viewport._sync_now()
        assert not model._visible
        hidden = grab(viewport)
        hidden.save(str(ROOT / "temp" / "canvas_heatmap" / "grid_hidden.png"))
        for cell in renderer._cells:
            color = np.array(cell["color"].getRgb(), dtype=np.uint8)
            rect = cell["rect"].adjusted(3, 3, -3, -3)
            dpr = hidden.devicePixelRatioF()
            patch = pixels(hidden)[round(rect.top() * dpr):round(rect.bottom() * dpr),
                                   round(rect.left() * dpr):round(rect.right() * dpr)]
            assert int(np.count_nonzero(np.all(patch == color, axis=2))) == 0
    finally:
        dispose(chart)


@check("日历中文标签、日期标记、水平色带与主题")
def _():
    previous = ThemeManager.instance().mode
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({
        "animation": False,
        "title": {"text": "提交热力"},
        "calendar": {"year": 2026, "cellSize": "auto"},
        "visualMap": {"min": 0, "max": 10, "orient": "horizontal",
                      "inRange": {"colors": ["#ebedf0", "#216e39"]}},
        "tooltip": {"show": True, "trigger": "item"},
        "series": [{"type": "heatmap", "name": "提交", "coordinateSystem": "calendar",
                    "data": [["2026-01-05", 3], ["2026-02-14", 8],
                             ["2026-04-22", 5], ["2026-07-09", 9],
                             ["2026-10-01", 2], ["2026-12-31", 6]]}],
    })
    chart.resize(900, 400)
    try:
        viewport = make_view(chart)
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        coord = chart.primary_coord()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert model._calendar and len(model._areas) == 6
        texts = {command[1] for command in viewport._static_scene.commands
                 if command[0] == "text"}
        assert {"周一", "周三", "周五", "1月", "2月", "12月", "提交热力"} <= texts
        component = next(comp for comp in chart.components
                         if comp.option_key == "visualMap")
        assert component.orient == "horizontal"
        assert_gradient(viewport, component, "#ebedf0", "#216e39")
        assert_matches(viewport, chart, "calendar")
        cell = renderer._cells[1]
        hover(viewport, cell["rect"].center())
        assert chart.tooltip.active
        assert coord.date_at(cell["rect"].center()).isoformat() == "2026-02-14"
        assert chart.tooltip._lines == [(QColor(cell["color"]), "2026-02-14", "8")], chart.tooltip._lines
        assert any(command[0] == "text" and command[1] == "2026-02-14: 8"
                   for command in viewport._tooltip_scene.commands), chart.tooltip._lines
        day_rect = coord.cell_rect("2026-02-14").adjusted(0.5, 0.5, -0.5, -0.5)
        assert any(command[0] == "stroke" and command[3] == 1.4
                   for command in viewport._tooltip_scene.commands)
        assert day_rect.width() == coord.cell_size() - 1
        assert_matches(viewport, chart, "calendar_tooltip")
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert_matches(viewport, chart, "calendar_dark")
        assert_gradient(viewport, component, "#ebedf0", "#216e39")
        chart.resize(700, 280)
        viewport._sync_now()
        assert model._source_cells is renderer._cells
        assert_matches(viewport, chart, "calendar_resize")
        hover(viewport, QPointF(2, 2))
        assert not chart.tooltip.active and viewport._tooltip_scene is None
        chart.resize(536, 264)
        chart.update_option({"calendar": {"wrap": True, "cellSize": 18},
                             "visualMap": {"orient": "vertical"}})
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        coord = chart.primary_coord()
        assert coord._bands == 2
        names = [cmd[1] for cmd in viewport._static_scene.commands if cmd[0] == "text"]
        assert names.count("周一") == 2 and "12月" in names
        assert_matches(viewport, chart, "calendar_wrapped")
        hover(viewport, coord.map_point("2026-12-31"))
        assert chart.tooltip.active and any(
            cmd[0] == "text" and cmd[1] == "2026-12-31: 6"
            for cmd in viewport._tooltip_scene.commands), chart.tooltip._lines
    finally:
        dispose(chart)
        ThemeManager.instance().set_mode(previous)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
