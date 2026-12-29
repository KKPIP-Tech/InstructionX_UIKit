# -*- coding: utf-8 -*-
"""逐键超时和失联状态，最新快照与冻结版本分离。"""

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


from tests._worker import in_worker
from InstructionX_UIKit.medical import DocumentRef, SourceToken, DisplayEvent, MedicalError
from InstructionX_UIKit.medical._readings import Readings


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("test",2)
clock = [1_000_000_000]
keys = tuple(str(i) for i in range(128))


def event(key, revision, *, ttl=500, status="valid", source=token):
    return DisplayEvent(DocumentRef(source, str(key), revision), {"value":revision},
                        clock[0], clock[0]+ttl*10**6, quality=status)


def validate(e):
    if "value" not in e.values:
        raise MedicalError("reading.value")


r=Readings(None,validate,clock=lambda:clock[0],capacity=128)
r.reset(token,keys,[event(i,1,ttl=100+i) for i in range(128)])
r.set_active(True)
assert r.timer.isActive()
r.freeze()
r.disconnect_source("2")
clock[0]+=101_000_000
r.check()
assert r.status("0")["state"]=="valid" and r.status("0")["input"]=="expired"
assert r.status("2")["input"]=="offline" and r.status("3")["input"]=="valid"
assert r.update_events([event(0,1), event(3,2),event(3,5)])==1
assert r.display["3"].ref.revision==1 and r.latest["3"].ref.revision==5
r.follow_latest()
assert r.status("2")["state"]=="offline" and r.display["3"].ref.revision==5
assert not r.update_events([event(2,1)])
assert r.update_events([event(2,2)]) and r.status("2")["input"]=="valid"
assert not r.update_events([event(1,8,source=SourceToken("test",1)), event("missing",1)])
before = r.serial
rejects(lambda:r.update_events([event(1,9),DisplayEvent(DocumentRef(token,"3",12),{})]),"reading.value")
assert r.serial==before and r.latest["1"].ref.revision==1
rejects(lambda:r.reset(token,keys+("more",)), "reading.keys")
rejects(lambda:r.reset(token,keys,[event(0,1),event(0,2)]), "reading.source")
rejects(lambda:r.update_events([DisplayEvent(DocumentRef(token,"0",9),{"value":0},full=False)]),"reading.snapshot")
r.set_active(False)
assert not r.timer.isActive()
old=r.receive


def deliver():
    for key in keys:
        for revision in range(10, 40):
            accepted = old(event(key, revision))
            assert accepted, (key, revision)


in_worker(deliver, timeout=3)
assert len(r._box.pending)==128
assert r.status("1")["skipped"]==128*29
settle()
assert not r._box.pending and all(r.latest[k].ref.revision==39 for k in keys)
clock[0]+=1_000_000_000
r.set_active(True)
assert all(r.status(k)["state"]=="expired" for k in keys)
assert old(event(0,45))
r.disconnect_source("0")
settle()
assert r.status("0")["state"]=="offline"
r.reset(SourceToken("test",3),keys)
assert not old(event(0,200)) and r.status("0")["state"]=="waiting"
late=r.receive
delete(r)
assert not late(event(1,2,source=SourceToken("test",3)))
from time import monotonic_ns
p=Readings(None,validate)
p.set_active(True)
p.reset(token,("0",),[DisplayEvent(DocumentRef(token,"0",1),{"value":0},expires_ns=monotonic_ns()+25_000_000)])
settle(90)
assert p.states["0"]=="expired" and not p.timer.isActive()
delete(p)
print("通过 128 路独立过期、无回调到期、失联、冻结、追帧、有界交付、销毁和旧源隔离")
