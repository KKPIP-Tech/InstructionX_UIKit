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
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import T, ThemeManager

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
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    canvas.activateWindow()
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


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
