# -*- coding: utf-8 -*-
"""真实间隙、帧号定位、回放、冻结与缩略条。"""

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
from InstructionX_UIKit.medical import (
    AnnotationLayer, DocumentRef, FrameNavigator, FramePoint, FrameRef, ImageViewport, MedicalError, SourceToken,
    frame_image,
)
from InstructionX_UIKit.i18n import set_language


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

now = [1_000_000]
clock = lambda: now[0]


def point(n, epoch=1, timed=True):
    ref = DocumentRef(SourceToken("input", epoch), str(n), 4)
    return FramePoint(ref, n, (n-1)*40_000_000 if timed else None, 40_000_000 if timed else None)


def frame(p):
    return FrameRef(p.ref, np.arange(1024, dtype=np.int16).reshape(32, 32)+p.number, timestamp_ns=p.timestamp_ns)


bar = FrameNavigator(clock=clock, thumbnail_limit=8)
requests = []
bar.frame_requested.connect(requests.append)
points = [point(i) for i in (1, 2, 4, 5, 6, 7, 8, 9)]
bar.set_document(points)
assert requests[-1]["ref"] == points[0].ref
assert not bar.present_frame(requests[-1]["ticket"], points[1].ref)
assert bar.present_frame(requests[-1]["ticket"], points[0].ref)
for p in points:
    assert bar.set_thumbnail(p.ref, frame_image(frame(p)))
expose(bar, 884, 214)
if app.platformName() != "offscreen":
    assert bar.backend == "canvas", bar.render_info()
bar.set_loop(2, 8)
settle()
start_marker = bar._markers["first"].center().toPoint()
where = QPointF(bar._x(bar._track.starts[2]), start_marker.y()).toPoint()
QTest.mousePress(bar, Qt.LeftButton, pos=start_marker)
QTest.mouseMove(bar, where)
QTest.mouseRelease(bar, Qt.LeftButton, pos=where)
assert bar.state()["interval"][0] == 120_000_000
bar.set_loop(2, 8)
bar.step()
bar.step()
assert bar.state()["cursor"] == 3 and bar.state()["displayed"].number == 1
assert not bar.present_frame(requests[-1]["ticket"], points[1].ref)
bar.step()
assert requests[-1]["number"] == 4
assert bar.present_frame(requests[-1]["ticket"], points[2].ref)
bar.seek_time(80_000_000)
assert bar.state()["cursor"] == 3 and bar.state()["displayed"].number == 4
bar.seek(2)
assert bar.play()
now[0] += 40_000_000
bar._tick()
assert bar.state()["cursor"] == 3
now[0] += 240_000_000
bar._tick()
assert bar.state()["cursor"] == 2
bar.hide()
settle()
assert not bar._timer.isActive()
now[0] += 100_000_000
bar.show()
settle()
assert bar._timer.isActive() and bar.state()["cursor"] == 2
bar.freeze()
QTest.keyClick(bar, Qt.Key_End)
assert requests[-1]["number"] == 9
QTest.keyClick(bar, Qt.Key_Right)
QTest.keyClick(bar, Qt.Key_Home)
QTest.keyClick(bar, Qt.Key_I)
assert bar.state()["interval"][0] == 0
QTest.keyClick(bar, Qt.Key_L)
assert not bar.state()["loop"]
settle()
QTest.mouseClick(bar, Qt.LeftButton, pos=bar._lane.center().toPoint())
assert bar.state()["cursor"] == 5
bar.set_read_only(True)
QTest.keyClick(bar, Qt.Key_Right)
assert bar.state()["cursor"] == 5
bar.set_read_only(False)
bar.set_document([point(i, 2, False) for i in (1, 2, 4)], current=1)
assert not bar.state()["timed"] and not bar.play()
rejects(lambda: bar.seek_time(0), "timeline.time")
bar.step(2)
assert bar.state()["cursor"] == 3
assert not bar.set_thumbnail(points[0].ref, frame_image(frame(points[0])))
assert bar._bytes == 0
live = [point(n, 3) for n in range(1, 6)]
bar.set_document(live, current=5, live=True, capacity=8)
image = ImageViewport(controls=False)
marks = AnnotationLayer(image)
image.set_document(frame(live[-1]))
key = marks.add("line", [(3, 5), (10, 5)])
assert marks.measurement(key)["value"] == 7
bar.freeze()
assert not bar.append_frames([point(6, 1)])
assert bar.append_frames([point(i, 3) for i in range(6, 12)])
assert bar.state()["displayed"].number == 5 and bar.state()["newest"].number == 11
assert image.frame.ref == bar.state()["displayed"].ref and marks.measurement(key)["value"] == 7
bar.follow_latest()
assert requests[-1]["number"] == 11
image.set_document(frame(requests[-1]["point"]))
assert bar.present_frame(requests[-1]["ticket"], image.frame.ref)
assert not marks.measurement(key)
bar.freeze()
bar.seek(5)
image.set_document(frame(requests[-1]["point"]))
assert bar.present_frame(requests[-1]["ticket"], image.frame.ref)
assert marks.measurement(key)["value"] == 7
bar.append_frames([point(i, 3) for i in range(12, 21)])
assert bar.state()["displayed"].number == 5 and len(bar._track.points) == 8
bar.follow_latest()
assert requests[-1]["number"] == 20
assert not bar.present_frame(requests[-1]["ticket"], None)
assert not bar.state()["displayed"]
dispose(image)
bar.set_document([point(i, 6) for i in range(1, 10001)], current=1)
for n in (15, 1800, 6521, 10000):
    bar.seek(n)
    assert requests[-1]["index"] == n-1
    settle()
