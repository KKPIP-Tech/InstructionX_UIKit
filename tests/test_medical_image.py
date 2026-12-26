# -*- coding: utf-8 -*-
"""医学影像视口的源帧选择、变换、探针对齐和设备显示。"""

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

from dataclasses import replace
import numpy as np
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, ImageViewport, SourceToken, frame_image,
)

token = SourceToken("target", 1)
ref = DocumentRef(token, "a")
geo = Geometry(np.diag([.5, .8, 2, 1]), "LPS", "mm", "affine")
a = np.arange(-2048, 2048, dtype=np.int16).reshape(64, 64)
frame = FrameRef(ref, a, geo, window=(-100, 8192), slope=2, intercept=-100,
                 photometric="MONOCHROME1", unit="u")
frames = [frame, replace(frame, ref=replace(ref, key="b"), pixels=a[::-1])]
native = app.platformName() not in ("minimal", "offscreen", "minimalegl")


def compare(w, point):
    pos = w.image_to_view(*point)
    assert np.allclose(w.view_to_image(pos).toTuple(), point)
    hit = w.probe_at(pos)
    assert hit["value"] == w.frame.probe(*point)
    assert np.allclose(hit["world"], geo.to_world((*point, 0)))
    settle()
    info = w.render_info()
    if native:
        assert w.backend == "rhi", info
    pic = w.grab().toImage()
    x, y = pos.toTuple()
    dpr = w.devicePixelRatioF()
    color = pic.pixelColor(int(x*dpr), int(y*dpr))
    params = w.window_level()
    reference = frame_image(w.frame, window=(params["center"], params["width"]), invert=params["invert"])
    assert abs(color.red()-reference.pixelColor(*point).red()) <= 1, (color, hit, pos)
    return hit


def transform_case():
    w = ImageViewport()
    w.set_document(frames)
    expose(w, 864, 530)
    sample = (22, 28)
    original = compare(w, sample)
    assert w.view_state()["marks"] == ("R", "L", "A", "P")
    w.set_view(zoom=1.25, rotation=90, flip=(True, False), pan=(38, 13))
    w.set_window(0, 2400, invert=True)
    assert compare(w, sample) == original
    assert w.view_state()["marks"] == ("A", "P", "R", "L")
    w.set_view(rotation=33)
    assert compare(w, sample) == original
    if native:
        assert w._surface.state.upload_count == 1
    w.set_frame_index(1)
    assert compare(w, sample)["raw"] != original["raw"]
    assert w.window_level() == dict(center=0, width=2400, invert=True)
    assert w.view_state()["rotation"] == 33
    QTest.keyClick(w, Qt.Key_0)
    QTest.keyClick(w, Qt.Key_Home)
    assert compare(w, sample) == original
    hits = []
    w.probe_changed.connect(hits.append)
    QTest.mouseClick(w, Qt.LeftButton, pos=w.image_to_view(*sample).toPoint())
    assert hits[-1] == original
    w.set_tool("measure")
    distances = []
    w.measurement_changed.connect(distances.append)
    QTest.mousePress(w, Qt.LeftButton, pos=w.image_to_view(20, 20).toPoint())
    QTest.mouseRelease(w, Qt.LeftButton, pos=w.image_to_view(40, 20).toPoint())
    assert abs(distances[0]["value"]-10.) < .2 and distances[0]["unit"] == "mm"
    w.set_document(replace(frame, geometry=Geometry()))
    assert w.view_state()["marks"] == () and w.view_state()["units_per_pixel"] is None
    assert w.probe_at(w.image_to_view(*sample))["world"] is None
    w.resize(350, 202)
    theme.set_mode("dark")
    settle()
    assert "tools" in w._buttons
    dispose(w)
    print("通过 变换往返、成像、反相、探针和测距", app.platformName())


def source_case():
    w = ImageViewport()
    requests = []
    w.frame_requested.connect(requests.append)
    refs = tuple(replace(ref, key=str(i)) for i in range(512))
    w.set_sequence(refs)
    expose(w)
    for i in range(1, 512):
        w.set_frame_index(i)
    assert len(requests) == 512 and w.frame is None
    assert not w.present_frame(requests[17]["ticket"], replace(frame, ref=refs[17]))
    assert not w.present_frame(requests[-1]["ticket"], frame)
    assert w.present_frame(requests[-1]["ticket"], replace(frame, ref=refs[-1]))
    w.set_frame_index(1)
    assert w.frame is None and w._layer() is None
    assert not w.present_frame(requests[-1]["ticket"], None)
    assert not w.present_frame(requests[-1]["ticket"], replace(frame, ref=refs[1]))
    states = []
    w.frame_changed.connect(states.append)
    w.set_frame_index(6, prepared=replace(frame, ref=refs[6]))
    assert len(states) == 1 and states[0]["ref"] == refs[6] and w.frame_index == 6
    assert w.frame is not None and not states[0]["state"]
    try:
        w.set_frame_index(9, prepared=replace(frame, ref=refs[7]))
    except ValueError as error:
        assert str(error) == "image.prepared"
    else:
        raise AssertionError("预取图像必须与目标一致")
    assert len(states) == 1 and w.frame_index == 6
    w.set_frame_index(0)
    ticket = requests[-1]["ticket"]
    w.set_sequence((replace(ref, token=SourceToken("target", 2)),))
    assert not w.present_frame(ticket, replace(frame, ref=refs[0]))
    w.clear()
    assert not w.present_frame(requests[-1]["ticket"], frame)
    assert not w.frame_count and w._layer() is None
    dispose(w)
    print("通过 512 层异步翻层、缺帧、过期修订和切源")


if __name__ == "__main__":
    transform_case()
    source_case()
