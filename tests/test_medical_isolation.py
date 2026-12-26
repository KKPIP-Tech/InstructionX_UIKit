# -*- coding: utf-8 -*-
"""隔离会话的子进程生命周期、输入上限与迟到结果。"""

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


from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from time import monotonic
from threading import Event
from subprocess import Popen, PIPE, DEVNULL
import subprocess
from PySide6.QtCore import QTimer
from InstructionX_UIKit.medical import (
    SourceSet, SourceToken, DocumentRef, DisplayEvent, MetricTile, Manifest, IsolatedReader, Registry,
    MedicalError, Probe, Limits,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


program = """
import os, struct, sys, time
reader, writer = sys.stdin.buffer, sys.stdout.buffer
size, = struct.unpack("<Q", reader.read(8))
data = reader.read(size)
if data == b"stopped":
    os._exit(7)
if data == b"late":
    time.sleep(1)
if data == b"slow":
    time.sleep(10)
if data == b"excess":
    writer.write(struct.pack("<Q", 1 << 30))
elif data == b"extra":
    writer.write(struct.pack("<Q", 1)+b"ab")
elif data == b"short":
    writer.write(struct.pack("<Q", 2)+b"a")
else:
    writer.write(struct.pack("<Q", 1)+bytes([len(data)]))
"""
pool = ThreadPoolExecutor(2)
children = []
began = Event()
def launch():
    child = Popen([sys.executable, "-I", "-S", "-c", program], stdin=PIPE, stdout=PIPE, stderr=DEVNULL,
                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    children.append(child)
    began.set()
    return child


def result(data, key, cap):
    assert cap == 64 and len(data)==1
    return DisplayEvent(DocumentRef(SourceToken(key,1),"k",1),dict(value=data[0]))


def factory(m):
    return IsolatedReader(m, launch=launch,
                          pack_request=lambda src,sel,c:src.read(cancel=c), unpack_result=result, timeout_ms=5000)


def probe(*args):
    return Probe(100,"1")


def open_(raw, timeout=5000):
    return registry.open(SourceSet({"x":raw},limits=Limits(timeout_ms=timeout)))


registry = Registry()
m = Manifest("unit","1","syntax",("1",),"event",("read",),isolated=True,proof="test",
             license_ref="test",max_input=64,max_decoded=64)
rejects(lambda:registry.install(m,probe,None,isolation=factory),"restricted")
registry.install(m,probe,None,approved=True,isolation=factory)
w = MetricTile()
expose(w,300,200)
a = SourceToken("A",1)
b = SourceToken("B",1)
w.set_source(a,"k")
receive = w.bind_source()
s = open_(b"late")
rejects(lambda:s.read("A"),"worker_required")
assert not children
ticks=[]
timer=QTimer(w)
timer.setInterval(15)
timer.timeout.connect(lambda:ticks.append(monotonic()))
timer.start()


def complete(work):
    deadline=monotonic()+6
    while not work.done() and monotonic()<deadline:
        app.processEvents()
        Event().wait(.01)
    return work.result(timeout=1)


try:
    work=s.read_async(pool,"A")
    assert began.wait(3)
    rejects(lambda:s.read("A"),"busy")
    w.set_source(b,"k")
    assert not receive(complete(work))
    assert len(ticks)>2 and w.status()["state"]=="waiting"
    s.close()
    for data, reason in ((b"slow","timeout"), (b"stopped","isolation.exit"),
                         (b"excess","limit"), (b"extra","isolation.trailing"),
                         (b"short","isolation.short")):
        with open_(data,120 if data==b"slow" else 5000) as session:
            pending=session.read_async(pool,"B")
            rejects(lambda:complete(pending),reason)
    began.clear()
    session=open_(b"slow")
    work=session.read_async(pool,"B")
    assert began.wait(3)
    registry.disable("unit")
    session.close()
    rejects(lambda:complete(work),"revoked")
    registry.install(m,probe,None,approved=True,isolation=factory)
    with open_(b"next") as new:
        assert w.apply_event(complete(new.read_async(pool,"B")))
        assert w.status()["value"]==4
    registry.disable("unit")
    w.clear()
    assert w.status() is None and not receive(DisplayEvent(DocumentRef(a,"k"),dict(value=0)))
    assert all(p.poll() is not None for p in children)
    assert all(p.stdin.closed and p.stdout.closed for p in children)
finally:
    timer.stop()
    registry.disable("unit")
    pool.shutdown()
    dispose(w)
print("进程替身通过，缺授权、跨源、超时、异常退出、受限交接、撤销、重装与界面心跳",len(ticks))
