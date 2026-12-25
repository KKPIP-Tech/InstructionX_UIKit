# -*- coding: utf-8 -*-
"""字段对照授权边界、清理与定位。"""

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
from InstructionX_UIKit.medical import (
    DocumentRef, SourceToken, VendorDictionary, VendorRule, VendorIdentity, vendor_fields, private_fields,
    MedicalError, SourceSet, FieldTree,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ident = VendorIdentity("urn:site","abc","4.1","2022")
ref = DocumentRef(SourceToken("sample",3),"obj",mapping="v1")
rule = VendorRule("sample","value","a","b",zero="10",scale="0.02")
dictionary = VendorDictionary(ident,"site.1",(rule,VendorRule("q","quality",codes={"1":"yes"})))

from InstructionX_UIKit.medical import VendorField, VendorDocument, VendorFieldView
doc = VendorDocument(ref,ident,"v1",tuple(
    VendorField(str(i),"seq"+str(i),(i*5,i*5+4),"secret"+str(i),"unit",
                "samples" if i%2 else "",str(i) if i%2 else "","", "identity" if i%2 else "unknown",
                revealed=True) for i in range(50000)))
w=VendorFieldView()
expose(w,1000,545)
events=[]
w.mapping_selected.connect(events.append)
assert not w.set_document(doc,generation=0)
g=w.authorize(ref.token,"v1")
assert not w.set_document(replace(doc,revision="x"),generation=g)
assert w.set_document(doc,generation=g)
assert not w.copy_text(generation=g)
for n in (0,5,10000,45900,49999,21):
    assert w.select_key(str(n),emit=True)
    assert events[-1]["key"]==str(n) and "secret" not in repr(events[-1])
    settle(15)
    assert all(t.currentIndex().row()==n for t in w._views)
a,b=w._views
b.setCurrentIndex(b.model().index(1453,2))
assert w.current_field.key=="1453" and a.currentIndex().row()==1453
a.verticalScrollBar().setValue(5143)
assert b.verticalScrollBar().value()==5143
w.set_mode(2)
assert len(w._shown)==25000 and not w.select_key("15")
w.set_filter("secret12344")
assert len(w._shown)==1 and w.current_field.key=="12344"
theme.set_mode("dark")
w.resize(388,540)
settle()
w._query.setText("secret109")
w.revoke()
settle(150)
assert not w._doc and not w._index and not w._shown and not w._query.text() and not w._timer.isActive()
assert not w._query.isUndoAvailable() and not w.current_field and not w.copy_text(generation=g)
assert all(t.model().rowCount()==0 for t in w._views)
assert not w.set_document(doc,generation=g) and "secret" not in w._info.text()
g2=w.authorize(ref.token,"v1",allow_copy=True)
assert not w.set_document(doc,generation=g)
assert w.set_document(doc,generation=g2,selected="8") and "secret8" in w.copy_text(generation=g2)
w.set_read_only(True)
assert not w.copy_text(generation=g2)
w.clear()
dispose(w)
print("厂商字段五万行双向定位、筛选、禁复制、授权代次和清除通过")
