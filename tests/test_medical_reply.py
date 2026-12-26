# -*- coding: utf-8 -*-
"""验证读图和测量结果只回送给仍存活的界面接收者。"""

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


from threading import Event
from weakref import ref
from PySide6.QtCore import QObject, QRunnable, QThread, QThreadPool
from InstructionX_UIKit.medical import AnnotationLayer, SeriesStrip
from InstructionX_UIKit.medical._reply import ui_reply
from InstructionX_UIKit.medical._surface_tasks import SurfaceTasks
from shiboken6 import isValid

pool = QThreadPool.globalInstance()
received = []


class Owner(QObject):
    def receive(self, key):
        received.append((key, QThread.isMainThread()))


class Publish(QRunnable):
    def __init__(self, reply, key, held=None):
        super().__init__()
        self.reply, self.key, self.held = reply, key, held

    def run(self):
        if self.held is not None:
            self.held.wait(3)
        self.reply(self.key)


alive = Owner()
reply = ui_reply(alive.receive)
for index in range(32):
    pool.start(Publish(reply, index))
assert pool.waitForDone(3000)
assert not received
settle()
assert sorted(received) == [(i, True) for i in range(32)]
retired = Owner()
old = ui_reply(retired.receive)
pool.start(Publish(old, 32))
assert pool.waitForDone(3000)
delete(retired)
settle()
assert len(received) == 32
hold = Event()
holder = Owner()
weak = ref(holder)
pool.start(Publish(ui_reply(holder.receive), 33, hold))
del holder
assert weak() is None
hold.set()
assert pool.waitForDone(3000)
settle()
assert len(received) == 32
print("通过 界面线程交付、投递后销毁、任务中释放最后一个强引用")

host = QObject()
for w, attribute in ((SeriesStrip(), "_queue"), (AnnotationLayer(), "_results"),
                     (SurfaceTasks(host, 1 << 20), "_channel")):
    mailbox = getattr(w, attribute)
    assert mailbox.parent() is w
    gate = Event()
    pool.start(Publish(mailbox.reply, None, gate))
    delete(w)
    assert not isValid(mailbox)
    gate.set()
    assert pool.waitForDone(3000)
    settle()
print("通过 序列、图像统计与曲面测量工作单随宿主退出")
