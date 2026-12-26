# -*- coding: utf-8 -*-
"""本地 DICOMweb 响应面板与身份定位。"""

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
from InstructionX_UIKit.medical import DicomPart, DicomWebPartsView, SourceToken, DocumentRef, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

t = SourceToken("session",2)
rows = [DicomPart(DocumentRef(t, str(i)), "QIDO-RS", "query", "1."+str(i)) for i in range(50000)]
result = DicomPart(DocumentRef(t,"failed"), "STOW-RS", "receipt", "1.49999", status="failed",
                   http=202, reason=0xC122, sequence="00081198", ordinal=1, preview="preview")
parts = [result,*rows,DicomPart(DocumentRef(t,"f"),"WADO-RS","frame","1.49999",frame=2)]
w = DicomWebPartsView()
w.set_texts({"webTitle":"Resources","webPrivate":"x"})
assert w._title.text()=="Resources"
w.set_document(parts)
expose(w,920,532)
hits=[]
w.part_activated.connect(hits.append)
assert "0xC122" in w._detail.toPlainText()
w.set_mode(2)
assert w._detail.toPlainText()=="preview"
assert len(w.related_parts("1.49999"))==3
for n in (49999,0,23000,24500,40000,50,2000,300,19999,37849):
    assert w.select_part(str(n)) and w.current_part==rows[n]
    settle(12)
    assert w._view.visualRect(w._view.currentIndex()).intersects(w._view.viewport().rect())
    assert w._detail.toPlainText()=="x"
w.set_mode(0)
w.set_read_only(True)
assert w.select_part("f",emit=True)
assert hits[-1]["frame"].key=="1.49999" and hits[-1]["frame"].fields==(2,)
node = w._nodes[("STOW-RS","receipt")]
w._tree.setCurrentItem(node)
assert w.current_part==result
w._tree.setCurrentItem(w._nodes[("QIDO-RS","query")])
assert w.current_part==rows[0]
w.set_mode(1)
theme.set_mode("dark")
w.resize(388,460)
settle()
assert w._split.orientation()==Qt.Vertical
rejects(lambda:w.set_document([result,result]),"web.collection")
rejects(lambda:w.set_document([result,replace(rows[0],ref=DocumentRef(SourceToken("old",1),"a"))]),"web.collection")
w.clear()
assert not w._detail.toPlainText() and w.current_part is None and not w.select_part("f")
assert not w.related_parts("1.49999") and not w._nodes
dispose(w)
print("五万项虚拟滚动、跨组身份与回执、原文授权、双主题和清理通过")
