# -*- coding: utf-8 -*-
"""Blueprint 的 Canvas 网格路径组与软件平铺位置。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.qt_workspace import dispose, expose, passive

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def pump(milliseconds=100):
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


@check("Canvas 网格路径组复用，后端由 Qt 选择")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "节点", node_id="a")
    node.pos = QPointF(80, 90)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    try:
        viewport._sync_now()
        commands = viewport._static_scene.commands
        assert any(command[0] == "grid_pattern" for command in commands), commands[:3]
        assert not any(command[0] == "fill" and command[1].commandsSize() > 100
                       for command in commands)
        pump(150)
        viewport._sync_now()
        renderer = viewport._canvas_renderer
        assert len(renderer._grid_cache) == 1
        assert viewport.rhi_api() and viewport.rhi_api().lower() != "null"
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("五种 DPR 和六种缩放的网格点位没有累积误差")
def _():
    canvas = BlueprintCanvas(BlueprintGraph())
    canvas.resize(900, 600)
    background = QColor(T("color.bg.base"))
    try:
        for ratio in (1.0, 1.25, 1.5, 1.75, 2.0):
            canvas.devicePixelRatioF = lambda: ratio
            for zoom in (1.0, 1.25, 1.15, 0.55, 1.7, 2.5):
                canvas.set_zoom(zoom)
                image = QImage(round(900 * ratio), round(600 * ratio), QImage.Format_RGBA8888)
                image.setDevicePixelRatio(ratio)
                image.fill(background)
                painter = QPainter(image)
                try:
                    canvas._draw_grid(painter)
                finally:
                    painter.end()
                pixels = np.frombuffer(image.constBits(), np.uint8).reshape(
                    image.height(), image.width(), 4)
                ink = np.any(pixels[:, :, :3] != background.getRgb()[:3], axis=2)
                step = canvas._grid_spacing()
                assert 18 <= step <= 72
                for axis, offset, length in ((0, canvas._offset.x(), canvas.width()),
                                             (1, canvas._offset.y(), canvas.height())):
                    positions = np.nonzero(ink.any(axis=axis))[0]
                    assert positions.size
                    clusters = np.split(positions, np.where(np.diff(positions) > 1)[0] + 1)
                    centers = np.array([c.mean() + 0.5 for c in clusters])
                    error = np.abs((centers / ratio - offset + step / 2) % step - step / 2)
                    assert len(centers) >= length / step - 2
                    assert max(error) < 2.5, (axis, ratio, zoom, max(error))
    finally:
        canvas.close()


@check("节点位移与平移复用网格，缩放改变间距及调整尺寸重新生成点阵")
def _():
    from InstructionX_UIKit.blueprint.canvas_scene import build_blueprint_scenes
    graph = BlueprintGraph()
    node = BlueprintNode("test", "节点")
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)

    def current():
        static, component, _, key = build_blueprint_scenes(canvas)
        assert static.key[1] is key and component.key is key
        return next(c[2] for c in static.commands if c[0] == "grid_pattern")

    try:
        path = current()
        node.pos = QPointF(25, 50)
        node.changed.emit()
        assert current() is path
        canvas.resize(887, 673)
        resized = current()
        assert resized is not path and resized.commandsSize() > path.commandsSize()
        canvas._offset += QPointF(4.2, 3.7)
        moved = current()
        assert moved is resized
        canvas.set_zoom(1.25)
        assert current() is not moved
    finally:
        canvas.close()


@check("八组网格路径有界复用，平移保留几何，尺寸变化释放旧几何")
def _():
    from InstructionX_UIKit.charts.canvas_item_viewport import _CanvasItemRenderer

    class Painter:
        def __init__(self):
            self.paths = {}
            self.origin = None

        def save(self):
            assert self.origin is None

        def translate(self, x, y):
            self.origin = (x, y)

        def restore(self):
            self.origin = None

        def setFillStyle(self, _color):
            pass

        def fill(self, path, group):
            assert self.origin == (ox, 0)
            assert group not in self.paths or self.paths[group] is path
            self.paths[group] = path

        def removePathGroup(self, group):
            del self.paths[group]

    renderer = _CanvasItemRenderer()
    painter = Painter()
    color = QColor(T("color.border"))
    for index in range(20):
        path = object()
        for width, ox in ((720, 0), (720, 5), (980, 5)):
            if width == 980:
                path = object()
            for _ in range(2):
                renderer.grid_pattern(QRectF(0, 0, width, 480), path, ox, 0,
                                      24 + index, color, painter)
            assert len(renderer._grid_cache) == len(painter.paths) == min(index + 1, 8)
            assert painter.origin is None


@check("亮暗主题小数平移与逐点绘制在真实 Canvas 上保持一致")
def _():
    from PySide6.QtCanvasPainter import QCanvasPainterWidget, QCanvasPath
    from InstructionX_UIKit.blueprint.canvas import GRID_DOT_R
    from InstructionX_UIKit.blueprint.canvas_scene import _grid_scene
    from InstructionX_UIKit.charts.canvas_static import CanvasStaticScene

    def reference(canvas):
        step = canvas._grid_spacing()
        ox, oy = canvas._offset.x() % step, canvas._offset.y() % step
        path = QCanvasPath()
        x = ox - step if ox else 0
        while x <= canvas.width() + step:
            y = oy - step if oy else 0
            while y <= canvas.height() + step:
                path.ellipse(QRectF(x - GRID_DOT_R, y - GRID_DOT_R,
                                    GRID_DOT_R * 2, GRID_DOT_R * 2))
                y += step
            x += step
        rect = QRectF(canvas.rect()).adjusted(-1, -1, 1, 1)
        return CanvasStaticScene([
            ("fill_rect", rect, QColor(T("color.bg.base"))),
            ("fill", path, QColor(T("color.border"))),
        ], None)

    def capture(view, scene):
        view._static_scene = scene
        image = QCanvasPainterWidget.grabFramebuffer(view).convertToFormat(QImage.Format_RGBA8888)
        return np.frombuffer(image.constBits(), np.uint8).reshape(
            image.height(), -1, 4)[:, :image.width(), :3].copy()

    for mode in ("light", "dark"):
        ThemeManager.instance().set_mode(mode)
        for index in range(min(2, len(app.screens()))):
            canvas = BlueprintCanvas(BlueprintGraph())
            passive(canvas)
            try:
                expose(canvas, app.screens()[index], 673, 471)
                view = canvas._viewport
                assert view.active_backend() == "canvas-widget"
                worst = []
                for zoom in (1, 1.15, 0.55, 0.25, 1.7, 2.5):
                    canvas._zoom = zoom
                    for point in ((0, 0), (21, 4), (2.25, 9.75), (-90.804, 62.5),
                                  (100.5, -47.25), (-115.3, -780.2)):
                        canvas._offset = QPointF(*point)
                        before = capture(view, reference(canvas))
                        after = capture(view, _grid_scene(canvas))
                        diff = np.abs(after.astype(np.int16) - before).max(axis=2)
                        assert before.std() > 0.4
                        assert diff.mean() < 0.001 and diff.max() <= 10, (zoom, point, diff.max())
                        worst.append(int(diff.max()))
                print(f"  {mode} DPR {view.devicePixelRatioF()} 共 {len(worst)} 组，最大差值 {max(worst)}")
            finally:
                dispose(canvas)
    ThemeManager.instance().set_mode("light")


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
