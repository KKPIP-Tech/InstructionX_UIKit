# -*- coding: utf-8 -*-
"""三维世界坐标不能被控件的键盘和指针焦点覆盖。"""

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
from PySide6.QtGui import QImage, QPainter
from InstructionX_UIKit import medical as m

ref = m.DocumentRef(m.SourceToken("session", 1), "scan")
data = np.arange(16**3, dtype=np.uint16).reshape(16, 16, 16)
vol = m.Volume(ref, data, m.Geometry(np.eye(4), "LPS", "mm", "affine"))
view = m.VolumeView()
view.resize(940, 560)
view.set_document(vol)
target = (6., 7., 8.)
view.set_camera(angles=(-21., 80., 184.), focus=target, perspective=False)


def verify():
    assert view.camera()["focus"] == target
    assert view.project(target) == view._region().center()
    image = QImage(view.size(), QImage.Format_ARGB32_Premultiplied)
    with QPainter(image) as painter:
        view._overlay(painter)


verify()
QTest.keyClick(view, Qt.Key_F6)
verify()
QTest.keyClick(view, Qt.Key_Right)
verify()
for key in ("mip", "composite"):
    QTest.mouseClick(view, Qt.LeftButton, pos=view._buttons[key][0].center().toPoint())
    assert view.camera()["mode"] == key
    verify()
for key in ("alpha", "fov"):
    QTest.mouseClick(view, Qt.LeftButton, pos=view._tracks[key].center().toPoint())
    QTest.keyClick(view, Qt.Key_Right)
    verify()
view.reset_view()
assert view.camera()["focus"] is None and view._focus is None
view.set_camera(focus=target)
view.clear()
assert view.camera()["focus"] is None
dispose(view)
print("通过 视角目标独立于键盘焦点、模式、透明度与视场角操作，复位和换源清除目标")
