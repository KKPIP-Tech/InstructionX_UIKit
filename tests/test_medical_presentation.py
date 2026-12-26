# -*- coding: utf-8 -*-
"""原图与显示区锚点、物理像素、换源清理和无累积变换。"""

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


from struct import pack

import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_dicom, read_dicom_frame,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def element(tag, vr, data, *, implicit=False):
    if vr in ("US", "SS", "UL") and type(data) is int:
        data = pack({"US": "<H", "SS": "<h", "UL": "<I"}[vr], data)
    if isinstance(data, str):
        data = data.encode()
    if len(data) % 2:
        data += b"\x00" if vr in ("UI", "OB") else b" "
    prefix = pack("<HH", tag >> 16, tag & 65535)
    if implicit:
        return prefix+pack("<I", len(data))+data
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "OV", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body





from dataclasses import replace
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, Geometry, DisplayGraphic, PresentationState, read_gsps,
)

token = SourceToken("presentation", 2)
storage = "1.2.840.10008.5.1.4.1.1.4"
y, x = np.indices((144, 184))
base = FrameRef(DocumentRef(token, "1.2.96", parser="DICOM", fields=(2,)), (x+y).astype("u2"),
                Geometry(np.eye(4), "LPS", "mm", "spacing"),
                dict(series="1.2.95", storage=storage, frame=2, frames=3), photometric="MONOCHROME2")


def presentation(*, implicit=False, n=2, flip="Y", angle=90, br=(165, 129), anchor=(.82, .21),
                 mode="SCALE TO FIT", lut="IDENTITY", extra=False):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)

    def seq(tag, *parts):
        return e(tag, "SQ", b"".join(item(p) for p in parts))

    def coord(tag, pair):
        return e(tag, "FL", pack("<2f", *pair))

    def graphic(kind, *points, unit="PIXEL", fill="N"):
        f = [v for p in points for v in p]
        return (e(0x00700020, "US", 2)+e(0x00700021, "US", len(points))
                +e(0x00700022, "FL", pack("<"+"f"*len(f), *f))+e(0x00700023, "CS", kind)
                +e(0x00700005, "CS", unit)+e(0x00700024, "CS", fill))

    def txt(value, pos, units):
        return (e(0x00700006, "ST", value)+e(0x00700004, "CS", units)
                +coord(0x00700014, pos)+e(0x00700015, "CS", "Y"))

    target = (e(0x00081150, "UI", storage)+e(0x00081155, "UI", "1.2.96")
              +e(0x00081160, "IS", str(n)))
    refs = seq(0x00081140, target)
    data = e(0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.11.1")+e(0x00080018, "UI", "1.2.99")
    data += seq(0x00081115, e(0x0020000E, "UI", "1.2.95")+refs)
    data += seq(0x00283110, refs+e(0x00281050, "DS", "144.5")+e(0x00281051, "DS", "200"))
    data += e(0x00700042, "US", angle)+e(0x00700041, "CS", flip)+e(0x20500020, "CS", lut)
    area = e(0x00700052, "SL", pack("<ii", 21, 16))+e(0x00700053, "SL", pack("<ii", *br))
    area += e(0x00700100, "CS", mode)+e(0x00700101, "DS", ".5\\.5")
    if mode == "MAGNIFY":
        area += e(0x00700103, "FL", pack("<f", 2.))
    data += seq(0x0070005A, refs+area)
    name = e(0x00700002, "CS", "REVIEW")
    data += seq(0x00700060, name+e(0x00700062, "IS", "1"))
    shapes = [graphic("POLYLINE", (35.5, 52.5), (62.5, 69.5))]
    if extra:
        shapes.extend((graphic("CIRCLE", (64., 63.), (64., 76.), fill="Y"),
                       graphic("POINT", (.5, .5), unit="DISPLAY"),
                       graphic("ELLIPSE", (42., 62.), (66., 62.), (54., 58.), (54., 66.)),
                       graphic("INTERPOLATED", (2., 4.), (55., 80.), (132., 22.))))
    data += seq(0x00700001, refs+name+seq(0x00700009, *shapes)
                +seq(0x00700008, txt("A", (35.5, 52.5), "PIXEL"), txt("B", anchor, "DISPLAY")))
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"presentation": part10(data, syntax)}))

from InstructionX_UIKit.medical import ImageViewport
v = ImageViewport(controls=False)
v.set_controls(False, captions=False)
v.set_document([base, replace(base, ref=replace(base.ref, fields=(3,)),
                              dimensions={**base.dimensions, "frame": 3})])
v.set_window(124., 181.)
v.set_view(zoom=1.27, rotation=25., pan=(20., 8.))
measurements = []
v.measurement_changed.connect(measurements.append)
expose(v, 568, 446)
state = read_gsps(presentation(extra=True), token, base, revision=3)
v.set_presentation(state)
settle()
assert v.window_level() == dict(center=144.5, width=200., invert=False)
assert v.view_state()["rotation"] == 90 and v.view_state()["flip"] == (True, False)
r = v.image_rect()
unit = min(r.width()/114, r.height()/145)
start = r.center()-QPointF(57*unit, 72.5*unit)
a = v.presentation_point("PIXEL", (35.5, 52.5))
b = v.presentation_point("DISPLAY", (.82, .21))
assert (a-start-QPointF((52.5-15)*unit, (35.5-20)*unit)).manhattanLength() < 1.e-6
assert (b-start-QPointF(.82*114*unit, .21*145*unit)).manhattanLength() < 1.e-6
assert a == v.image_to_view(35, 52) and v.probe_at(a)["value"] == 87
v.set_presentation(state)
assert a == v.image_to_view(35, 52)
v.set_view(zoom=1.41, pan=(9., 17.))
assert v.presentation_point("PIXEL", (35.5, 52.5)) == v.image_to_view(35, 52) != a
assert v.presentation_point("DISPLAY", (.82, .21)) == b
rejects(lambda: v.set_presentation(replace(state, target=replace(base.ref, key="1.2.4"))), "gsps.target")
rejects(lambda: v.set_presentation(replace(state, ref=replace(state.ref, revision=1))), "stale")
assert v.presentation is state and v.view_state()["zoom"] == 1.41 and v.window_level()["center"] == 144.5
v.set_presentation()
assert not v.presentation and v.view_state()["zoom"] == 1.27 and v.view_state()["rotation"] == 25.
assert v.window_level()["center"] == 124. and v.window_level()["width"] == 181.
fixed = read_gsps(presentation(mode="TRUE SIZE"), token, base)
rejects(lambda: v.set_presentation(fixed), "gsps.calibration")
v.set_presentation(fixed, pixels_per_mm=4.5)
assert np.isclose((v.image_to_view(12, 8)-v.image_to_view(12, 9)).manhattanLength()*v.devicePixelRatioF(), 2.25)
v.set_presentation(read_gsps(presentation(mode="MAGNIFY"), token, base))
assert np.isclose((v.image_to_view(12, 8)-v.image_to_view(12, 9)).manhattanLength()*v.devicePixelRatioF(), 2.)
settle()
v.set_frame_index(1)
assert not v.presentation and v.window_level()["center"] == 124. and not measurements
assert np.array_equal(base.pixels, x+y) and not v.render_info()["failure"]
if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    assert v.backend == "rhi"
dispose(v)
print("通过：方向次序、量化窗、双锚点、实际像素倍率、清源及错误绑定", app.platformName())
