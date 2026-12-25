# -*- coding: utf-8 -*-
"""体绘制曲线 64 节点、查找表端点、设备参数和源纹理复用。"""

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
from InstructionX_UIKit.medical import VolumeView, TransferCurve
from PySide6.QtGui import QColor

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


points = tuple((i/63, QColor(i*4, 255-i*4, i*2), i/63) for i in range(64))
w = VolumeView(controls=False)
w.set_document(vol)
if native:
    expose(w, 316, 240)
for i, mode in enumerate(("linear", "step", "smooth")):
    curve = TransferCurve(points, mode, i)
    table = curve.table()
    assert table.shape == (4096, 4) and not table.flags.writeable
    assert np.allclose(table[0], (0., 1., 0., 0.))
    assert np.allclose(table[-1], (252/255, 3/255, 126/255, 1.))
    assert np.allclose(curve.sample([0., .5, 1.])[:, 3], [0., 31/63 if i == 1 else .5, 1.])
    assert np.isclose(curve.sample(.25/63)[3], (.25, 0., .15625)[i]/63)
    assert np.isclose(curve.sample(50/63)[3], 50/63)
    w.set_transfer(curve)
    layer = w._layer()
    assert layer.source is vol and np.allclose(layer.parts[0].nodes[:, 0], np.arange(64)/63)
    assert np.allclose(layer.parts[0]._color(np.linspace(0, 1, 4096)), table)
    if native:
        settle()
        assert w.backend == "rhi" and w._surface.state.upload_count == 1
        assert not w.grab().isNull()
rejects(lambda: TransferCurve(points+points[-1:]), "volume.transfer")
rejects(lambda: TransferCurve((points[0], (.999999999, points[1][1], 1.), points[-1])), "volume.transfer")
rejects(lambda: curve.table(65537), "volume.table")
rejects(lambda: curve.sample(np.nan), "volume.position")
dispose(w)
print("通过：64 节点、端点、线性及平滑和阶梯插值、同源查找表更新", app.platformName())
