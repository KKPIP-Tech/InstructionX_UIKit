# -*- coding: utf-8 -*-
"""同张设备表面三切面与三维拾取的修订和上传次数。"""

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
from dataclasses import replace
from InstructionX_UIKit.medical import DocumentRef, Geometry, Volume, SourceToken, MedicalError

token = SourceToken("target", 1)
ref = DocumentRef(token, "grid")
matrix = np.diag([.5, .8, 1., 1])
matrix[:3, 3] = (5., 8., -1.)
matrix[0, 2] = .125
geo = Geometry(matrix, "LPS", "mm", "affine")
z, y, x = np.indices((16, 20, 24))
a = (x*7+y*10+z*18-300).astype(np.int16)
vol = Volume(ref, a, geo, dimensions={"reference": "space"}, slope=2, intercept=-16)
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")

from InstructionX_UIKit.medical import MprView

w = MprView()
w.set_document(vol)
w.set_preview(angles=(11, 22, -18), crop=((.1, .9), (.05, .94), (0., 1.)))
expose(w, 564 if native else 240, 370 if native else 165)
preview = w._part("spaceView")
point = preview.rect.center().toPoint()
hit = preview.pick(w._layer(), QPointF(point))
assert hit is not None
QTest.mouseClick(w, Qt.LeftButton, pos=point)
assert np.allclose(w.position()["world"], hit["world"])
before = w._volume_angles
QTest.mousePress(w, Qt.LeftButton, pos=point)
QTest.mouseRelease(w, Qt.LeftButton, pos=point+QPointF(14, 12).toPoint())
assert w._volume_angles != before
for name in ("axial", "coronal", "sagittal"):
    pos = w.world_to_view(name, hit["world"])
    assert np.allclose(w.view_to_world(pos, name), hit["world"])
w.set_preview(mode="minip")
assert w._part("spaceView").mode == "minip"
settle()
if native:
    info = w.render_info()
    assert info["uploaded_bytes"] == vol.voxels.nbytes and info["backend"] == "rhi", info
dispose(w)
print("通过 单次上传、体绘制分区旋转与反查交点", app.platformName())
