# -*- coding: utf-8 -*-
"""医疗手册切换数据源与预览销毁时的异步回送。"""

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
from PySide6.QtCore import QThread, QThreadPool
from PySide6.QtWidgets import QWidget
from demo.manual.examples.medical import _file_example, _plane_loader
from demo.manual.examples import lessons
from InstructionX_UIKit.medical import MedicalError

pool = QThreadPool.globalInstance()
calls = []


def load(source, token, cancel):
    opened.set()
    assert gate.wait(4)
    return (source, token.epoch)


def apply(widget, data):
    assert QThread.isMainThread()
    if data:
        calls.append(data)


def confirm_cancelled(token):
    try:
        token.check()
    except MedicalError as exc:
        assert exc.code == "cancelled"
    else:
        raise AssertionError("应当撤销任务")


def pump():
    for _ in range(3):
        assert pool.waitForDone(3000)
        settle(10)


for closed in (True, False):
    opened, gate = Event(), Event()
    source = dict(path=Path(__file__), key="local", load=lambda cancel: "old")
    reader = _file_example(None, QWidget, load, apply, sample=source)
    expose(reader)
    assert opened.wait(2)
    token = reader.task
    if closed:
        delete(reader)
    else:
        reader.sample = dict(source, load=lambda cancel: "new")
        reader.example()
    confirm_cancelled(token)
    gate.set()
    pump()
    if closed:
        assert calls == []
    else:
        assert calls == [("new", reader.epoch - 1)] and not reader.task
        dispose(reader)
print("通过 文件任务在销毁时撤销，换源只接受最新版本")

calls.clear()
owner = QWidget()
expose(owner)
loader = _plane_loader(owner, lambda ticket, data: calls.append((ticket, data, QThread.isMainThread())))
gate = Event()
loader.submit(1, lambda cancel: gate.wait(4))
for ticket in range(2, 32):
    loader.submit(ticket, lambda cancel, n=ticket: n)
gate.set()
pump()
assert calls == [(31, 31, True)]
gate.clear()
loader.submit(32, lambda cancel: gate.wait(4))
current = loader.current
delete(owner)
confirm_cancelled(current)
gate.set()
pump()
assert len(calls) == 1
for key, lesson in lessons().items():
    if key.startswith("medical_"):
        source = lesson.source(runnable=True)
        if "_demo_reply(" in source:
            assert source.count("def _demo_reply(") == 1, key
        compile(source, key, "exec")
print("通过 逐层读取合并、退出时取消、可复制示例不依赖 Demo 进程")
