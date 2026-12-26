# -*- coding: utf-8 -*-
"""双期六点记录、缺测、键鼠和主动确认。"""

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


from InstructionX_UIKit.medical import PeriodontalChart, SourceToken, DocumentRef, MedicalError
from decimal import Decimal
ref = DocumentRef(SourceToken("record",3),"perio")
sites = ("近中颊侧","中央颊侧","远中颊侧","近中舌侧","中央舌侧","远中舌侧")
teeth = [str(q*10+i) for q in (1,2,4,3) for i in (range(8,0,-1) if q in (1,4) else range(1,9))]
periods = ("本次","上次")
values = {k:{c:{s:str(2+(j+13*i+2*h)%4) for i,s in enumerate(sites)}
             for j,c in enumerate(teeth)} for h,k in enumerate(periods)}
values["本次"]["23"][sites[1]] = None
values["本次"]["22"][sites[1]] = "0"
values["上次"]["16"][sites[5]] = None
args = dict(sites=sites,periods=periods,values=values,metric="探诊深度 PD",unit="mm",ticks=range(0,10,2),
            faces=("颊 / 唇侧","腭 / 舌侧"),short_labels={s:s[0] for s in sites},precision=2,
            hint="近、中、远依次表示近中、中央、远中")
w = PeriodontalChart()
w.set_document(ref,teeth,**args)
w.select_site("16",sites[0])
expose(w,961,540)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

assert w.editor.isVisible() and len(w._cells) == 16*(6*3+2)
assert w.selection()["number"] == Decimal(4)
assert w._order("16")[0]==sites[2] and w._order("21")[0]==sites[0]
if app.platformName() != "offscreen":
    assert w.backend == "canvas" and not w.render_info()["failure"]
w.set_period("上次")
assert (w.selection()["tooth"],w.selection()["site"]) == ("16",sites[0])
w.set_period("本次")
edits = []
w.site_edited.connect(edits.append)
for code in teeth:
    for s in sites:
        assert w.select_site(code,s)
        for period in periods:
            assert w.set_period(period)
            raw = values[period][code][s]
            assert w.selection()["raw"] == (raw or "")
            assert w.selection()["number"] == (Decimal(raw) if raw else None)
assert w.select_site("22",sites[1],period="本次")
assert w.selection()["number"] == 0
assert w.select_site("23",sites[1]) and w.selection()["number"] is None
assert w.editor.value()["state"] == "empty"
w.editor.set_value("0.00")
assert w.submit_edit() and edits[-1]["raw"] == "0.00"
assert edits[-1]["state"] == "number" and edits[-1]["number"] == Decimal(0)
assert w.selection()["number"] is None
assert w.set_measurement(ref,"23",sites[1],"本次","0.00")
assert w.selection()["number"] == 0
for raw,state in [("1.223","precision"),("-","incomplete"),("invalid","invalid")]:
    w.editor.set_value(raw)
    assert not w.submit_edit() and edits[-1]["state"]==state and edits[-1]["raw"]==raw
assert w.selection()["number"] == 0 and not w.set_measurement(DocumentRef(ref.token,"stale"),"23",sites[1],"本次","314")
QTest.keyClick(w,Qt.Key_Delete)
assert edits[-1]["state"] == "empty" and edits[-1]["number"] is None
print("通过 32 牙位各六点、双期、零与缺测、编辑原文、精度和宿主确认",w.backend)
w.select_site("16",sites[0])
settle()
cell = w._cells[("17",sites[3],"上次")]
QTest.mouseClick(w, Qt.LeftButton, pos=cell.center().toPoint())
assert w.selection()["site"] == sites[3] and w.selection()["tooth"] == "17"
assert w.selection()["period"] == "上次"
w.set_period("本次")
w.set_plot_editing(.5)
events = len(edits)
settle()
chart = w._plots[0]
p1, p2 = chart.center().toPoint(),(chart.center()+QPointF(40,-8)).toPoint()
QTest.mousePress(w,Qt.LeftButton,pos=p1)
QTest.mouseMove(w,p2,delay=8)
QTest.mouseRelease(w,Qt.LeftButton,pos=p2)
assert len(edits)>=events+2 and edits[-2]["number"]==4
assert not w._stroke and edits[-1]["number"]%Decimal(".5")==0
w.set_plot_editing(None)
w.set_period("上次")
w.select_site("17",sites[3])
w.set_comparison(False)
settle()
assert w._displayed == ("上次",)
w.set_read_only(True)
assert not w.submit_edit() and not w.editor.accept_edit()
QTest.keyClick(w,Qt.Key_Space)
assert w.selection()["period"]=="本次" and w.selection()["site"]==sites[3]
QTest.keyClick(w,Qt.Key_PageDown)
assert w.selection()["jaw"] == "lower"
w.resize(372,392)
theme.set_mode("dark")
settle()
assert not w.grab().isNull() and w.editor.isVisible()
for _ in range(47):
    QTest.keyClick(w,Qt.Key_Right)
assert w.selection()["tooth"] == "38"
w.set_read_only(False)
w.set_document(ref,teeth,**dict(args,locale="de_DE"))
w.editor.set_value("1,5")
assert w.submit_edit() and edits[-1]["number"] == Decimal("1.5")
assert w.set_measurement(ref,"18",sites[2],"本次","1,50")
assert w.selection()["raw"] == "1,50"
rejects(lambda: w.set_document(ref,teeth,**dict(args, ticks=(0,1,0))), "perio.ticks")
assert w.selection() is None and w.editor.isHidden()
w.clear()
dispose(w)
print("通过 患者方向、切换保焦、只读和窄列、不同小数符号、拒绝无效标尺")
