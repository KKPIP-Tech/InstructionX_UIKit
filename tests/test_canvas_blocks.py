# -*- coding: utf-8 -*-
"""Canvas 漏斗、旭日图与矩形树图的真实 RHI 回归。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "perf"))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from tests.perf.qt_window_check import grab_canvas as grab
from tests.perf.qt_workspace import passive
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import T, ThemeManager

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
HIERARCHY = [{"name": "水果", "children": [
    {"name": "苹果", "children": [{"name": "红富士", "value": 3},
                                  {"name": "青苹果", "value": 2}]},
    {"name": "香蕉", "value": 4}]},
    {"name": "饮料", "children": [{"name": "咖啡", "value": 6},
                                  {"name": "茶", "value": 3}]}]


def pump(milliseconds=250):
    deadline = time.perf_counter() + milliseconds / 1000
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.005)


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


def make_view(chart):
    from InstructionX_UIKit.charts.canvas_blocks import CanvasBlocksChartViewport
    passive(chart)
    chart.show()
    viewport = chart._viewport
    assert isinstance(viewport, CanvasBlocksChartViewport)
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


def center_rgb(image, point):
    dpr = image.devicePixelRatioF()
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    return pixels[round(point.y() * dpr), round(point.x() * dpr), :3]


def visible_bounds(image):
    """对齐后的图像仍可能有单通道 1 级舍入噪声，单独验证外沿没有可见内容。"""
    assert not image.isNull()
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    rgb = np.array(QColor(T("color.bg.base")).getRgb()[:3], dtype=np.int16)
    delta = np.abs(pixels[:, :, :3] - rgb).max(axis=2)
    ys, xs = np.where(delta > 1)
    assert len(xs) > 100
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def assert_matches(viewport, chart, name, points=()):
    actual = grab(viewport)
    expected = reference(chart, viewport.devicePixelRatioF())
    destination = ROOT / "temp" / "canvas_blocks"
    destination.mkdir(parents=True, exist_ok=True)
    actual.save(str(destination / f"{name}.png"))
    expected.save(str(destination / f"{name}_reference.png"))
    actual_bbox, expected_bbox = visible_bounds(actual), visible_bounds(expected)
    assert all(abs(a - b) <= 2 for a, b in zip(actual_bbox, expected_bbox)), (
        name, actual_bbox, expected_bbox)
    for point in points:
        delta = np.abs(center_rgb(actual, point).astype(int)
                       - center_rgb(expected, point).astype(int))
        assert int(delta.max()) <= 2, (name, point, delta)


def rotated_label_bbox(image, renderer, node, commands):
    command = next(command for command in commands
                   if command[0] == "text" and command[1] == node.name)
    rect = command[2]
    r0, r1 = renderer._ring(node.level)
    center = renderer._pt((node.a0 + node.a1) / 2, (r0 + r1) / 2)
    radius = max(rect.width(), rect.height()) * 0.75 + 4
    dpr = image.devicePixelRatioF()
    left, top = round((center.x() - radius) * dpr), round((center.y() - radius) * dpr)
    cropped = image.copy(left, top, round(radius * 2 * dpr), round(radius * 2 * dpr))
    pixels = np.frombuffer(cropped.constBits(), dtype=np.uint8).reshape(
        cropped.height(), cropped.width(), 4)
    # 排除外圈白底、环间描边与相邻扇区。按相对背景亮度判断字形覆盖率，
    # 避免将 QPainter 的子像素抗锯齿从三个通道逐一阈值化。
    row, col = np.indices(pixels.shape[:2])
    dx = (left + col + 0.5) / dpr - renderer._center.x()
    dy = (top + row + 0.5) / dpr - renderer._center.y()
    distance = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dx, -dy)) % 360
    inside = ((distance > r0 + 2) & (distance < r1 - 2)
              & (angle > node.a0 + 1) & (angle < node.a1 - 1))
    bg = np.array(QColor(node.color).getRgb()[:3])
    coverage = (pixels[:, :, :3].mean(axis=2) - bg.mean()) / (255 - bg.mean())
    # 角度旋转后单个笔画可能被分摊到两列像素。保留实心笔画门槛，
    # 以累计覆盖率计算墨迹边界，避免把最外一根细笔画丢掉。
    weights = np.where(inside, np.clip(coverage, 0.0, 1.0), 0.0)
    assert np.count_nonzero(weights >= 0.5) > len(node.name) * 10, node.name
    total = float(weights.sum())

    def extent(values):
        mass = np.cumsum(values)
        return (int(np.searchsorted(mass, total * 0.01)),
                int(np.searchsorted(mass, total * 0.99)))

    x1, x2 = extent(weights.sum(axis=0))
    y1, y2 = extent(weights.sum(axis=1))
    center = [float((axis * weights).sum() / total) for axis in (col, row)]
    return [x1, y1, x2, y2], center, total


def assert_rotated_label(actual, expected, renderer, node, commands):
    actual_label, center_a, mass_a = rotated_label_bbox(actual, renderer, node, commands)
    expected_label, center_b, mass_b = rotated_label_bbox(expected, renderer, node, commands)
    assert all(abs(a - b) <= 1.25 for a, b in zip(center_a, center_b)), (
        node.name, center_a, center_b)
    assert 0.85 <= mass_a / mass_b <= 1.15, (node.name, mass_a, mass_b)
    assert all(abs(a - b) <= 2 for a, b in zip(actual_label, expected_label)), (
        node.name, actual_label, expected_label)


def hover(viewport, pos):
    global_pos = viewport.mapToGlobal(QPoint(round(pos.x()), round(pos.y())))
    event = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(pos),
                        QPointF(global_pos), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QCoreApplication.sendEvent(viewport, event)
    viewport._sync_now()


@check("漏斗逐层展开、排序、内外标签与命中")
def _():
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    data = [{"name": name, "value": value} for name, value in
            (("官网", 100), ("广告", 80), ("邮件", 60), ("搜索", 40))]
    chart.set_option({"animation": True, "title": {"text": "访问漏斗"},
                      "series": [{"type": "funnel", "name": "访问", "data": data,
                                  "sort": "descending", "gap": 3,
                                  "label": {"show": True, "position": "outer"}}]})
    chart.resize(900, 600)
    viewport = make_view(chart)
    try:
        chart.anim.stop()
        chart.anim.set_progress(0.5)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert len(model._areas) == 2
        assert model._anim_t == 0.5
        assert_matches(viewport, chart, "funnel_half")
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        assert len(model._areas) == 4
        points = [layer["poly"].boundingRect().center() for layer in renderer._layers]
        for layer, point in zip(renderer._layers, points):
            hit = renderer.hit_test(point)
            assert hit is not None and hit["name"] == layer["name"]
        assert_matches(viewport, chart, "funnel", points)
        hover(viewport, points[0])
        assert chart.tooltip.active and viewport._tooltip_scene is not None
        chart.update_option({"series": [{"type": "funnel", "name": "访问", "data": data,
                                          "sort": "ascending", "gap": 3,
                                          "label": {"show": True, "position": "inside"}}]})
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert model._source_layers is renderer._layers
        assert [layer["name"] for layer in renderer._layers] == ["搜索", "邮件", "广告", "官网"]
        labels = {command[1] for command in model._scene.commands if command[0] == "text"}
        assert "搜索 40" in labels
        assert_matches(viewport, chart, "funnel_inside")
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert_matches(viewport, chart, "funnel_dark")
    finally:
        viewport.close()
        chart.close()
        ThemeManager.instance().set_mode("light")
        pump(100)


@check("旭日层级环、旋转标签与深层命中")
def _():
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({"animation": True, "title": {"text": "层级分布"},
                      "series": [{"type": "sunburst", "name": "分布", "data": HIERARCHY,
                                  "label": {"show": True, "minAngle": 8}}]})
    chart.resize(900, 600)
    viewport = make_view(chart)
    try:
        chart.anim.stop()
        chart.anim.set_progress(0.5)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert len(model._areas) == len(renderer._nodes) == 8
        assert any(command[0] == "rotate" for command in model._scene.commands)
        assert_matches(viewport, chart, "sunburst_half")
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        points = []
        for node in renderer._nodes:
            if node.level == 0:
                continue
            r0, r1 = renderer._ring(node.level)
            point = renderer._pt((node.a0 + node.a1) / 2, r0 + (r1 - r0) * 0.25)
            hit = renderer.hit_test(point)
            assert hit is not None and hit["depth"] == node.level
            points.append(point)
        actual, expected = grab(viewport), reference(chart, viewport.devicePixelRatioF())
        renderer.opt["label"]["show"] = False
        try:
            no_labels = reference(chart, viewport.devicePixelRatioF())
        finally:
            renderer.opt["label"]["show"] = True
        for node in renderer._nodes:
            if not node.name:
                continue
            assert_rotated_label(actual, expected, renderer, node, model._scene.commands)
            try:
                rotated_label_bbox(no_labels, renderer, node, model._scene.commands)
            except AssertionError:
                pass
            else:
                raise AssertionError(f"无字对照被误判为标签 {node.name}")
        assert_matches(viewport, chart, "sunburst", points)
        hover(viewport, points[0])
        assert chart.tooltip.active and viewport._tooltip_scene is not None
        chart.update_option({"series": [{"type": "sunburst", "name": "分布", "data": HIERARCHY,
                                          "radius": ["10%", "85%"],
                                          "label": {"show": True, "minAngle": 5}}]})
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        model = viewport._line_views[0]
        assert model._source_nodes is chart.series_renderers[0]._nodes
        assert len(model._areas) == 8
        assert_matches(viewport, chart, "sunburst_update")
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert_matches(viewport, chart, "sunburst_dark")
    finally:
        viewport.close()
        chart.close()
        ThemeManager.instance().set_mode("light")
        pump(100)


@check("旭日图同名标签按角度独立绘制，重复帧复用纹理")
def _():
    chart = ChartWidget()
    chart.set_option({"animation": False, "series": [{
        "type": "sunburst",
        "data": [{"name": "同名", "value": v} for v in (5, 4, 3)],
    }]})
    chart.resize(900, 600)
    viewport = make_view(chart)
    try:
        actual = grab(viewport)
        expected = reference(chart, viewport.devicePixelRatioF())
        renderer = chart.series_renderers[0]
        commands = viewport._line_views[0]._scene.commands
        assert len(renderer._nodes) == 3
        for node in renderer._nodes:
            assert_rotated_label(actual, expected, renderer, node, commands)
        cache = chart._uikit_chart_labels
        images = {key: item[0] for key, item in cache._labels.items() if key[0] == "同名"}
        assert len(images) == 3
        viewport._sync_now()
        grab(viewport)
        assert all(cache._labels[key][0] is image for key, image in images.items())
        assert cache._bytes == sum(item[3] for item in cache._labels.values())
        assert cache._bytes <= cache.MAX_BYTES and len(cache._labels) <= cache.MAX_LABELS
    finally:
        viewport.close()
        chart.close()
        pump(100)


@check("矩形树图透明度、层级命中、面包屑与间隙更新")
def _():
    ThemeManager.instance().apply(app)
    chart = ChartWidget()
    chart.set_option({"animation": True, "title": {"text": "矩形树图"},
                      "series": [{"type": "treemap", "name": "库存", "data": HIERARCHY,
                                  "breadcrumb": {"show": True}, "gapWidth": 1,
                                  "label": {"show": True}}]})
    chart.resize(900, 600)
    viewport = make_view(chart)
    try:
        chart.anim.stop()
        chart.anim.set_progress(0.5)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert len(model._areas) == len(renderer._nodes) == 8
        assert {color.alpha() for _path, color in model._areas} == {157}
        labels = {command[1] for command in model._scene.commands if command[0] == "text"}
        assert "水果 / 饮料" in labels
        assert_matches(viewport, chart, "treemap_half")
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        points = []
        for node in renderer._nodes:
            if node.children:
                continue
            point = node.rect.center()
            hit = renderer.hit_test(point)
            assert hit is not None and hit["name"] == node.name and hit["depth"] == node.depth
            points.append(point)
        assert_matches(viewport, chart, "treemap", points)
        hover(viewport, points[0])
        assert chart.tooltip.active and viewport._tooltip_scene is not None
        updated = [{"name": "水果", "children": [
            {"name": "苹果", "children": [{"name": "红富士", "value": 5},
                                          {"name": "青苹果", "value": 1}]},
            {"name": "香蕉", "value": 4}]},
            {"name": "饮料", "children": [{"name": "咖啡", "value": 6},
                                          {"name": "茶", "value": 3}]}]
        chart.update_option({"series": [{"type": "treemap", "name": "库存", "data": updated,
                                          "breadcrumb": {"show": True}, "gapWidth": 4,
                                          "label": {"show": True}}]})
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        viewport._sync_now()
        renderer = chart.series_renderers[0]
        model = viewport._line_views[0]
        assert model._source_nodes is renderer._nodes
        assert {color.alpha() for _path, color in model._areas} == {255}
        assert_matches(viewport, chart, "treemap_update")
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert_matches(viewport, chart, "treemap_dark")
        for enabled in (False, True, False):
            chart.update_option({
                "legend": {"show": True, "orient": "vertical", "left": 0},
                "series": [{"type": "treemap", "name": "库存", "data": updated,
                            "breadcrumb": {"show": enabled},
                            "label": {"show": False, "fontSize": 24}}],
            })
            chart.anim.stop()
            chart.anim.set_progress(1.0)
            viewport._sync_now()
            renderer = chart.series_renderers[0]
            commands = viewport._line_views[0]._scene.commands
            labels = [cmd[1] for cmd in commands if cmd[0] == "text"]
            assert labels == (["水果 / 饮料"] if enabled else [])
            if enabled:
                assert chart._content_rect().contains(renderer._crumb_rect)
                assert not any(n.rect.intersects(renderer._crumb_rect) for n in renderer._nodes)
            else:
                assert not renderer._crumb and renderer._crumb_rect.isEmpty()
            assert_matches(viewport, chart, f"treemap_path_{enabled}")
    finally:
        viewport.close()
        chart.close()
        ThemeManager.instance().set_mode("light")
        pump(100)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
