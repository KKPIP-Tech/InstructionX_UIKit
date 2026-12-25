# -*- coding: utf-8 -*-
"""序列虚拟滚动、多选和过期缩略图隔离。"""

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
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QImage
import numpy as np
from InstructionX_UIKit.medical import (
    SeriesEntry, SeriesStrip, SourceToken, DocumentRef, FrameRef, frame_image,
)


def case_virtual():
    rows = [SeriesEntry(str(i), str(i), i, str(i % 2)) for i in range(2000)]
    requests, errors, changes = [], [], []
    blocked, started = Event(), Event()

    def provider(entry, size, cancel):
        requests.append((entry.key, size.width(), cancel))
        if entry.key == "0":
            started.set()
            blocked.wait(2)
        if entry.key == "3":
            raise ValueError()
        return QImage(10, 12, QImage.Format_Grayscale8)

    w = SeriesStrip(cache_size=10, concurrency=2)
    w.thumbnail_failed.connect(errors.append)
    w.selection_changed.connect(changes.append)
    w.set_entries(rows, provider=provider)
    assert not requests
    expose(w)
    assert started.wait(1)
    for _ in range(35):
        __import__("time").sleep(.01)
        settle(12)
        if errors:
            break
    assert errors == ["3"] and len(requests) < 24
    w.select("1")
    w.select("3", extend=True)
    w.select("2", toggle=True)
    assert w.selection()["keys"] == ("1", "3")
    QTest.keyClick(w, Qt.Key_End)
    settle()
    assert changes[-1]["current"] == "1999"
    assert min(w._range()) > 1980
    assert 1 <= len(w._queue.jobs) <= 2
    w.set_group("1")
    assert len(w._rows) == 1000 and not w.selection()["keys"]
    w.set_entries([SeriesEntry("0", "0", 1, revision=2)], provider=lambda *args: QImage(
        40, 9, QImage.Format_Grayscale8))
    blocked.set()
    for _ in range(50):
        __import__("time").sleep(.01)
        settle(12)
        if not w._queue.jobs:
            break
    assert not w._queue.jobs and not w._spin.isActive()
    assert len(w._cache) == 1
    assert next(iter(w._cache))[2] == 2 and next(iter(w._cache.values())).width() > 60
    w.set_texts({"series": "local"})
    assert w._title.text() == "local"
    theme.set_mode("dark")
    assert not w.grab().isNull()
    blocked.clear()
    started.clear()
    w.set_entries(rows, provider=provider)
    assert started.wait(1)
    dispose(w)
    blocked.set()
    assert QThreadPool.globalInstance().waitForDone(3000)
    settle()
    print("通过 2 千摘要、多选、按屏加载、局部失败、换源和关闭")


def case_pixels():
    ref = DocumentRef(SourceToken("geometry", 1), "0")
    a = np.arange(-2, 2, dtype=np.int16).reshape(2, 2)
    f = FrameRef(ref, a, slope=2, intercept=1, window=(0, 1), photometric="MONOCHROME1",
                 valid=np.array([[True, True], [True, False]]))
    im = frame_image(f)
    assert im.pixelColor(0, 0).red() == 255 and im.pixelColor(0, 1).red() == 0
    assert im.pixelColor(1, 1).alpha() == 0
    assert (f.pixels == a).all()
    assert frame_image(f, invert=True).pixelColor(0, 1).red() == 255
    print("通过 原值校准、阈值窗、反相和透明边界")


if __name__ == "__main__":
    case_pixels()
    case_virtual()
