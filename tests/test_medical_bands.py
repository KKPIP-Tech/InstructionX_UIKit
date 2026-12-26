# -*- coding: utf-8 -*-
"""多段标尺几何关系、缺测、单位冲突与定位。"""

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


from dataclasses import replace
from InstructionX_UIKit.medical import (ReferenceInterval as Interval, ReferenceBand, BandRow,
                                       SourceToken, DocumentRef, MedicalError)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


t = SourceToken("r",1)
i = Interval("i","0.10","0.30","unit",True,False)
j = Interval("j","0.50",None,"unit",True)
k = Interval("k",None,"0.00","unit",None,False)
unknown=Interval("q","1.0","2.0","unit")
assert not i.includes("0.300") and i.includes(".10") and not j.includes("0.31")
assert not k.includes("0") and k.includes("-0.1")
assert unknown.includes("1") is None and unknown.includes("1.5")
rejects(lambda:Interval("k","2","1","kg"),"band.interval")
rejects(lambda:Interval("k","NaN","1","kg"),"band.number")
rejects(lambda:Interval("k",None,None,"unit"),"band.interval")
w=ReferenceBand()
rows = [BandRow(DocumentRef(t,str(n)),"A","0.30","unit",(i,j,k),"0.30") for n in range(200)]
rows[1]=replace(rows[1],marker=None,raw="text")
rows[2]=replace(rows[2],unit="other")
rows[3]=replace(rows[3],intervals=())
rows[4]=replace(rows[4],intervals=(unknown,),marker="1")
w.set_document(rows)
assert w.location("0")["matches"]==()
assert w.location("1")["state"]=="no_marker"
assert w.location("2")["state"]=="unit_conflict"
assert w.location("3")["state"]=="no_intervals"
assert w.location("4")["endpoints_unknown"]==("q",)
hits=[]
w.marker_activated.connect(hits.append)
expose(w,922,552)
assert 5<=len(w._hits)<10 and not w.render_info()["failure"]
QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,w._hits["0"].center().toPoint())
assert hits[-1]["key"]=="0"
QTest.keyClick(w,Qt.Key_End)
settle()
assert hits[-1]["key"]=="199" and "199" in w._hits
for rev in range(1,8):
    for row in rows:
        assert w.apply_row(replace(row,ref=replace(row.ref,revision=rev),marker=str(rev/10),raw=str(rev/10)))
    settle(16)
assert w.location("199")["matches"]==("j",)
assert not w.apply_row(rows[0])
rejects(lambda:w.set_document([rows[0],rows[0]]),"band.rows")
w.set_document(replace(rows[0],domain=(.1,.15)))
settle()
assert w.location("0")["raw"]=="0.30"
w.set_document(replace(rows[0],marker="0",raw="0",intervals=(k,)))
settle()
assert not w.render_info()["failure"] and "0" in w._hits
w.clear()
assert not w.apply_row(rows[0]) and w.location("0") is None
print(w.render_info())
dispose(w)
print("200 行参考区间开闭端点、间隙、未声明边界、单位冲突、换代和标记更新通过")
