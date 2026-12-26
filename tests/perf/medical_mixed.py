# -*- coding: utf-8 -*-
"""混合窗口与来源替换。仅核对功能、生命周期和资源，不用于实际显示计量。"""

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


import argparse
import gc
import json
from time import monotonic
import weakref

import numpy as np
from PySide6.QtWidgets import QGridLayout, QWidget
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.components.slider import Slider
from InstructionX_UIKit.components.table import Table
from InstructionX_UIKit.medical.ecg import LEADS
from medical_soak import rss


parser = argparse.ArgumentParser()
parser.add_argument("--cycles", type=int, default=50)
parser.add_argument("--width", type=int, choices=(32, 128, 512), default=32)
opt = parser.parse_args()
assert 1 <= opt.cycles <= 500
geo = m.Geometry(np.eye(4), "LPS", "mm", "affine")


def volume_for(index, size):
    ref = m.DocumentRef(m.SourceToken("load", index), "vol", index)
    voxels = np.broadcast_to(np.arange(size, dtype=np.int16)[:, None, None]+index, (size,)*3)
    return m.Volume(ref, voxels, geo, dimensions={"reference": "ramp"})


def mixed():
    parent = QWidget()
    layout = QGridLayout(parent)
    ortho, ray, image = m.MprView(parent), m.VolumeView(parent), m.ImageViewport(parent)
    locator = m.CrosshairLayer(ortho)
    marks = m.AnnotationLayer(image)
    ecg = m.EcgView(parent)
    caliper = m.SignalCaliperLayer(ecg, channel="II")
    table = Table(parent=parent, sortable=False)
    slider = Slider(parent=parent)
    for i, child in enumerate((ortho, ray, image, ecg, table, slider)):
        layout.addWidget(child, i//3, i%3)
    small = volume_for(1, 32)
    ortho.set_document(small)
    ray.set_document(small)
    image.set_document([m.FrameRef(m.DocumentRef(small.ref.token, str(i)), small.voxels[i], geo)
                        for i in range(32)])
    channels = tuple(m.Channel(k, "mV", .005) for k in LEADS)
    raw = np.arange(12000, dtype=np.int16).reshape(-1, 12) % 249
    flags = np.zeros_like(raw)
    flags[300:620, 8] = 1
    ecg.set_document(m.SignalBlock(small.ref.token, channels, raw, 1000, quality=flags))
    ecg.set_window(1)
    caliper.set_cursor("A", "V3", 260)
    caliper.set_cursor("B", "V3", 650)
    assert caliper.interval()["reason"] == "acrossGap"
    table.set_data(["X", "Y"], [[str(i), str(1+i)] for i in range(32)])
    slider.setRange(0, 31)
    expose(parent, 1380, 748)
    for n in (1, 10, 17, 2):
        slider.setValue(n)
        ortho.set_position((4, 5, n), space="index")
        ray.set_camera(angles=(n, 15, -7))
        image.set_frame_index(n)
        k = marks.add("line", [(2, 2), (2, 2+n)])
        table.setCurrentCell(n, 1)
        ecg.set_gain(5 if n < 12 else 10)
        settle(35)
        assert image.frame.pixels[0, 0] == ortho.sample_at() == n+1
        assert marks.measurement(k)["value"] == n
        assert slider.value() == n == table.currentRow()
        assert ray.camera()["angles"][0] == n
        assert all(not w.render_info()["failure"] for w in (ortho, ray, image, ecg))
    print("混合功能", [w.backend for w in (ortho, ray, image, ecg)], flush=True)
    dispose(parent)


def recover():
    start = monotonic()
    seen = []
    ortho = m.MprView(layout="axial")
    ray = m.VolumeView()
    if opt.width < 512:
        expose(ortho, 360, 240)
        expose(ray, 320, 222)
    # 大体数据首先核对宿主切源、空间映射和引用释放。显存与实际呈现另测。
    for i in range(1, opt.cycles+1):
        vol = volume_for(i, opt.width)
        ortho.set_document(vol)
        ray.set_document(vol)
        ortho.set_position((4, 4, 4), space="index")
        assert ortho.volume is ray.volume is vol and ortho.sample_at() == i+4
        seen.append(weakref.ref(vol.voxels))
        del vol
        settle(18)
        if i % 10 == 0 or i == opt.cycles:
            gc.collect()
            print(json.dumps(dict(width=opt.width, switches=i, rss=rss(), elapsed=monotonic()-start,
                                  arrays=sum(ref() is not None for ref in seen))), flush=True)
    ortho.clear()
    ray.clear()
    dispose(ortho)
    dispose(ray)
    gc.collect()
    assert not any(ref() is not None for ref in seen)
    for i in range(1, opt.cycles+1):
        w = m.MprView(layout="axial")
        w.set_document(volume_for(i, 32))
        expose(w, 340, 232)
        w.set_position((4, 5, 6), space="index")
        assert w.sample_at() == i+6 and not w.render_info()["failure"]
        w.hide()
        w.show()
        settle(10)
        dispose(w)
        if i % 10 == 0 or i == opt.cycles:
            gc.collect()
            print(json.dumps(dict(recreated=i, rss=rss(), elapsed=monotonic()-start)), flush=True)


mixed()
recover()
print("通过 同窗联动、切源清空、隐藏恢复与销毁重建")
