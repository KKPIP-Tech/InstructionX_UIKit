# -*- coding: utf-8 -*-
"""三维操作失去捕获和交错缩放不会引起下一次移动跳变。"""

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


from PySide6.QtCore import QPoint
from PySide6.QtGui import QMouseEvent, QWheelEvent
from InstructionX_UIKit import medical as m
import numpy as np


def pointer(kind, delta, *, held=True, modifiers=Qt.NoModifier):
    p = start+QPointF(*delta)
    event = QMouseEvent(kind, p, view.mapToGlobal(p),
                        Qt.NoButton if kind == QEvent.MouseMove else Qt.MiddleButton,
                        Qt.MiddleButton if held else Qt.NoButton, modifiers)
    app.sendEvent(view, event)


def camera():
    return view.plane_state()["preview"] if isinstance(view, m.MprView) else view.camera()


ref = m.DocumentRef(m.SourceToken("record", 1), "one")
for view in (m.MeshView(), m.VolumeView(), m.MprView()):
    view.resize(1030, 670)
    if isinstance(view, m.MeshView):
        view.set_document(m.Mesh(ref, [[-1, -1, 0], [1, -1, 0], [0, 1, 0]], [[0, 1, 2]], partition="a"))
        view.set_clip((1., 0., 0., -.1))
    else:
        view.set_document(m.Volume(ref, np.ones((27, 25, 19), np.int16), m.Geometry(np.eye(4), "LPS", "mm", "affine")))
    start = (view._part("spaceView").rect if isinstance(view, m.MprView) else view._region()).center()
    for reason in (QEvent.UngrabMouse, QEvent.WindowDeactivate, "disable", "hover", "escape"):
        pointer(QEvent.MouseButtonPress, (0, 0))
        old = camera()["angles"]
        pointer(QEvent.MouseMove, (37., -44.))
        moved = camera()["angles"]
        assert moved != old
        if reason == "disable":
            view.setEnabled(False)
            view.setEnabled(True)
        elif reason == "hover":
            pointer(QEvent.MouseMove, (61, -63), held=False)
        elif reason == "escape":
            QTest.keyClick(view, Qt.Key_Escape)
        else:
            app.sendEvent(view, QEvent(reason))
        assert view._drag is None
        pointer(QEvent.MouseMove, (79., -71.), held=False)
        pointer(QEvent.MouseButtonRelease, (80., -75.), held=False)
        assert moved == camera()["angles"]
        if isinstance(view, m.MeshView):
            assert view._clip is not None

    for i in range(2):
        pointer(QEvent.MouseButtonPress, (15, -5), modifiers=Qt.ShiftModifier)
        pointer(QEvent.MouseMove, (29.25, 4.75))
        pan = camera()["pan"]
        pos = start+QPointF(56.5, 67.5)
        event = QWheelEvent(pos, view.mapToGlobal(pos), QPoint(), QPoint(0, 120),
                            Qt.MiddleButton, Qt.NoModifier, Qt.ScrollUpdate, False)
        app.sendEvent(view, event)
        new = camera()["pan"]
        assert event.isAccepted() and new != pan
        pointer(QEvent.MouseButtonRelease, (31.75, .25), held=False)
        np.testing.assert_allclose(camera()["pan"], (new[0]+2.5, new[1]-4.5))
    dispose(view)
print("通过 失去捕获、窗口停用、禁用、漏发松手与取消后终止旋转，缩放后继续平移不跳动")
