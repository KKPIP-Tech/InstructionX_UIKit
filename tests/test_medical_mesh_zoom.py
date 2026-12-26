# -*- coding: utf-8 -*-
"""三维网格滚轮和触控板围绕指针位置缩放。"""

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
from PySide6.QtCore import QPoint
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.sections import rotation


from PySide6.QtGui import QWheelEvent


def wheel(view, anchor, amount, *, touch=False):
    event = QWheelEvent(anchor, view.mapToGlobal(anchor),
                        QPoint(0, amount) if touch else QPoint(),
                        QPoint() if touch else QPoint(0, amount),
                        Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
    app.sendEvent(view, event)
    assert event.isAccepted()

ref = m.DocumentRef(m.SourceToken("source", 2), "jaw")
mesh = m.Mesh(ref, [[-1, -1, 0], [1, -1, 0], [0, 1, 0]], [[0, 1, 2]], partition="jaw")
view = m.MeshView()
view.resize(1030, 675)
view.set_document(mesh)
view.set_camera(angles=(12, 45, -30), pan=(16., 2.))
target = (.185, -.12, 0.)
anchor = view.project("jaw", target)
for i in range(4):
    for amount, touch in ((120, False), (-100, True)):
        old = view.camera()
        wheel(view, anchor, amount, touch=touch)
        assert (view.project("jaw", target)-anchor).manhattanLength() < 1.e-6
        np.testing.assert_allclose(view.pick(anchor)["local"], target, atol=1.e-6)
        assert (view.camera()["zoom"] > old["zoom"]) == (amount > 0)
        assert view.camera()["angles"] == old["angles"]
view.set_camera(zoom=128.)
old = view.camera()
wheel(view, anchor, 120)
assert view.camera() == old
view.reset_view()
assert view.camera()["pan"] == (0., 0.) and view.camera()["zoom"] == 1.
dispose(view)
print("通过 在斜视和平移后的网格上按光标缩放，触控板、拾取和缩放端点一致")
