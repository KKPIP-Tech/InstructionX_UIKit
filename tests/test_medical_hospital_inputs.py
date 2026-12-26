# -*- coding: utf-8 -*-
"""各页在离线小表和真实输入上复用独立脚本的显示及交互检查。"""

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


from time import monotonic, sleep

from demo.manual.examples import lessons
from tests.medical_hospital import hospital


def loaded(widget):
    deadline = monotonic()+35
    while widget.task and monotonic() < deadline:
        sleep(.01)
        settle(10)
    assert not widget.task and "已校验" in widget.status.text(), widget.status.text()


for name, tables in (("bed", ("transfers",)), ("wst", ("transfers",)),
                     ("clinical_edit", ("labevents",)),
                     *((key, ("labevents", "d_labitems")) for key in
                       ("results", "reference_band", "hl7", "fhir"))):
    key = "medical_"+name
    ns = dict(__name__="standalone")
    exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
    with hospital(ns, *tables) as base:
        widget = ns[key](root=base)
        expose(widget, 966, 632)
        loaded(widget)
        panel = widget.view
        if name == "bed":
            assert len(panel.names) == 3 and len(panel.tiles) == 9 and panel.timer.isActive()
            widget.hide()
            settle()
            assert not panel.timer.isActive()
        elif name == "wst":
            assert panel._doc.template and panel._doc.index.nodes
        elif name == "clinical_edit":
            assert len(panel.edits) == 6 and all(e.isEnabled() for e in panel.edits)
            assert panel.edits[2].value()["raw"] == "0"
            assert panel.edits[4].value()["comparator"] == "<"
        elif name == "results":
            assert panel.model.rowCount() >= 11
            assert panel.model.index_for("0", "value").isValid()
        elif name == "reference_band":
            assert len(panel.rows) == 5 and panel.mode.currentIndex() == 0
            panel.mode.setCurrentIndex(1)
            assert panel.play.isActive()
            widget.hide()
            settle()
            assert not panel.play.isActive()
        elif name == "hl7":
            assert not panel._doc.issue and len(panel._doc.segments) == 7
            assert panel._doc.at((2, 3, 1, 2, 1))
        else:
            for i, fmt in enumerate(("json", "xml")):
                widget.picker.setCurrentIndex(i)
                loaded(widget)
                assert panel._doc.ref.token.source_id == fmt
                resources = [r.resource_type for r in panel._doc.resources.values()]
                assert sorted(resources) == ["Bundle", "DiagnosticReport"]+["Observation"]*4, resources
                assert len(panel._doc.links) == 4 and all(l.state == "local" for l in panel._doc.links.values())
        dispose(widget)
        print("通过 独立手册", name)
