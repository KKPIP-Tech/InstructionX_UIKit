# -*- coding: utf-8 -*-
"""数值原文和精度、定性与输入法编辑回退。"""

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


from decimal import Decimal

from PySide6.QtCore import QLocale
from PySide6.QtGui import QInputMethodEvent
from InstructionX_UIKit.medical import ClinicalValueEdit, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


w=ClinicalValueEdit()
w.configure(units=("u","v"),comparators=("","<","<=",">","≤"),locale=QLocale("de_DE"),precision=3)
expose(w,530,120)
assert w.value()["state"]=="empty" and w.value()["unit"]==""
edited,submitted,cancelled=[],[],[]
w.value_edited.connect(edited.append)
w.value_submitted.connect(submitted.append)
w.edit_cancelled.connect(cancelled.append)
w.set_value("0,000",comparator="<",unit="v")
assert not edited and w.value()["precision"]==3 and w.value()["number"]==Decimal(0)
w._unit.setCurrentIndex(0)
assert w.value()["unit"]=="u" and w.value()["raw"]=="0,000"
QTest.keyClick(w._line,Qt.Key_Escape)
assert cancelled[-1]["unit"]=="v"
w.set_value("")
QTest.keyClicks(w._line,"<=0,050")
assert edited[-1]["comparator"]=="<=" and w.value()["number"]==Decimal("0.05")
assert w.value()["raw"]=="<=0,050" and w.value()["precision"]==3
QTest.keyClick(w._line, Qt.Key_Return)
assert submitted[-1]["number"]==Decimal(".05")
QTest.keyClicks(w._line,"1")
assert w.value()["state"]=="precision" and not w.accept_edit()
w.cancel_edit()
assert w.value()["raw"]=="<=0,050"
for val,state in (("0.00","invalid"), ("-", "incomplete"),("1,","incomplete"),("2,3,0","invalid"),
                  ("<","incomplete"),("０,１","number"),("0","number"),("","empty")):
    w.set_value(val)
    assert w.value()["state"]==state, (val,w.value())
w.set_value("> 2",comparator="<")
assert w.value()["state"]=="invalid"
w.configure(mode="text",terms=["A","B"])
assert w.value()["state"]=="empty"
field=w._options.lineEdit()
app.sendEvent(field,QInputMethodEvent("pin",[]))
assert w.value()["state"]=="composing" and not w.accept_edit()
w.cancel_edit()
assert w.value()["state"]=="empty"
input_event=QInputMethodEvent()
input_event.setCommitString("未填写")
app.sendEvent(field,input_event)
assert w.value()["text"]=="未填写" and w.value()["number"] is None
w.accept_edit()
w.set_read_only(True)
QTest.keyClicks(field,"abc")
assert w.value()["text"]=="未填写"
w.set_read_only(False)
w.set_value("0")
assert w.value()["state"]=="text" and w.value()["number"] is None
rejects(lambda:w.set_value("12",unit="x"), "value.input")
rejects(lambda:w.configure(precision=-1), "value.options")
dispose(w)
print("数值原文、比较符、精度、逗号、零、空、定性、输入法、只读和取消通过")
from PySide6.QtWidgets import QWidget, QScrollArea, QVBoxLayout
scroll=QScrollArea()
body=QWidget(scroll)
layout=QVBoxLayout(body)
widgets=[]
for i in range(128):
    edit=ClinicalValueEdit(body,compact=True)
    edit.configure(units=("x",), locale=QLocale.c())
    edit.set_value(str(i)+".00",unit="x")
    layout.addWidget(edit)
    widgets.append(edit)
scroll.setWidget(body)
scroll.setWidgetResizable(True)
expose(scroll,600,350)
for i in range(0,128,7):
    edit=widgets[i]
    scroll.ensureWidgetVisible(edit)
    settle(10)
    edit._line.selectAll()
    QTest.keyClicks(edit._line,"0.001")
    assert edit.value()["number"]==Decimal(".001")
    edit.cancel_edit()
assert all(edit.value()["raw"]==str(i)+".00" for i,edit in enumerate(widgets))
dispose(scroll)
print("128 项滚动中编辑与原文恢复通过")
