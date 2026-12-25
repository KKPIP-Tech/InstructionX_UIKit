# -*- coding: utf-8 -*-
"""床位标识、版本跳号、失联、键盘与选择状态。"""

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


from time import monotonic_ns
from PySide6.QtWidgets import QWidget, QGridLayout
from InstructionX_UIKit.medical import BedTile, SourceToken, DocumentRef, DisplayEvent, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


t=SourceToken("ward",1)
def event(index, rev=1, *, full=True, **kw):
    values=dict(room="ward",label=str(index),suffix="U",occupancy=dict(text="busy",icon="bed",tone="teal"),
                link=dict(text="paired",icon="link",tone="accent"),device="D")
    return DisplayEvent(DocumentRef(t,str(index),rev),values if full else {"device":"E"},full=full,**kw)


grid=QWidget()
layout=QGridLayout(grid)
cards=[BedTile(grid) for _ in range(128)]
for i,c in enumerate(cards):
    layout.addWidget(c,i//16,i%16)
    c.set_document(event(i))
w=cards[2]
w.set_selected(True)
hits, requests=[],[]
w.activated.connect(hits.append)
w.snapshot_requested.connect(requests.append)
expose(grid,3000,1080)
QTest.keyClick(w,Qt.Key_Space)
assert hits[-1]["key"]=="2" and hits[-1]["selected"]
QTest.mousePress(w,Qt.LeftButton)
assert w.apply_event(event(2,2,full=False))
QTest.mouseRelease(w,Qt.LeftButton)
assert len(hits)==1 and w.displayed_state()["device"]=="E"
assert not w.apply_event(event(2,4,full=False))
assert w.displayed_state()["last_known"] and w.displayed_state()["occupancy"]["text"]=="busy"
assert requests[-1]["awaiting"]==4
w.set_disconnected()
assert w.displayed_state()["state"]=="offline" and not w.apply_event(event(2,3))
assert w.apply_event(event(2,4))
assert not w.displayed_state()["last_known"] and w.selected
assert not w.apply_event(event(0,8))
for i,c in enumerate(cards):
    assert c.apply_event(event(i,5))
    layout.removeWidget(c)
    layout.addWidget(c,7-i//16,15-i%16)
settle()
assert w.selected and layout.itemAtPosition(7,13).widget() is w
assert w.apply_event(event(2,6,expires_ns=monotonic_ns()+50000000))
settle(100)
assert w.displayed_state()["state"]=="expired" and requests[-1]["ref"].revision==6
w.set_read_only(True)
QTest.keyClick(w,Qt.Key_Return)
assert len(hits)==1
old=event(2,99)
t=SourceToken("ward",2)
w.set_document(event(2))
assert not w.selected and not w.apply_event(old)
w.set_document(None)
assert not w.accessibleDescription() and w.displayed_state()["state"]=="empty"
dispose(grid)
print("128 个床位重排、独立占用与关联、选中、过期失联、跳号、按压更新与切源通过")
