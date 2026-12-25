# -*- coding: utf-8 -*-
"""HL7 结构与原文选区双向定位。"""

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



from PySide6.QtGui import QTextCursor

from InstructionX_UIKit.medical import read_hl7, DocumentRef, MedicalError, SourceSet, SourceToken, Limits

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref=DocumentRef(SourceToken("one", 1), "message")
def message(typ="ORU", version="2.5.1", sep="|^~\\&", charset="UNICODE UTF-8", content="管𝄞", lines=1, codec="utf8"):
    f,c,r,e,s = sep
    msh = f.join(("MSH",sep[1:],"IN","LOCAL","APP","LOCAL","","",typ+c+"R01","X","T",
                  version,"","","","","",charset))
    data = f.join(("OBX","1","ST","123"+c+content+c+"L","","<0.30"+r+"B"+s+"C","U",""))
    note = f.join(("Z99",e+"F"+e+e+"R"+e+e+"S"+e+e+"E"+e+e+"T"+e,
                   e+"Z"+f+"A"+e,e+"X3031"+e))
    return (msh+"\r\n"+(data+"\r")*lines+note+"\r").encode(codec)

def parse(raw, limits=None, **kwargs):
    return read_hl7(SourceSet({"m":raw},limits=limits),ref,**kwargs)


from InstructionX_UIKit.medical import Hl7MessageView
raw = message(lines=10000)
doc = parse(raw)
w = Hl7MessageView()
w.set_document(doc)
expose(w,942,574)
events=[]
w.field_selected.connect(events.append)
for line in (2,10001,45,8765,8768,345,10000,2):
    target = line,3,1,2,1
    assert w.select_field(target,emit=True)
    assert w._raw.textCursor().selectedText()=="管𝄞"
    assert events[-1]["occurrence"]==line-1 and events[-1]["path"]==target
    assert raw[slice(*events[-1]["span"])]=="管𝄞".encode()
    nxt=line,5,2,1,2
    assert w.select_bytes(*doc.at(nxt).span)
    assert w.current_path==nxt
    settle(5)
c=w._raw.textCursor()
c.setPosition(w._raw._unit(doc.at((8,3,1,2,1)).span[0]))
w._raw.setTextCursor(c)
assert w.current_path==(8,3,1,2,1)
w._panes[0][1].setCurrentItem(w._panes[0][1].topLevelItem(4))
assert w.current_path==(8,5) and w._raw.textCursor().selectedText()=="<0.30~B&C"
w.set_read_only(True)
for mode in (2,1,0):
    w.set_mode(mode)
    settle(10)
w.set_document(parse(message(content="x"*5000)))
assert w.select_field((2,5,1,1,1))
assert w._raw.textCursor().selectedText()=="<0.30"
theme.set_mode("dark")
w.resize(366,481)
settle()
w.set_document(parse(message(version="9.0")))
assert not w.current_path and w._issue.isVisible() and w._raw.isVisible()
assert not w.select_field((2,1)) and not w._bottom.isVisible()
w.clear()
assert not w._raw.toPlainText() and not w.current_path
dispose(w)
print("万段消息的双向选择、长行、分量、光标、降级、窄窗、主题和清除通过")
