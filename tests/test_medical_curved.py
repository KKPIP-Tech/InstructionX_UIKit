# -*- coding: utf-8 -*-
"""三个视区联动、路径修订和真实窗口。"""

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

from InstructionX_UIKit.medical import ArchPath, CurvedReformatView

p = np.array([[1,12,8], [2,6,8], [4.,3,8], [7.,3,8], [9.,6,8], [10.,12,8]])
path = ArchPath(ref, p, [0,0,1], 0)
w = CurvedReformatView()
args = dict(fractions=(np.arange(14)+.5)/14, visible=5, height=9., span=3.6, window=(0.,520.),
            thickness=1., projection="mean", selected=8, title="CBCT / 试验")
w.set_document(vol, path, **args)
expose(w, 930, 520)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

states, errors, edit, requests = [], [], [], []
w.position_changed.connect(states.append)
w.path_changed.connect(edit.append)
w.location_rejected.connect(errors.append)
w.locate_requested.connect(requests.append)
assert w.position()["section"] == 8
strip, axial, *sections = w._layer().parts
assert [v.name for v in sections] == [6,7,8,9,10]
current = w.position()
world = np.asarray(current["world"])
np.testing.assert_allclose(axial.world(axial.screen(world)), world)
np.testing.assert_allclose(sections[2].world(sections[2].rect.center()), world)
assert np.max(np.abs(geo.to_index(world)-current["voxel"])) <= .5
if native:
    assert w.backend == "rhi" and w.render_info()["uploaded_bytes"] == a.nbytes
QTest.mouseClick(w, Qt.LeftButton, pos=strip.rect.center().toPoint())
assert 6 <= states[-1]["section"] <= 7 and np.allclose(states[-1]["distance"], path.length/2, atol=.05)
QTest.mouseClick(w, Qt.LeftButton, pos=w._layer().parts[-1].rect.center().toPoint())
assert states[-1]["section"] in (8,9)
QTest.keyClick(w,Qt.Key_Right)
assert states[-1]["section"] in (9,10)
QTest.keyClick(w,Qt.Key_Home)
assert states[-1]["section"] == 0
QTest.mouseClick(w,Qt.LeftButton,pos=w._track.topRight().toPoint())
assert states[-1]["section"] == 13
QTest.mouseClick(w,Qt.LeftButton,pos=w._buttons["locate"][0].center().toPoint())
assert requests[-1]["world"] == states[-1]["world"]
assert not w.locate_world(world, ref=ref, revision=2)
assert w.locate_world(world, ref=ref, revision=0) and w.position()["section"] == 8
wrong = DocumentRef(SourceToken("target",2), "grid")
assert not w.locate_world(world, ref=wrong, revision=0)
assert not w.locate_world((0,0,0), ref=ref, revision=0) and not w.request_location()
assert errors and w.position() is None and len(requests) == 1
w.select_section(8)
print("通过 展开、世界坐标、横断面、滑轨、过期和无解保护",w.backend)
w.set_mode("edit")
original = w._layer().parts[1]
pos = original.screen(p[2]).toPoint()
QTest.mousePress(w, Qt.LeftButton, pos=pos)
QTest.mouseMove(w, pos+QPointF(0,-8).toPoint(), delay=5)
QTest.mouseRelease(w,Qt.LeftButton, pos=pos+QPointF(0,-8).toPoint())
assert edit and edit[-1]["revision"] == 1 and edit[-1]["section"] == 8
assert not w.set_path(path) and w.path is edit[-1]["path"]
w.set_read_only(True)
QTest.keyClick(w, Qt.Key_Left,Qt.ControlModifier)
w.reset_view()
assert w.path.revision == 1
w.set_read_only(False)
w.reset_view()
assert w.path.revision == 2 and np.allclose(w.path.points, path.points)
w.set_mode("edit")
QTest.keyClick(w, Qt.Key_Right,Qt.ControlModifier)
assert w.path.revision == 3
w.set_projection("mip", .8)
w.set_window(-10,230,invert=True)
w.resize(390,428)
theme.set_mode("dark")
settle()
assert not w.grab().isNull() and w._layer() and w._number()=="09 / 14"
w.set_texts({"archRoute":"ABC"})
assert w._text("archRoute") == "ABC"
w.set_document(vol,path,**dict(args, visible=16, fractions=np.linspace(.1,.9,32)))
w.resize(1500,720)
settle()
assert len(w._layer().parts) == 18
if native:
    assert w.render_info()["uploaded_bytes"] == a.nbytes
rejects(lambda: w.set_document(vol,ArchPath(wrong,p,[0,0,1],0),**args), "arch.binding")
assert w.volume is None and w.position() is None and w._layer() is None
rejects(lambda: w.set_document(vol,path,**dict(args,fractions=[.7,.3],selected=0)),"arch.sections")
w.clear()
assert not w.path
dispose(w)
print("通过 拖动修订、只读、复位、16 个断面、换源、热切主题与文本")
