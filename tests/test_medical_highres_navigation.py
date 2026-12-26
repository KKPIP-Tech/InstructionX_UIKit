# -*- coding: utf-8 -*-
"""本地浮点切片与运行时构造小样本的自适应原尺寸读数。"""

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


from hashlib import sha256
import gzip
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
import numpy as np
from demo.manual.examples import lessons
from tests.medical_inputs import complete, sample_root
from InstructionX_UIKit.medical import NiftiSlices

key = "medical_frame_navigator"
ns = {"__name__": "copied_example"}
exec(compile(lessons()[key].source(runnable=True), key, "exec"), ns)


def tiny_scan(folder):
    # 按公开格式构造机械斜坡，各层可用像素值和坐标双重分辨。仅写临时目录。
    raw = np.arange(37*24*23, dtype="<f4").reshape(37, 24, 23)
    head = bytearray(352)
    pack_into("<i", head, 0, 348)
    pack_into("<8h", head, 40, 3, 23, 24, 37, 1, 1, 1, 1)
    pack_into("<2h", head, 70, 16, 32)
    pack_into("<8f", head, 76, 1, .1, .1, .1, 0, 0, 0, 0)
    pack_into("<2f", head, 108, 352, 1)
    pack_into("<B", head, 123, 2)
    pack_into("<2h", head, 252, 1, 1)
    pack_into("<12f", head, 280, .1, 0, 0, 0, 0, .1, 0, 0, 0, 0, .1, 0)
    head[344:348] = b"n+1\0"
    image = bytes(head)+raw.tobytes()
    archive = gzip.compress(image)
    name = "fixture.nii.gz"
    path = folder/name
    path.write_bytes(archive)

    def load(cancel):
        return ns["_research_cache"](folder, name, len(archive), sha256(archive).hexdigest(),
                                     len(image), sha256(image).hexdigest(), cancel)

    return raw, dict(key="axial-100um", path=path, load=load, directory=str(folder), name=name,
                     title="自动生成的空间斜坡", url="about:blank")


def wait_for(predicate, timeout=12):
    until = monotonic()+timeout
    while not predicate() and monotonic() < until:
        sleep(.015)
        settle(8)
    assert predicate()


def exercise(demo, shape, raw=None):
    panel, bar = demo.view, demo.view.nav
    depth = shape[0]
    def check(n):
        wait_for(lambda: not bar.state()["pending"] and panel.image.frame is not None)
        frame = panel.image.frame
        assert bar.state()["displayed"].number == n == bar.state()["cursor"]
        assert not bar.state()["timed"] and frame.timestamp_ns is None
        assert panel.image.frame_index == n-1 and frame.ref.fields == (n-1,)
        assert bar.state()["displayed"].ref == frame.ref
        assert frame.pixels.shape == shape[1:] and frame.pixels.dtype == np.float32
        assert not frame.pixels.flags.writeable
        assert frame.geometry.calibrated and frame.geometry.unit == "mm"
        assert np.allclose(frame.geometry.to_world((0, 0, 0)), panel.volume.geometry.to_world((0, 0, n-1)))
        if raw is not None:
            np.testing.assert_array_equal(frame.pixels, raw[n-1])
        elif n == 575:
            assert sha256(frame.pixels.astype("<f4", copy=False).tobytes()).hexdigest() == (
                "963220e55544671c1ef435364957798fbb0302396316f5cc55773d58f2e3402e")
    wait_for(lambda: not demo.task, 235 if raw is None else 15)
    assert isinstance(panel.volume, NiftiSlices) and panel.volume.shape == shape, demo.status.text()
    assert not panel.frames and len(bar._images) <= 32
    check(depth//2+1)
    for n in (1, depth, 7):
        bar.seek(n)
        check(n)
    for n in range(1, 29):
        bar.seek(n)
    check(28)
    panel.image.set_frame_index(10)
    check(11)
    assert not panel.image.grab().isNull()


with TemporaryDirectory() as directory:
    folder = Path(directory).resolve()
    raw, fixture = tiny_scan(folder)
    with patch.dict(ns, {"_edlow_volume": lambda root: fixture}):
        demo = ns[key](root=folder)
        expose(demo, 934, 614)
        exercise(demo, raw.shape, raw)
        original = next((folder/".preview").glob("*.nii"))
        demo.read(str(original))
        exercise(demo, raw.shape, raw)
        broken = folder/"broken.nii"
        broken.write_bytes(original.read_bytes()[:-1])
        demo.read(str(broken))
        wait_for(lambda: demo.task is None)
        assert demo.view.image.frame is None and not demo.view.points
        fixture["path"].write_bytes(b"broken")
        demo.example()
        wait_for(lambda: demo.task is None)
        assert "校验" in demo.status.text() and "失败" in demo.status.text()
        assert not demo.view.points and not list(folder.rglob("*.partial"))
        dispose(demo)
print("通过 运行时生成的浮点切片、逐层定位、切源及损坏文件拒收")

sample = ns["_edlow_volume"](sample_root())
if complete(sample["path"]):
    demo = ns[key](root=sample_root())
    demo.picker.setCurrentIndex(next(i for i, entry in enumerate(demo.samples) if entry["key"] == sample["key"]))
    expose(demo, 1020, 768)
    exercise(demo, (1148, 1651, 1263))
    dispose(demo)
    print("通过 本机原件一千一百四十八层按需读取及中央层完整像素摘要")
else:
    print("本机没有该原件，已用现场生成的浮点影像完成切片功能回归")
