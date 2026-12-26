# -*- coding: utf-8 -*-
"""大网格拾取的工作线程和换源边界。"""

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


from concurrent.futures import CancelledError
from threading import Event
from time import monotonic
import gc
from weakref import ref

import numpy as np
from PySide6.QtCore import QThreadPool
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.mesh_geometry import FaceIndex

token = m.SourceToken("jaw", 1)


def make(key, revision, height=0.):
    axis = np.linspace(-1., 1., 183)
    x, y = np.meshgrid(axis, axis)
    a = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    faces = np.vstack([np.column_stack((a, a+1, a+183)), np.column_stack((a+184, a+183, a+1))])
    return m.Mesh(m.DocumentRef(token, key, revision),
                  np.column_stack((x.ravel(), y.ravel(), np.full(x.size, height))), faces, partition=key)


def wait_for(ok):
    stop = monotonic()+10.
    while not ok() and monotonic() < stop:
        settle(20)
    assert ok()


pool = QThreadPool.globalInstance()
v = m.MeshView(controls=False)
v.set_document([make("a", 0), make("b", 0, .4)])
cancelled = Event()
cancelled.set()
try:
    FaceIndex(v.partitions()["a"], stop=cancelled)
    raise AssertionError("取消未生效")
except CancelledError:
    pass
assert not v._preparation._idle.isActive()
v.set_visible("b", False)
expose(v)
wait_for(lambda: "a" in v._indices)
assert set(v._indices) == {"a"}
hit = v.pick(v.project("a", (0., 0., 0.)))
assert hit["partition"] == "a" and hit["ref"] == v.partitions()["a"].ref
assert v._indices["a"].mesh is v.partitions()["a"]
cached = v._indices["a"]
v.set_camera(angles=(48., 7., -3.))
v.set_visible("b", True)
wait_for(lambda: "b" in v._indices)
assert v._indices["a"] is cached
v.freeze()
assert v.apply_patch(m.MeshPatch(cached.mesh.ref, make("a", 1))) == "updated"
assert v._indices["a"] is cached
v.follow_latest()
wait_for(lambda: len(v._indices) == 2)
assert v._indices["a"].mesh is v.partitions()["a"] and v._indices["a"].mesh is not cached.mesh

v.set_mode("points")
v.set_document(make("a", 0))
v.set_mode("points")
settle(180)
assert not v._indices and v._preparation._active is None
v.set_mode("solid")
v.on_ui_deactivated()
settle(180)
assert not v._indices and not v._preparation._idle.isActive()
v.on_ui_activated()
wait_for(lambda: "a" in v._indices)
dispose(v)

# 人为占用唯一的工作线程。换源、隐藏、销毁不得让等待中的任务钉住大数组。
block, entered = Event(), Event()
capacity = pool.maxThreadCount()


def hold():
    entered.set()
    block.wait(15.)


pool.setMaxThreadCount(1)
try:
    pool.start(hold)
    assert entered.wait(4.)
    w = m.MeshView(controls=False)
    w.set_document(make("a", 0))
    old = ref(w.partitions()["a"].vertices)
    expose(w)
    wait_for(lambda: w._preparation._active is not None)
    job = w._preparation._active
    w.set_document(make("a", 0, .7))
    assert job.is_set()
    # 让实际设备也有机会提交下一帧并释放旧几何。
    gc.collect()
    wait_for(lambda: old() is None)
    w.hide()
    assert not w._preparation._idle.isActive()
    w.show()
    settle(165)
    block.set()
    wait_for(lambda: "a" in w._indices)
    assert w._indices["a"].mesh is w.partitions()["a"]
    assert w._indices["a"].lo[0, 2] == .7
    w.set_document(make("b", 0))
    w._preparation._idle.stop()
    w._preparation._start()
    dispose(w)
finally:
    block.set()
    pool.setMaxThreadCount(capacity)
    assert pool.waitForDone(10000)
    settle()

print("通过 大网格首拾取预备、相机复用、冻结、同键换源、隐藏与在途销毁")
