# -*- coding: utf-8 -*-
"""身体部位图的视角语义、重叠区和原生操作。"""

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


from InstructionX_UIKit.medical import BodyRegion, BodyMarker, BodySiteMap, DocumentRef, SourceToken, MedicalError
from time import monotonic, sleep
from tempfile import TemporaryDirectory
from demo.manual.examples import lessons


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


ref = DocumentRef(SourceToken("atlas",1),"regions")
other = DocumentRef(SourceToken("atlas",2),"regions")
def square(name,side,x,y,view="front",span=.2):
    return BodyRegion(name,name,view,side,((x,y),(x+span,y),(x+span,y+span),(x,y+span)))

a = square("a","right",.12,.3)
b = square("b","center",.2,.32)
c = square("c","left",.12,.3,"back")
m = BodyMarker("m","a",(.2,.35))
w = BodySiteMap()
events,conflicts,marked = [],[],[]
w.sites_selected.connect(events.append)
w.choices_requested.connect(conflicts.append)
w.marker_activated.connect(marked.append)
w.set_document(ref,[a,b,c],markers=[m],aspect=.5,multiple=True)
expose(w,926,524)
if app.platformName()!="offscreen":
    assert w.backend=="canvas" and not w.render_info()["failure"]
def click(view,p):
    at=w.view_point(view,p)
    QTest.mouseClick(w,Qt.LeftButton,pos=at.toPoint())
    settle(24)

click("front",(.16,.35))
assert events[-1]["keys"]==("a",) and events[-1]["sites"][0]["side"]=="right"
at = w.view_point("front",(.16,.35))
QTest.keyClick(w,Qt.Key_M)
assert w.view_point("front",(.16,.35)).x()>at.x()
assert w.regions_at(w.view_point("front",(.16,.35)))==("a",)
click("back",(.16,.35))
assert [(s["side"],s["view"]) for s in w.selection()]==[("right","front"),("left","back")]
click("front",(.26,.36))
assert w.choices()==("a","b") and conflicts[-1]["keys"]==("a","b")
assert not w.choose("a",ref=other) and len(w.selection())==2
QTest.mouseClick(w,Qt.LeftButton,pos=w._buttons[("pick","b")][0].center().toPoint())
settle()
assert events[-1]["keys"]==("a","c","b") and not w.choices()
QTest.mouseClick(w,Qt.LeftButton,pos=w._buttons[("marker","m")][0].center().toPoint())
assert marked[-1]["marker"]==m
w.set_view("back",zoom=2.,pan=(.1,.08))
assert w.view_point("front",(.2,.2)) is None and w.selection()[0]["side"]=="right"
w.set_multiple(False)
assert events[-1]["keys"]==("b",)
w.set_read_only(True)
QTest.keyClick(w,Qt.Key_Delete)
assert w.selection()[0]["key"]=="b"
w.set_read_only(False)
w.set_view("front",zoom=1,pan=(0,0))
w.resize(356,402)
settle()
click("front",(.26,.36))
assert w.choices() and w._drawer
assert w.choose("a",ref=ref) and not w._drawer
assert w.selection()[0]["side"]=="right"
print("通过 正背面、镜像语义、重叠确认、单选多选、只读、旧代次与窄屏选择")
w.resize(1000,640)
zones = [square(str(i),"unknown",(i%20)*.05,(i//20)*.04,span=.038) for i in range(500)]
marks = [BodyMarker(str(i),str(i%500),((i%20)*.05+.012,((i%500)//20)*.04+.015)) for i in range(1000)]
w.set_document(other,zones,markers=marks,aspect=1.)
assert not w.set_selection(["1"],ref=ref)
for i in range(5):
    w.set_view(mirrored=bool(i%2), zoom=1.+i*.1,pan=(i*.005,0))
    settle(20)
    at = (.51,.49)
    assert w.regions_at(w.view_point("front",at))==("250",)
    click("front",at)
assert w.selection()[0]["key"]=="250"
before=w.view_state()["pan"]
anchor=w.view_point("front",(.53,.51)).toPoint()
QTest.mousePress(w,Qt.LeftButton,pos=anchor)
QTest.mouseMove(w,anchor+QPointF(28,14).toPoint(),delay=5)
QTest.mouseRelease(w,Qt.LeftButton,pos=anchor+QPointF(28,14).toPoint())
assert w.view_state()["pan"]!=before and len(w.selection())==1
theme.set_mode("dark")
settle()
assert not w.grab().isNull()
rejects(lambda:w.set_document(ref,[a,a],aspect=.5),"body.region")
assert not w.selection() and not w.choices() and not w.reference
rejects(lambda:w.set_document(ref,[c],markers=[m],aspect=.5),"body.marker")
rejects(lambda:square("bad","right",.95,.6),"body.point")
dispose(w)
print("通过 500 个区域、1,000 个标记、平移与连续缩放命中和空态")

code=lessons()["medical_body_site"].source(runnable=True)
scope={"__name__":"body_demo"}
exec(compile(code,"body_site","exec"),scope)
with TemporaryDirectory() as root:
    q=scope["medical_body_site"](root=root)
    expose(q)
    assert not q.view.reference and not list(Path(root).iterdir())
    dispose(q)
from tests.medical_hospital import hospital

with hospital(scope, "d_icd_diagnoses") as base:
    q=scope["medical_body_site"](root=base)
    expose(q,900,594)
    end = monotonic()+15.
    while q.task and monotonic()<end:
        sleep(.01)
        settle(12)
    assert [s["side"] for s in q.view.selection()]==["right","left"]
    assert len(q.view._marks)==2
    dispose(q)
    print("通过 术语表、独立运行和本地标记示意")
