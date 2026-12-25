# -*- coding: utf-8 -*-
"""标签路径、搜索切源、私有字段权限与十万节点按需展开。"""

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

from InstructionX_UIKit.medical import DicomElementView, FieldTree
from InstructionX_UIKit.i18n import set_language

w = DicomElementView()
expose(w, 930, 540)
events = []
w.element_selected.connect(events.append)
position = FieldTree("(0020,0032)", "10\\20\\30", span=(100,108),
                     metadata={"vr":"DS", "tag":0x00200032, "allowed":True})
private = FieldTree("(0019,1001)", "hidden", metadata={"tag":0x00191001, "private":True,"allowed":False})
group = FieldTree("(5200,9230)", children=(FieldTree("DICOM", children=(position,)),)*2,
                  metadata={"tag":0x52009230, "vr":"SQ"})
tree = FieldTree("DICOM", children=(group, private))
w.set_document(tree)
w.find("0020,0032")
settle(100)
assert len(w._results) == 2 and events[-1]["frame"] == 1
w.next_match()
assert events[-1]["frame"] == 2 and events[-1]["path"] == ("(5200,9230)", 2, "(0020,0032)")
assert events[-1]["span"] == (100,108)
assert [s.text() for _,s in w._numbers] == ["10","20","30"]
w.previous_match()
assert events[-1]["frame"] == 1
w.set_private_visible(True)
w.find("hidden")
settle()
assert not w._results
w.find("0019,1001")
settle()
assert len(w._results) == 1 and not events[-1]["allowed"]
set_language("en", root=w)
assert w._private.text() == "Private elements"
w.set_document(FieldTree("DICOM", children=(position,)*100000))
w.find("unknown-needle")
settle(5)
assert len(w._model.root.nodes) < 500
w.hide()
assert not w._search.isActive()
w.set_document(tree)
w.show()
w.find("0020,0032")
settle()
assert len(w._results) == 2
w.set_document(None)
assert not w._results and w._model.rowCount() == 0
dispose(w)
print("标签、帧、授权及大树切换通过")
