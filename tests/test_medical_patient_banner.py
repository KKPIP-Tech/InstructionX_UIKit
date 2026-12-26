# -*- coding: utf-8 -*-
"""患者摘要的槽位、遮蔽与窄宽自适应。"""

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
from tempfile import TemporaryDirectory
from time import monotonic_ns
from demo.manual.examples import lessons
from InstructionX_UIKit.medical import PatientBanner, DocumentRef, SourceToken, DisplayEvent, MedicalError

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("check", 0), "banner", 5)
slots = [dict(key="first", label="姓名", kind="identity", value="FIELD-PRIVATE-A", masked="MASK-A"),
         dict(key="code", label="编号", value="FIELD-PRIVATE-B"),
         dict(key="flag", kind="flag", value="FIELD-PRIVATE-C", tone="warning")]
event = DisplayEvent(ref, dict(fields=slots))
w = PatientBanner(allow_copy=True)
w.set_texts({"patientTitle":"信息预览", "patientPrivate":"提示不可见"})
w.set_document(event)
actions = []
w.field_activated.connect(actions.append)
expose(w, 864, 140)
assert w.copy_text() == "FIELD-PRIVATE-A"
QTest.keyClick(w, Qt.Key_Right)
QTest.keyClick(w, Qt.Key_Return)
assert actions == [dict(key="code", ref=ref)]
w.setToolTip("FIELD-PRIVATE-TOOLTIP")
w.set_masked(True)
for width in (840, 316, 208, 862):
    w.resize(width, w.heightForWidth(width))
    settle(35)
    assert len(w._hits) == 3 and all(w.rect().contains(r.toRect()) for r in w._hits.values())
    assert "FIELD-PRIVATE" not in str((w.accessibleDescription(), w.displayed_fields(), w.copy_text(),
                                      w.toolTip(), w.statusTip(), w.whatsThis()))
assert "MASK-A" in w.accessibleDescription() and "提示不可见" in w.accessibleDescription()
assert not w.copy_text()
w.set_compact(True)
w.set_masked(False)
w.set_read_only(True)
QTest.keyClick(w, Qt.Key_Return)
assert len(actions) == 1
w.set_read_only(False)
w.set_copy_enabled(False)
assert not w.copy_text()
w.set_document(replace(event, values={"fields":[dict(key="long", value="ABC"*40, kind="identity")]}))
height = w.heightForWidth(206)
assert height > w.heightForWidth(820)
w.resize(206, height)
settle()
assert w._hits["long"].height() > 70
a = w._hits["long"].center().toPoint()
QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, a)
w.set_document(event)
QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, a)
assert len(actions) == 1
assert not w.apply_event(DisplayEvent(replace(ref, revision=7), {}, full=False))
assert not w.displayed_fields() and "FIELD-PRIVATE" not in w.accessibleDescription()
assert w.apply_event(replace(event, ref=replace(ref, revision=7), expires_ns=monotonic_ns()+25_000_000))
settle(85)
assert w.source_status()["state"] == "expired" and not w.displayed_fields()
w.set_document(None)
assert not w.apply_event(event)
rejects(lambda: w.set_document(replace(event, values={"fields":slots+slots})), "patient.field")
dispose(w)
ns = {"__name__":"manual"}
exec(lessons()["medical_patient_banner"].source(runnable=True), ns)
with TemporaryDirectory() as root:
    demo = ns["medical_patient_banner"](root=root)
    expose(demo)
    assert not demo.view.entries
    dispose(demo)
from tests.medical_hospital import hospital

with hospital(ns, "patients", "admissions") as base:
    demo = ns["medical_patient_banner"](root=base)
    expose(demo)
    for _ in range(200):
        if not demo.task:
            break
        settle(15)
    panel = demo.view
    assert len(panel.entries) >= 2, demo.status.text()
    panel.index.setValue(2)
    assert all(b.source_status()["ref"] == panel.entries[1].ref for b in panel.banners)
    panel.mask.click()
    assert panel.mask.isChecked()
    dispose(demo)
print("通过 身份字段遮蔽、无复制与辅助文本残留、长字段换行、切源和事件过期")
