# -*- coding: utf-8 -*-
"""多帧时基、超声区域和拒绝跨区域换算。"""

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



rle = "1.2.840.10008.1.2.5"
jpeg = "1.2.840.10008.1.2.4."
token = SourceToken("codec", 1)


def document(parts, *, bot=b"", frames=1, syntax=rle, extra=b"", rows=2, cols=3, bits=16, depth=12,
             signed=1, photo="MONOCHROME2", planar=0, limits=None, plain=None):
    color = not photo.startswith("MONOCHROME")
    body = (element(0x00080018, "UI", "1.2.3")+element(0x00280008, "IS", str(frames))
            +element(0x00280002, "US", 3 if color else 1)+element(0x00280004, "CS", photo)
            +element(0x00280010, "US", rows)+element(0x00280011, "US", cols)
            +element(0x00280100, "US", bits)+element(0x00280101, "US", depth)
            +element(0x00280102, "US", depth-1)+element(0x00280103, "US", signed)+extra)
    if color:
        body += element(0x00280006, "US", planar)
    if plain is None:
        body += pack("<HH4sI", 0x7fe0, 0x10, b"OB\0\0", 0xffffffff)+item(bot)
        body += b"".join(item(s+b"\0"*(len(s)%2)) for s in parts)
        body += pack("<HHI", 0xfffe, 0xe0dd, 0)
    else:
        body += element(0x7fe00010, "OB", plain)
        syntax = "1.2.840.10008.1.2.1"
    return read_dicom(SourceSet({"scan":part10(body, syntax)}, limits=limits))


def pixels(doc, n=0, **opts):
    return read_dicom_frame(doc, token, index=n, **opts).pixels

from dataclasses import replace
from InstructionX_UIKit.medical import (
    FrameNavigator, ImageViewport, cine_points, image_annotation, measure_image,
)


def region(x=1, last=8, unit=3, scale=.02):
    return item(element(0x00186012, "US", 1)+element(0x00186024, "US", 3)
                +element(0x00186026, "US", unit)
                +element(0x00186018, "UL", x)+element(0x0018601a, "UL", 2)
                +element(0x0018601c, "UL", last)+element(0x0018601e, "UL", 10)
                +element(0x0018602c, "FD", pack("<d", scale))+element(0x0018602e, "FD", pack("<d", -.05)))


def scan(areas, time=b"", frames=20):
    return document([], frames=frames, rows=12, cols=12, bits=8, depth=8, signed=0,
                    plain=bytes(range(144))*frames,
                    extra=element(0x00080060, "CS", "US")+element(0x00186011, "SQ", areas)+
                    element(0x00280030, "DS", "1\\1")+time)


def timing(t, value):
    return element(0x00280009, "AT", pack("<HH", 0x18, t))+element(0x00180000+t, "DS", value)


source = scan(region(), timing(0x1063, "40")+element(0x00181066, "DS", "-5.25"))
points = cine_points(source, token)
assert points[15].timestamp_ns-points[9].timestamp_ns == 240_000_000
assert points[0].timestamp_ns == -5_250_000
one = read_dicom_frame(source, token, index=9)
assert one.timestamp_ns == points[9].timestamp_ns and one.ref == points[9].ref
assert not one.geometry.calibrated and one.dimensions["regions"][0]["key"] == 1
line = image_annotation(one, "line", "line", [(1, 2), (4, 6)])
value = measure_image(one, line)
assert value["unit"] == "mm" and abs(value["value"]-np.hypot(.6, 2)) < 1.e-8
two = read_dicom_frame(source, token, index=15)
rejects(lambda: measure_image(two, line), "annotation.source")
changed = read_dicom_frame(scan(region(scale=.03)), token, index=9)
rejects(lambda: measure_image(changed, line), "annotation.calibration")
for areas in (region(unit=4), region()+region(x=4, last=9), region(last=3)):
    untrusted = read_dicom_frame(scan(areas), token)
    drawing = image_annotation(untrusted, "line", "line", line.anchors)
    assert measure_image(untrusted, drawing)["unit"] == "px"
for a, b in (((0, 0), (1, 2)), ((0, 1), (10, 11)), ((7, 9), (11, 10))):
    drawing = image_annotation(one, "line", "line", [a, b])
    assert measure_image(one, drawing)["unit"] == "px"
rejects(lambda: pixels(scan(region(last=18))), "dicom.region")
for bad in (b"", timing(0x1063, "-1"), timing(0x1065, "0\\0\\40"), timing(0x1065, "8\\10\\8"),
            timing(0x1065, "0\\33"), element(0x00181063, "DS", "40")):
    assert all(p.timestamp_ns is None for p in cine_points(scan(region(), bad, frames=3), token))
vfr = cine_points(scan(region(), timing(0x1065, "0\\20\\47.5"), frames=3), token)
assert [p.timestamp_ns for p in vfr] == [0, 20_000_000, 67_500_000]
assert [p.duration_ns for p in vfr] == [20_000_000, 47_500_000, None]
nav = FrameNavigator()
nav.set_document(vfr)
nav.seek_time(40_000_000)
assert nav.state()["pending"]["number"] == 2
dispose(nav)
view = ImageViewport()
view.set_document(one)
view.set_tool("measure")
expose(view)
results = []
view.measurement_changed.connect(results.append)
for end, unit in (((4, 6), "mm"), ((10, 6), "px")):
    QTest.mousePress(view, Qt.LeftButton, pos=view.image_to_view(2, 3).toPoint())
    QTest.mouseRelease(view, Qt.LeftButton, pos=view.image_to_view(*end).toPoint())
    assert results[-1]["unit"] == (unit if unit == "mm" else view._text("pixelUnit"))
dispose(view)
print("通过 固定时基、变速多帧、无时基、冻结引用、局部标定和跨区量测阻断")
