# -*- coding: utf-8 -*-
"""真实回波纹理回读与双精度软件参考逐像素对照，独立于性能计时。"""

import os
from pathlib import Path
import sys

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 回波 QRhi 回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit._instruments.drawing import ink
from InstructionX_UIKit._instruments.echo import EchoGrid, PolarView
from InstructionX_UIKit._instruments.echo_rhi import EchoLayer, EchoSurface
from tests.perf.qt_workspace import dispose, passive
from tests.perf.qt_window_check import checked_callbacks


class Window(QWidget):
    layer = None

    def _echo_layer(self):
        return self.layer


def pixels(img):
    image = img.convertToFormat(QImage.Format_RGB32)
    return np.frombuffer(image.constBits(), np.uint32).reshape(image.height(), image.width()).copy()


def check_delta(layer, actual, dpr):
    """限制总误差，并确认每一个差异仅位于门或束的边界。"""
    ref = QImage(actual.size(), QImage.Format_RGB32)
    ref.setDevicePixelRatio(dpr)
    v, grid = layer.view, layer.grid
    ref.fill(ink("bg.muted" if v.full else "bg.base"))
    with QPainter(ref) as p:
        p.drawImage(QPointF(), grid.image(v, layer.box, dpr))
    different = pixels(actual) != pixels(ref)
    y, x = np.where(different)
    assert different.mean() < .00015, (grid.rows, grid.cols, v.angle, different.mean())
    dx, dy = (x+.5)/dpr-v.center.x(), (y+.5)/dpr-v.center.y()
    radius = np.hypot(dx, dy) / v.radius
    angle = np.degrees(np.arctan2(dx, -dy)) - v.angle
    if v.full:
        row = (angle % 360) * grid.rows / 360
        edge = np.zeros_like(angle, bool)
    else:
        mid = (v.start+v.stop) / 2
        angle = ((-angle if v.vertical else angle) - mid + 180) % 360 + mid - 180
        row = (angle-v.start) * (grid.rows-1) / (v.stop-v.start)
        edge = np.minimum(abs(angle-v.start), abs(angle-v.stop)) < .0002
    col = radius*grid.cols
    assert np.all(edge | (abs(row % 1 - .5) < .001) | (abs(col-np.rint(col)) < .001))
    return len(x)


def check_projection(app):
    w = Window()
    passive(w)
    w.setWindowFlag(Qt.FramelessWindowHint)
    w.setWindowFlag(Qt.WindowStaysOnBottomHint)
    w.setScreen(app.primaryScreen())
    w.resize(523, 377)
    surface = EchoSurface(w)
    failures = []
    surface.failed.connect(failures.append)
    surface.setGeometry(w.rect())
    w.show()
    assert QTest.qWaitForWindowExposed(w, 4000)
    QTest.qWait(150)
    rng = np.random.default_rng(314)
    cases = ((161, 104, False, False, 0), (7, 3, False, True, 90),
             (30, 13, True, False, 259), (720, 192, True, False, 275.47),
             (49, 91, False, False, -120), (1, 1, True, False, 0),
             (1, 2, False, True, 280), (9, 131, False, False, 8.25))
    total = 0
    for rows, cols, full, vertical, angle in cases:
        for mode in ("dark", "light"):
            ThemeManager.instance().set_mode(mode)
            data = rng.integers(0, 5, (rows, cols), dtype=np.uint8)
            valid = rng.random(data.shape) > .32
            reason = np.where(rng.random(data.shape) > .43, "blocked", "")
            view = PolarView(QPointF(280.2, 180.5), 166.3, 30, angle, full, -68, 70, vertical)
            w.layer = EchoLayer(EchoGrid(data, valid, reason), view, QRectF(w.rect()))
            surface.update()
            app.processEvents()
            assert not failures, failures
            total += check_delta(w.layer, surface.grabFramebuffer(), w.devicePixelRatioF())
            assert surface._state.uploaded is w.layer.grid
    w.layer = None
    surface.update()
    app.processEvents()
    assert np.all(pixels(surface.grabFramebuffer()) == ink("bg.base").rgba())
    assert surface._state.uploaded is None
    assert not failures, failures
    api = surface.rhi().backendName()
    print(f"[通过] {api} 全周、跨北、扇面、剖面、遮挡和清空，16 组边界差异合计 {total} 像素")
    dispose(w)
    assert surface._state.device is None


if __name__ == "__main__":
    with checked_callbacks():
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        ThemeManager.instance().apply(app)
        check_projection(app)
