# -*- coding: utf-8 -*-
"""同一原生渲染目标内的多纹理显示、裁剪和可见资源上限。"""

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


import numpy as np
from InstructionX_UIKit.medical import FrameRef, DocumentRef, SourceToken
from InstructionX_UIKit.medical._render.layers import Plane, PlaneGrid
from InstructionX_UIKit.medical._render.view import View
from InstructionX_UIKit.medical._render.view import ink


class Tiles(View):
    _preferred = "rhi"

    def __init__(self):
        super().__init__()
        self.parts = []

    def _layer(self):
        return PlaneGrid(tuple(self.parts))

    def _paint(self, p):
        p.fillRect(self.rect(), ink("medical.bar"))
        for key, (x, y, r, b), plane in self.parts:
            p.fillRect(QRectF(x*self.width(), y*self.height(), (r-x)*self.width(), (b-y)*self.height()),
                       ink("medical.image") if key == "0" else ink("medical.bright"))


token = SourceToken("canvas", 1)
frames = [FrameRef(DocumentRef(token, str(k)), np.full((16, 16), k*36, "u1")) for k in range(8)]
units = [Plane(f, 127.5, 255., background="medical.image") for f in frames]


def assign(v, order):
    v.parts = [(str(i), (j%4*.25, j//4*.5, (j%4+1)*.25, (j//4+1)*.5), units[i])
               for j, i in enumerate(order)]
    v._refresh()
    settle(80)


v = Tiles()
assign(v, range(8))
expose(v, 607, 363)
assert all(np.isclose(u.display(.25, .75), k*36/255) for k, u in enumerate(units))
if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    for order in (list(range(8)), list(reversed(range(8)))):
        assign(v, order)
        image = v.grab().toImage()
        print(v.render_info(), image.size())
        assert v.backend == "rhi" and v._surface.state.upload_count == 8
        for j, k in enumerate(order):
            for x in (.05, .96):
                c = image.pixelColor(int(image.width()*(j%4+x)/4), int(image.height()*(j//4+.55)/2))
                assert abs(c.red()-k*36) <= 2, (j, k, c.red())
    b = v.render_info()["resident_bytes"]
    assign(v, [1, 2])
    assert v.render_info()["resident_bytes"] == b//4
assign(v, [])
assert not v.render_info()["resident_bytes"]
dispose(v)
print("通过：同窗图块顺序、边界和离开可见区释放", app.platformName())
