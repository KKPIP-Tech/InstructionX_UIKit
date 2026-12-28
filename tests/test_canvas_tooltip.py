# -*- coding: utf-8 -*-
"""Canvas item/axis tooltip 与标记回归（真实 RHI + 独立脚本）。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from tests.perf.qt_window_check import checked_callbacks, grab_canvas as grab
from tests.perf.qt_workspace import passive
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_item_viewport import CanvasItemLineChartViewport
from InstructionX_UIKit.theme import T, ThemeManager
from InstructionX_UIKit.tokens import TokenState

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)


def pump(milliseconds=300):
    deadline = time.perf_counter() + milliseconds / 1000
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.005)


def check(name):
    def decorate(function):
        try:
            with checked_callbacks():
                function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def reference(chart, dpr):
    # 分数缩放时 Qt 对半像素向上取整，Python round 可能向偶数取整。
    image = QImage(chart.size() * dpr, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    chart._static_pixmap_cache = None
    chart._series_pixmap_cache = None
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    chart._paint_contents(painter)
    painter.end()
    return image.convertToFormat(QImage.Format_RGBA8888)


def hover(viewport, pos):
    global_pos = viewport.mapToGlobal(QPoint(round(pos.x()), round(pos.y())))
    event = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(pos),
                        QPointF(global_pos), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QCoreApplication.sendEvent(viewport, event)


def leave(viewport):
    QCoreApplication.sendEvent(viewport, QEvent(QEvent.Leave))


def color_count(image, color, rect=None):
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    if rect is not None:
        dpr = image.devicePixelRatioF()
        pixels = pixels[round(rect.top() * dpr):round(rect.bottom() * dpr),
                        round(rect.left() * dpr):round(rect.right() * dpr)]
    return int(np.count_nonzero(np.all(pixels == np.array(color, dtype=np.uint8), axis=2)))


@check("item 浮层、axis 标题与标记、空白隐藏")
def _():
    previous = ThemeManager.instance().mode
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({
        "animation": False,
        "xAxis": {"type": "category", "data": ["一", "二", "三", "四", "五", "六", "日"]},
        "yAxis": {"type": "value", "min": -2, "max": 2},
        "tooltip": {"show": True, "trigger": "item"},
        "series": [
            {"type": "line", "name": "输入", "data": [0, 1, 0, -1, 0.5, 1, 0],
             "showSymbol": False},
            {"type": "line", "name": "输出", "data": [1, 0, -1, 0, -0.5, 0.5, 1],
             "showSymbol": False},
        ],
    })
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart.resize(900, 600)
    passive(chart)
    chart.show()
    viewport = chart._viewport
    assert isinstance(viewport, CanvasItemLineChartViewport)
    destination = ROOT / "temp" / "canvas_tooltip"
    destination.mkdir(parents=True, exist_ok=True)
    try:
        pump()
        viewport._sync_now()
        cached = viewport._static_scene
        point = chart.series_renderers[0]._points[-1]
        hover(viewport, point)
        pump(50)
        viewport._sync_now()
        assert chart.tooltip.active
        scene = viewport._tooltip_scene
        assert scene is not None
        assert viewport._static_scene is cached
        assert scene.box.right() <= chart.tooltip._pos.x() - 13
        texts = {command[1] for command in scene.commands if command[0] == "text"}
        assert "输入 · 日: 0" in texts, texts
        assert chart.tooltip._marker_pos == point
        assert chart.tooltip._lines[0][0] == chart.series_renderers[0].color()
        actual = grab(viewport)
        expected = reference(chart, viewport.devicePixelRatioF())
        actual.save(str(destination / "item.png"))
        expected.save(str(destination / "item_reference.png"))
        assert actual.size() == expected.size()
        assert color_count(actual, QColor(T("color.bg.elevated")).getRgb(), scene.box) > 0
        assert color_count(actual, QColor(T("color.text.primary")).getRgb(), scene.box) > 0
        hover(viewport, QPoint(1, 1))
        pump(50)
        viewport._sync_now()
        assert not chart.tooltip.active
        assert viewport._tooltip_scene is None
        chart.update_option({"tooltip": {"trigger": "axis", "show": True}})
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        center = chart.primary_coord().plot.center()
        hover(viewport, center)
        pump(50)
        viewport._sync_now()
        assert chart.tooltip.active and chart.tooltip.trigger == "axis"
        assert len(chart.tooltip._lines) >= 2
        scene = viewport._tooltip_scene
        assert scene is not None
        assert any(command[0] == "fill" for command in scene.commands)
        texts = {command[1] for command in scene.commands if command[0] == "text"}
        assert "四" in texts
        assert scene.box.left() >= 4 and scene.box.right() <= chart.width() - 4
        axis_image = grab(viewport)
        axis_image.save(str(destination / "axis.png"))
        assert color_count(axis_image, QColor(T("color.bg.elevated")).getRgb(), scene.box) > 0
        assert color_count(axis_image, QColor(T("color.text.primary")).getRgb(), scene.box) > 0
        hover(viewport, center)
        pump(50)
        viewport._sync_now()
        assert chart.tooltip.active
        light_scene = viewport._tooltip_scene
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        scene = viewport._tooltip_scene
        assert scene is not light_scene
        dark = grab(viewport)
        dark.save(str(destination / "dark.png"))
        assert color_count(dark, QColor(T("color.bg.elevated")).getRgb(), scene.box) > 0
        assert color_count(dark, QColor(T("color.text.primary")).getRgb(), scene.box) > 0
        assert chart.set_stream_data([0, 1, 0, 1.25, .5, 1, 0])
        viewport._sync_now()
        scene = viewport._tooltip_scene
        assert scene is not None and scene is not light_scene
        assert any(cmd[0] == "text" and cmd[1] == "输入: 1.25" for cmd in scene.commands)
        # 指针仍在第四列的零点，更新输入值后焦点应留在离指针最近的输出曲线。
        assert chart.tooltip._marker_pos == chart.primary_coord().map_point(3, 0)
        assert chart.tooltip._lines[chart.tooltip._active_row][1] == "输出"
        hover(viewport, chart.primary_coord().map_point(3,1.25))
        viewport._sync_now()
        assert chart.tooltip._marker_pos == chart.primary_coord().map_point(3,1.25)
        assert chart.tooltip._lines[chart.tooltip._active_row][1] == "输入"
        chart.set_series_visible("输入", False)
        viewport._sync_now()
        assert not any(cmd[0] == "text" and cmd[1].startswith("输入:")
                       for cmd in viewport._tooltip_scene.commands)
        leave(viewport)
        pump(50)
        viewport._sync_now()
        assert not chart.tooltip.active and viewport._tooltip_scene is None
    finally:
        viewport.close()
        chart.close()
        chart.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        ThemeManager.instance().set_mode(previous)
        pump(100)


@check("Demo 混合图八个月的销量与促销点逐月匹配，绘图区外隐藏")
def _():
    from demo.pages.charts import _build_grid_mix

    chart = ChartWidget()
    passive(chart)
    try:
        option = _build_grid_mix({"smooth": True, "area": False, "scatter": True})
        option["animation"] = False
        chart.set_option(option)
        chart.resize(536, 264)
        chart.show()
        pump()
        viewport = chart._viewport
        assert isinstance(viewport, CanvasItemLineChartViewport)
        viewport._sync_now()
        bars, line, scatter = chart.series_renderers
        promotions = {dot["x"]: int(dot["value"]) for dot in scatter._dots}
        assert len(bars._bars) == 8 and len(promotions) == 4
        for i, bar in enumerate(bars._bars):
            hover(viewport, bar["rect"].center())
            viewport._sync_now()
            commands = viewport._tooltip_scene.commands
            labels = [command[1] for command in commands if command[0] == "text"]
            expected = [bar["label"], f"{bars.name}: {int(bar['y'])}",
                        f"{line.name}: {int(line._entries[i][1])}"]
            if i in promotions:
                expected.append(f"{scatter.name}: {promotions[i]}")
            assert labels == expected, (i, labels, expected)
        hover(viewport, QPoint(1, 1))
        viewport._sync_now()
        assert not chart.tooltip.active and viewport._tooltip_scene is None
    finally:
        chart.close()
        chart.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@check("亮暗提示框两条绘制路径的投影方向、渐隐、贴边翻转与令牌刷新")
def _():
    tm = ThemeManager.instance()
    previous = tm.mode
    state = TokenState.instance()
    chart = ChartWidget()
    chart.set_option({"animation": False, "tooltip": {"show": True}, "series": []})
    chart.resize(430, 220)
    passive(chart)
    chart.show()
    viewport = chart._viewport
    try:
        pump()
        dpr = viewport.devicePixelRatioF()
        lines = [(None, "", "提示框"), (QColor(T("color.primary")), "耗时", "26 ms")]
        for mode in ("light", "dark"):
            tm.set_mode(mode)
            pump(60)
            chart.tooltip.show_at(QPointF(68, 52), lines)
            chart.update()
            actual = grab(viewport)
            scene = viewport._tooltip_scene
            box = scene.box
            assert sum(c[0] == "box_shadow" for c in scene.commands) == 1
            for image in (actual, reference(chart, dpr)):
                x = round(box.center().x() * dpr)
                y = round(box.bottom() * dpr)
                base = image.pixelColor(x, y + round(12 * dpr)).lightness()
                samples = [base - image.pixelColor(x, y + i).lightness()
                           for i in range(2, round(9 * dpr))]
                assert min(samples) >= -1 and max(samples) >= 2, (mode, samples)
                assert samples[-1] <= 1
                assert np.diff(samples).max() <= 1, (mode, samples)
            before = scene.key
            state.set_token("shadow.sm", dict(blur=12, offset=(-8, -4), color=(8, 20, 41, 128)))
            pump(90)
            changed = viewport._tooltip_scene
            assert changed.key != before and changed.box == box
            shadow = next(c[1] for c in changed.commands if c[0] == "box_shadow")
            assert shadow.rect() == box.translated(-8, -4)
            assert shadow.color().getRgb() == (8, 20, 41, 128)
            chart.tooltip.show_at(QPointF(chart.width() - 1, chart.height() - 1), lines)
            viewport._sync_now()
            box = viewport._tooltip_scene.box
            assert box.right() <= chart.width() - 21 and box.bottom() <= chart.height() - 21
            state.reset_token("shadow.sm")
    finally:
        state.reset_token("shadow.sm")
        chart.close()
        chart.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        tm.set_mode(previous)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
