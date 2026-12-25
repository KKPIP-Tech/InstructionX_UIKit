# -*- coding: utf-8 -*-
"""显示快照与连续差分的来源检查。"""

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


from time import monotonic_ns
from dataclasses import replace
from PySide6.QtCore import QObject
from InstructionX_UIKit.medical import DisplayEvent, SourceToken, DocumentRef, MedicalError
from InstructionX_UIKit.medical._display_feed import DisplayFeed

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("display", 7), "item", 4)
start = DisplayEvent(ref, {"first":"a", "second":"b"})
requests = []
root = QObject()
feed = DisplayFeed(root, lambda values: None)
feed.snapshot.connect(requests.append)
feed.reset(start)
assert feed.ready() and not feed.apply(start)
assert not feed.apply(replace(start, ref=replace(ref, revision=6), full=False))
assert feed.state == "gap" and feed.awaiting == 6 and len(requests) == 1
assert not feed.apply(replace(start, ref=replace(ref, revision=5)))
assert feed.current is start
assert feed.apply(replace(start, ref=replace(ref, revision=6)))
assert feed.apply(DisplayEvent(replace(ref, revision=7), {"second":"c"}, full=False))
assert feed.current.values == {"first":"a", "second":"c"}
feed.disconnect_source()
assert not feed.ready() and feed.state == "offline"
assert not feed.apply(DisplayEvent(replace(ref, revision=8), {}, full=False))
assert feed.apply(replace(start, ref=replace(ref, revision=9), expires_ns=monotonic_ns()+15_000_000))
settle(80)
assert feed.state == "expired" and requests[-1]["state"] == "expired"
feed.reset(replace(start, ref=replace(ref, token=SourceToken("next", 9))))
assert not feed.apply(replace(start, ref=replace(ref, revision=11)))
rejects(lambda: feed.reset(replace(start, full=False)), "event.snapshot")
feed.reset(None)
assert not feed.ready() and feed.state == "empty"
delete(root)
print("通过 显示快照、受限版本、失联、补快照和静默过期")
