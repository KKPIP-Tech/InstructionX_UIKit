# -*- coding: utf-8 -*-
"""影像层共用设备、事件分派、源移除和资源清理。"""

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
from InstructionX_UIKit.medical import DocumentRef, Geometry, Volume, SourceToken, MedicalError

token = SourceToken("target", 1)
ref = DocumentRef(token, "grid")
geo = Geometry(np.diag([.5, .8, 1., 1.]), "LPS", "mm", "affine")
z, y, x = np.indices((16, 20, 24))
a = (x*7+y*10+z*18-300).astype(np.int16)
vol = Volume(ref, a, geo)
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")
from InstructionX_UIKit.medical import ImageViewport, FrameRef, MprView
from InstructionX_UIKit.medical._layer import Layer
from InstructionX_UIKit.medical._render.layers import Plane


class Echo(Layer):
    def __init__(self, view):
        super().__init__()
        self.keys = 0
        self.parts = 0
        self.paintings = 0
        view.add_layer(self)

    def _attachment(self, base):
        return Plane(vol, 0., 600.)

    def _decorate_part(self, painter, part):
        self.parts += 1

    def _draw(self, painter, rect):
        self.parts += 1

    def _paint_reference(self, painter, base):
        self.paintings += 1

    def _handle(self, kind, event):
        if kind == "key" and event.key() == Qt.Key_Space:
            self.keys += 1
            return True
        return False


for w, source in ((MprView(layout="axial"), vol), (ImageViewport(), FrameRef(ref, a[0], geo))):
    w.set_document(source)
    probe = Echo(w)
    expose(w, 454, 280)
    assert probe.parts > 0
    assert native or probe.paintings
    for _ in range(3):
        QTest.keyClick(w, Qt.Key_Space)
        w._refresh()
        settle()
    assert probe.keys == 3
    if native:
        assert w.backend == "rhi" and w.render_info()["layer_uploads"] == 1
        assert w.render_info()["layer_bytes"] >= vol.voxels.nbytes
    probe.set_visible(False)
    settle()
    QTest.keyClick(w, Qt.Key_Space)
    assert w.render_info()["layer_bytes"] == 0 and probe.keys == 3
    probe.set_visible(True)
    settle()
    probe.detach()
    settle()
    assert w.render_info()["layer_bytes"] == 0
    w.add_layer(probe)
    settle()
    w.clear()
    settle()
    assert w.render_info()["layer_bytes"] == 0
    dispose(w)
print("通过：两种影像宿主的分区分发、资源独立释放和共享提交", app.platformName())