for mode, width in (("dark", 302), ("light", 800)):
    theme.set_mode(mode)
    set_language("en" if width < 400 else "zh", root=bar)
    bar.resize(width, 204)
    settle()
    assert not bar.render_info()["failure"]
bar.clear()
assert not bar.present_frame(requests[-1]["ticket"], requests[-1]["ref"])
assert not bar._timer.isActive() and not bar._images and not bar._buttons
dispose(bar)
print("通过 万帧导航、缺帧、迟到、锁帧标注、时钟、冻结、循环、切源与缩略图回收")
from tempfile import TemporaryDirectory
from demo.manual.examples import lessons
from demo.manual.examples.medical import _openneuro
from time import monotonic, sleep

key = "medical_frame_navigator"
ns = {"__name__": "example"}
exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)
with TemporaryDirectory() as directory:
    demo = ns[key](root=directory)
    expose(demo)
    assert not demo.view.frames and not demo.task
    dispose(demo)
if _openneuro()["path"].exists():
    demo = ns[key]()
    demo.picker.setCurrentIndex(next(i for i, s in enumerate(demo.samples) if s["key"] == "ds006926"))
    expose(demo, 920, 614)
    deadline = monotonic()+25
    while demo.task and monotonic() < deadline:
        sleep(.025)
        settle(15)
    assert not demo.task and len(demo.view.frames) == 200, demo.status.text()
    demo.view.image.set_frame_index(8)
    assert demo.view.nav.state()["displayed"].number == 9
    demo.view.nav.seek(31)
    assert demo.view.image.frame_index == 30
    assert len(demo.view.nav._images) >= 30
    dispose(demo)
else:
    print("未提供外部回波数据，未做实样回归")
print("通过 独立示例、空目录、时间轴与视口双向定位")

from demo.manual.examples.medical import _mesoscale
if _mesoscale()["path"].exists():
    demo = ns[key]()
    demo.picker.setCurrentIndex(next(i for i, item in enumerate(demo.samples) if item["key"] == "ds007418"))
    expose(demo, 962, 692)
    panel = demo.view

    def wait_slice(n):
        deadline = monotonic()+30
        while (demo.task or panel.image.frame is None or panel.nav.state()["pending"]) and monotonic() < deadline:
            sleep(.02)
            settle(15)
        state = panel.nav.state()
        assert not state["timed"] and not state["pending"], demo.status.text()
        assert state["cursor"] == n == state["displayed"].number
        assert state["displayed"].ref == panel.image.frame.ref
        assert panel.image.frame.ref.fields == (n-1,) and panel.image.frame.timestamp_ns is None
        assert (panel.image.frame.pixels == panel.volume.frame(n-1).pixels).all()

    wait_slice(129)
    assert not panel.frames and len(panel.nav._images) == 32
    panel.nav.seek(100)
    panel.nav.seek(129)
    wait_slice(129)
    for n in range(131, 151):
        panel.nav.seek(n)
    wait_slice(150)
    panel.image.set_frame_index(68)
    wait_slice(69)
    panel.nav.seek(141)
    demo.hide()
    settle()
    demo.show()
    wait_slice(141)
    dispose(demo)
    print("通过 原始分辨率逐层读取、快速返回、影像与导航同步及离页恢复")

from demo.manual.examples.medical import _edlow_movie
if _edlow_movie()["path"].exists():
    demo = ns[key]()
    expose(demo, 952, 686)
    panel = demo.view
    bar = panel.nav

    def wait_movie(number):
        until = monotonic()+12
        while (demo.task or panel.image.frame is None or bar.state()["pending"]) and monotonic() < until:
            sleep(.02)
            settle(12)
        state = bar.state()
        assert state["timed"] and state["newest"].number == 1170
        assert state["displayed"].number == number == state["cursor"], state
        assert panel.image.frame.ref == state["displayed"].ref
        assert panel.image.frame.pixels.shape == (1760, 1760)
        assert panel.image.frame.timestamp_ns == round((number-1)*1e9/15)
        assert panel.image.frame.probe(0, 0) is None
        assert not panel.image.frame.geometry.calibrated

    wait_movie(586)
    logs = []
    panel.image.frame_changed.connect(logs.append)
    for n in (1170, 1, 27, 290, 743):
        bar.seek(n)
        wait_movie(n)
    bar.play()
    until = monotonic()+.8
    while monotonic() < until:
        sleep(.004)
        settle(6)
    bar.freeze()
    settle(70)
    assert len(logs) > 5 and all(e["ref"] and not e["state"] for e in logs)
    assert bar.state()["displayed"].ref == panel.image.frame.ref
    bar.seek(1100)
    bar.seek(77)
    bar.seek(586)
    wait_movie(586)
    assert len(bar._images) <= 32 and not panel.frames
    dispose(demo)
    print("通过 核验轴位影片首末帧、全分辨率切换、无中间空态和准确时基")
else:
    print("未提供外部视频索引，跳过实样读取")
