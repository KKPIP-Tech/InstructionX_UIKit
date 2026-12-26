# -*- coding: utf-8 -*-
"""检验委托按稳定键重排及隔离过期状态。"""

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
from time import monotonic_ns
from PySide6.QtCore import QPersistentModelIndex
from InstructionX_UIKit.components import DataGrid
from InstructionX_UIKit.medical import (ResultTableModel, ResultCellDelegate, DisplayEvent,
                                      DocumentRef, SourceToken, MedicalError)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


token = SourceToken("lab",1)
cols = [(key,key) for key in ("name","value","unit","flag","source","stamp","status")]
w = DataGrid()
m = ResultTableModel(w)
m.set_columns(cols)
w.set_model(m)
unit = ResultCellDelegate(w)
def event(i, rev=0, **kw):
    return DisplayEvent(DocumentRef(token,str(i),rev),dict(name=f"N{i:06d}",value=str(i),
                        flag="A",tone="accent",unit="u",source="S",stamp="t"), **kw)


m.set_document(token, (event(i) for i in range(100000)))
expose(w,890,438)
assert m.rowCount()==100000
hits=[]
unit.cell_activated.connect(hits.append)
requested=[]
m.snapshot_requested.connect(requested.append)
def index(k, col="value"):
    return m.index_for(str(k), col)
w.setCurrentIndex(index(0))
idx=QPersistentModelIndex(index(0))
assert m.data(idx)=="0"
QTest.mouseClick(w.viewport(), Qt.LeftButton,Qt.NoModifier,w.visualRect(index(0)).center())
assert hits[-1]["row_key"]=="0" and hits[-1]["column_key"]=="value"
n_hits=len(hits)
QTest.keyClick(w,Qt.Key_Return)
assert len(hits)==n_hits+1 and hits[-1]["row_key"]=="0"
for i in range(0,100000,9217):
    w.scrollTo(index(i))
    settle(16)
m.sort(0,Qt.DescendingOrder)
assert idx.row()==99999 and w.currentIndex()==index(0)
w.horizontalHeader().moveSection(1,5)
assert m.apply_event(DisplayEvent(DocumentRef(token,"0",1),dict(value="< 0.050",flag="B"),full=False))
assert m.data(idx)=="< 0.050" and m.data(index(0,"flag"))=="B"
assert m.data(index(99999))=="99999"
w.scrollTo(index(0))
settle(80)
unit.activate(index(0))
assert hits[-1]["ref"].revision==1 and hits[-1]["column_key"]=="value"
assert not m.apply_event(event(0,3,full=False))
assert requested[-1]["awaiting"]==3 and m.status("0")["state"]=="gap"
assert m.data(index(0,"flag"))=="" and m.data(index(0,"unit"))==""
assert not m.apply_event(event(0,2))
assert m.apply_event(event(0,3)) and m.status("0")["state"]=="valid"
m.set_disconnected("0")
assert m.status("0")["state"]=="offline" and not m.apply_event(event(0,4,full=False))
assert m.apply_event(event(0,4)) and m.status("0")["state"]=="valid"
assert m.apply_event(event(0,5,expires_ns=monotonic_ns()+55000000))
settle(95)
assert m.status("0")["state"]=="expired" and m.data(index(0,"flag"))==""
rejects(lambda:m.set_document(token,[event(0),event(0)]),"result.key")
assert m.rowCount()==100000
for i in range(128):
    assert m.apply_event(event(i,6))
    assert m.status(str(i))["ref"].revision==6
old = event(0,7)
token = SourceToken("lab",2)
m.set_document(token,[replace(event(0),values=dict(value="0.00"))])
assert not idx.isValid() and not m.apply_event(old)
assert m.data(index(0))=="0.00" and m.data(index(0,"flag"))=="—"
m.set_texts({"rdNoValue":"n/a"})
assert m.data(index(0,"flag"))=="n/a" and m.data(index(0))=="0.00"
m.clear()
assert not w.currentIndex().isValid()
dispose(w)
print("检验表 10 万行滚动、持久索引、换列、同源更新、128 单元、等待快照与换源通过")
