# -*- coding: utf-8 -*-
"""医疗视口的设备恢复、混合几何、空态、离屏与真实画布对照。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import delete
from InstructionX_UIKit import ThemeManager
app = QApplication.instance() or QApplication([])
theme = ThemeManager.instance()
theme.apply(app)
theme.set_mode('light')


def settle(ms=40):
    QTest.qWait(ms)
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def expose(w, width=860, height=472):
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    w.setWindowFlag(Qt.WindowTransparentForInput)
    w.resize(width, height)
    w.show()
    settle(120)


def dispose(w):
    w.close()
    delete(w)
    settle()

from InstructionX_UIKit.medical._render.view import View, ink, pen, label


class Plot(View):
    def _paint(self, p):
        p.fillRect(QRectF(self.rect()), ink('bg.base'))
        p.setPen(pen("primary", 3))
        p.drawLine(QPointF(20, 20), QPointF(140, 20))
        p.drawLine(QPointF(140, 20), QPointF(140, 110))
        label(p, QRectF(10, 28, 100, 40), '原生', 'text.primary')


w = Plot()
expose(w, 360, 210)
native = app.platformName() not in ('minimal', 'minimalegl', 'offscreen')
print(w.render_info())
assert w.backend == ('canvas' if native else 'raster')
for color in ('light', 'dark'):
    theme.set_mode(color)
    w.hide()
    assert not w._running()
    w.resize(420, 220)
    w.show()
    settle()
    assert w._running()
    img = w.grab().toImage()
    r = w.devicePixelRatioF()
    assert img.size() == w.size() * r
    for x, y, role in [(50, 20, 'primary'), (190, 100, 'bg.base'), (140, 55, 'primary')]:
        got = img.pixelColor(round(x*r), round(y*r))
        assert max(abs(c-d) for c, d in zip(got.getRgb(), ink(role).getRgb())) < 8, (got, ink(role))
    before = w.render_info()['generation']
    w.rebuild_surface()
    settle()
    assert w.render_info()['generation'] > before
    assert w.backend == ('canvas' if native else 'raster')
if native:
    w._surface._fail()
    settle()
    assert w.backend == 'raster' and w.render_info()['failure']
    w.rebuild_surface()
    settle()
    assert w.backend == 'canvas'
dispose(w)
print("医疗视口绘制与重建通过")
