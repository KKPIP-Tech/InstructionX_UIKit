# -*- coding: utf-8 -*-
"""传递函数连续拖动、边界、撤销、只读、密集节点与体纹理复用。"""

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
from InstructionX_UIKit.medical import TransferFunctionEditor, TransferCurve
from PySide6.QtGui import QColor

hist = np.arange(4096)+1
w = TransferFunctionEditor()
events, choices = [], []
w.curve_changed.connect(events.append)
w.selection_changed.connect(choices.append)
w.set_histogram(hist, (-1., 254.), volume=vol, selected=2)
plot = w._plot
if native:
    expose(w, 944, 520)
    assert plot.backend == "canvas" and w.preview().backend == "rhi", (plot.render_info(), w.preview().render_info())
else:
    w.resize(944, 520)
start = w.curve()
assert not w.add_node(.34)
assert w.add_node(.52) and w.selected_node() == 3 and choices == [3]
assert w.remove_node() and w.curve().points == start.points
w.select_node(2)
w._alpha.setValue(66.)
w._color.set_color(QColor(16, 80, 144))
w._input.setValue(101.)
assert w.curve().points[2] == (.4, QColor(16, 80, 144).name(), .66)
w._styles.setCurrentIndex(2)
assert w.curve().interpolation == "smooth"
before = w.curve()
point = plot.position(2).toPoint()
QTest.mousePress(plot, Qt.LeftButton, pos=point)
for j in range(1, 7):
    QTest.mouseMove(plot, point+QPointF(4*j, j*3).toPoint())
QTest.mouseRelease(plot, Qt.LeftButton, pos=QPointF(plot.width()+10, -160).toPoint())
assert w.curve().points[2][2] == 1. and w.curve().points[2][0] < w.curve().points[3][0]
assert w.undo() and w.curve().points == before.points
assert w.redo() and w.curve().points[2][2] == 1.
assert w.reset() and w.curve().points == start.points
assert all(a.revision < b.revision for a, b in zip(events, events[1:]))
w.set_read_only(True)
assert not w.add_node(.43) and not w.remove_node() and not w.undo()
QTest.keyClick(plot, Qt.Key_PageUp)
assert w.selected_node() == 1 and w.curve().points == start.points
w.set_read_only(False)
w.select_node(0)
assert not w.remove_node()
points = tuple((i/63, QColor(i*4, 255-i*4, i*2), i/63) for i in range(64))
w.set_curve(TransferCurve(points))
assert not w.add_node(.37)
if native:
    settle()
    assert plot.backend == "canvas" and not plot.grab().isNull()
    assert w.preview().volume is vol and w.preview()._surface.state.upload_count == 1
    theme.set_mode("dark")
    w.resize(422, 766)
    settle()
    assert plot.backend == "canvas" and plot.width() <= w.width()
    theme.set_mode("light")
w.set_texts({"tfTitle": "Mapped"})
assert w._title.text() == "Mapped"
assert np.array_equal(vol.voxels, a)
w.set_histogram(hist, (0., 1.))
assert not w.undo() and w.preview().volume is None
w.clear()
assert not w.curve() and not w._input.isEnabled() and not w._past and not w._future
dispose(w)
print("通过：传递函数编辑器、交互、设备复用、重置和切源", app.platformName())
