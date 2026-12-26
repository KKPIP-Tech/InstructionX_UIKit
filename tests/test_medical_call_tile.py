# -*- coding: utf-8 -*-
"""验证远呼状态的来源版本和双状态隔离。"""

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
from tempfile import TemporaryDirectory
from InstructionX_UIKit.medical import CallTile, SourceToken, DocumentRef, DisplayEvent, MedicalError
from demo.manual.examples import lessons

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("check", 1), "widget", 203)
values = dict(location="S", category="A", wait="00:02", call=dict(text="BUSY", tone="primary"),
              talk=dict(text="ACTIVE", active=True, tone="success"),
              actions=[dict(key="local", text="L", offline=True), dict(key="end", text="E", variant="danger")])
event = DisplayEvent(ref, values)
w = CallTile()
w.set_texts({"callTitle":"操作测试"})
w.set_document(event)
events, missing = [], []
w.action_requested.connect(events.append)
w.snapshot_requested.connect(missing.append)
expose(w, 424, 228)
assert w.accessibleName() == "操作测试"
assert w.action_button("end").isEnabled()
w.action_button("end").click()
assert events == [dict(key="end", ref=ref, state="valid")]
assert w.displayed_state()["talk"] == "ACTIVE"
assert w.apply_event(DisplayEvent(replace(ref, revision=204), {"talk":dict(text="ENDED")}, full=False))
assert w.displayed_state()["call"] == "BUSY" and w.displayed_state()["talk"] == "ENDED"
press = w.action_button("end")
QTest.mousePress(press, Qt.LeftButton)
assert not w.apply_event(DisplayEvent(replace(ref, revision=206), {"call":dict(text="CLOSED")}, full=False))
assert w.source_status()["awaiting"] == 206 and len(missing) == 1
QTest.mouseRelease(press, Qt.LeftButton)
assert not press.isEnabled() and len(events) == 1
assert w.displayed_state()["call"] == "BUSY" and w.displayed_state()["talk"] == "ENDED"
assert not w.apply_event(replace(event, ref=replace(ref, revision=205)))
assert not w.request("end") and w.request("local")
assert events[-1]["state"] == "gap" and events[-1]["ref"].revision == 204
assert w.apply_event(replace(event, ref=replace(ref, revision=206), expires_ns=monotonic_ns()+50_000_000))
settle(100)
assert w.source_status()["state"] == "expired" and w.displayed_state()["wait"] == "00:02"
assert not w.request("end")
w.set_read_only(True)
assert not w.request("local")
w.set_read_only(False)
w.set_disconnected()
assert w.action_button("local").isEnabled() and not press.isEnabled()
w.set_document(event)
QTest.mousePress(press, Qt.LeftButton)
w.set_document(replace(event, ref=replace(ref, token=SourceToken("other", 2))))
QTest.mouseRelease(press, Qt.LeftButton)
assert len(events) == 2
assert not w.apply_event(replace(event, ref=replace(ref, revision=207)))
rejects(lambda: w.set_document(DisplayEvent(ref, {**values, "talk":{}})), "call.label")
rejects(lambda: w.set_document(DisplayEvent(ref, {**values, "actions":values["actions"]*2})), "call.key")
w.set_document(None)
assert not press.text() and not press.isVisible() and not w.displayed_state()
dispose(w)
namespace = {"__name__":"example"}
exec(lessons()["medical_call_tile"].source(runnable=True), namespace)
with TemporaryDirectory() as root:
    demo = namespace["medical_call_tile"](root=root)
    expose(demo)
    assert not demo.view.units and not demo.view.timer.isActive()
    dispose(demo)
from tests.medical_hospital import hospital

with hospital(namespace, "transfers") as base:
    demo = namespace["medical_call_tile"](root=base)
    expose(demo, 976, 656)
    for _ in range(200):
        if not demo.task:
            break
        settle(15)
    assert len(demo.view.units) == 4, demo.status.text()
    v = demo.view
    v.begin.click()
    settle(1350)
    assert all(t.displayed_state()["wait"] != "00:00" for t in v.tiles)
    v.tiles[1].action_button("answer").click()
    v.tiles[1].action_button("hangup").click()
    assert v.tiles[1].displayed_state()["call"] == "处理中"
    assert v.tiles[1].displayed_state()["talk"] == "已结束"
    v.online.click()
    assert not v.timer.isActive() and not v.tiles[0].request("answer")
    v.online.click()
    demo.hide()
    settle()
    assert not v.timer.isActive()
    dispose(demo)
print("通过 呼叫与通话独立、跳号、断线、权限、过期、切源、演练计时与静默")
