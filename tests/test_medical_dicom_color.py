# -*- coding: utf-8 -*-
"""核对通道顺序、颜色变换、有损标记和用途隔离。"""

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
from InstructionX_UIKit.medical import ImageViewport, image_annotation, measure_image, frame_image

fmt = dict(rows=2, cols=2, bits=8, depth=8, signed=0)
rgb = np.array([[[255, 0, 0], [255, 0, 0]], [[0, 70, 230], [0, 70, 230]]], np.uint8)
strips = [bytes((255, a, 255, b)) for a, b in ((255, 0), (0, 70), (0, 230))]
rle_rgb = pack("<4I", 3, 64, 68, 72)+bytes(48)+b"".join(strips)
for planar in (0, 1):
    packed = (rgb.transpose(2, 0, 1) if planar else rgb).tobytes()
    for src in (document([], **fmt, plain=packed, photo="RGB", planar=planar),
                document([rle_rgb], **fmt, photo="RGB", planar=planar)):
        color = read_dicom_frame(src, token)
        assert np.array_equal(color.pixels, rgb)
        assert color.probe(1, 1) == (0, 70, 230)
        assert frame_image(color).pixelColor(1, 1).getRgb() == (0, 70, 230, 255)
for code, block in (("YBR_FULL", [76, 85, 255]*2+[127, 128, 128]*2),
                    ("YBR_FULL_422", [76, 76, 85, 255, 127, 127, 128, 128])):
    ybr = read_dicom_frame(document([], **fmt, photo=code, plain=bytes(block)), token)
    assert ybr.dimensions["original_photometric"] == code and ybr.photometric == "RGB"
    assert ybr.probe(0, 0) == (254, 0, 0) and ybr.probe(1, 1) == (127,)*3
rejects(lambda: pixels(document([], **fmt, photo="RGB", planar=2, plain=bytes(12))), "dicom.color")
rejects(lambda: pixels(document([], **fmt, photo="YBR_FULL_422", plain=bytes(6))), "truncated")
doc = document([], plain=bytes(range(4)), **fmt, extra=element(0x00282110, "CS", "01"))
lossy = read_dicom_frame(doc, token)
assert lossy.dimensions["lossy"] and not lossy.allows("geometry")
assert lossy.probe(1, 0) is None
roi = image_annotation(lossy, "k", "rectangle", [(0, 0), (1, 1)])
for uses in ((), ("geometry",), ("probe",), ("statistics",)):
    frame = replace(lossy, dimensions=dict(lossy.dimensions, verified_uses=uses))
    output = measure_image(frame, roi)
    assert (frame.probe(0, 1) is not None) == ("probe" in uses)
    assert (output["value"] is not None) == ("geometry" in uses)
    assert bool(output["statistics"]["count"]) == ("statistics" in uses)

view = ImageViewport()
view.set_controls(False, captions=False)
view.set_document(lossy)
expose(view, 576, 396)
assert view.probe_at(view.image_to_view(1, 1)) is None
before = view.grab().toImage()
view.set_texts({"lossy": "Unverified"})
settle()
assert before != view.grab().toImage()
view.set_document(color)
settle()
assert not view.render_info()["failure"]
assert view.probe_at(view.image_to_view(1, 1))["value"] == (0, 70, 230)
dispose(view)
print("通过 原生 RGB、RLE 字节平面、YBR 两种采样、有损提示和逐用途定量保护")
