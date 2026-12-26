# -*- coding: utf-8 -*-
"""三维拖动期间同步外部姿态，屏幕坐标连续。"""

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
editor = m.TransferFunctionEditor()
for view in (m.MeshView(), m.VolumeView(), m.MprView(), editor.preview()):
    view.resize(1030, 670)
    if isinstance(view, m.MeshView):
        view.set_document(m.Mesh(ref, [[-1, -1, 0], [1, -1, 0], [0, 1, 0]], [[0, 1, 2]], partition="a"))
        view.set_clip((1., 0., 0., -.1))
    else:
        view.set_document(m.Volume(ref, np.ones((27, 25, 19), np.int16), m.Geometry(np.eye(4), "LPS", "mm", "affine")))
    start = (view._part("spaceView").rect if isinstance(view, m.MprView) else view._region()).center()
    apply = view.set_preview if isinstance(view, m.MprView) else view.set_camera
    pointer(QEvent.MouseButtonPress, (0, 0))
    pointer(QEvent.MouseMove, (45., 21.))
    apply(angles=(91., 89.999, 144.))
    pointer(QEvent.MouseButtonRelease, (47., 20.), held=False)
    first = camera()["angles"]
    # 完全相同的宿主姿态上只走最后一小段。
    apply(angles=(91., 89.999, 144.))
    pointer(QEvent.MouseButtonPress, (45., 21.))
    pointer(QEvent.MouseButtonRelease, (47., 20.), held=False)
    np.testing.assert_allclose(camera()["angles"], first, atol=1.e-8)

    if not isinstance(view, m.MprView):
        pointer(QEvent.MouseButtonPress, (0, 0))
        pointer(QEvent.MouseMove, (18., 24.))
        QTest.keyClick(view, Qt.Key_Right)
        keyed = camera()["angles"]
        pointer(QEvent.MouseButtonRelease, (41., 4.), held=False)
        first = camera()["angles"]
        apply(angles=keyed)
        pointer(QEvent.MouseButtonPress, (18., 24.))
        pointer(QEvent.MouseButtonRelease, (41., 4.), held=False)
        np.testing.assert_allclose(camera()["angles"], first, atol=1.e-8)

    pointer(QEvent.MouseButtonPress, (1, -2), modifiers=Qt.ShiftModifier)
    pointer(QEvent.MouseMove, (36., -31.))
    apply(pan=(-27.25, 14.75))
    pointer(QEvent.MouseMove, (38., -33.5))
    np.testing.assert_allclose(camera()["pan"], (-25.25, 12.25))
    pointer(QEvent.MouseButtonRelease, (30., -41.75), held=False)
    np.testing.assert_allclose(camera()["pan"], (-33.25, 4.))

    pointer(QEvent.MouseButtonPress, (10., 45.))
    pointer(QEvent.MouseMove, (56., 9.))
    view.reset_view()
    before = camera()
    pointer(QEvent.MouseButtonRelease, (80., 48.), held=False)
    assert before == camera()
    dispose(editor if view is editor.preview() else view)
print("通过 三维拖动中宿主相机联动、方向键微调与复位后的松手")
