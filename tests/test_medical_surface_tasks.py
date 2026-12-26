# -*- coding: utf-8 -*-
"""验证有界曲面工作单。"""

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


import numpy as np
from PySide6.QtCore import QObject, QThreadPool
from InstructionX_UIKit.medical import Mesh, SourceToken, DocumentRef
from InstructionX_UIKit.medical._surface_tasks import SurfaceTasks

ref = DocumentRef(SourceToken("grid", 1), "pair")
m = Mesh(ref, [[0, 0, 0], [3, 0, 0], [0, 4, 0], [3, 4, 0]], [[0, 1, 2], [1, 2, 3]])
anchors = (dict(partition="", face=0, barycentric=(1., 0., 0.)),
           dict(partition="", face=1, barycentric=(0., 0., 1.)))
task = dict(mode="path", anchors=anchors, scale=2.)
host = QObject()
worker = SurfaceTasks(host, 1 << 20)
published = []
worker.ready.connect(published.append)
pool = QThreadPool.globalInstance()


def flush():
    for _ in range(3):
        assert pool.waitForDone(2000)
        settle(10)


for i in range(31):
    worker.submit(m, {**task, "revision":i})
flush()
assert len(published) == 1 and published[0]["revision"] == 30 and published[0]["value"] == 14.
assert not published[0]["path"].flags.writeable
g = worker._index
worker.submit(m, task)
flush()
assert worker._index is g
worker.submit(m, dict(mode="section", local=((1., 0., 0.), (1., 1., 0.), (1., 0., 1.)), scale=1.))
flush()
assert len(published) == 3 and published[-1]["value"] == 4.
worker.submit(m, task)
worker.clear(release=True)
flush()
assert len(published) == 3 and worker._index is None
worker.submit(m, task)
delete(host)
flush()
assert len(published) == 3
print("通过 曲面任务合并、最新修订、异步角点剖面、索引复用与销毁中断")
