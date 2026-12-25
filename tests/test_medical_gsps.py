# -*- coding: utf-8 -*-
"""灰阶呈现空间顺序、显示区与双锚点。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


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

for flag in (True, False):
    state = read_gsps(presentation(implicit=flag, extra=True), token, base)
    assert state.area == (21, 16, 165, 129) and state.flip and state.rotation == 90
    assert state.window == (144.5, 200.) and not state.inverse and state.aspect == (.5, .5)
    assert state.graphics[-2].points[0] == (35.5, 52.5)
    assert state.graphics[-1].units == "DISPLAY" and len(state.graphics) == 7
    assert state.graphics[1].filled and not hasattr(state.graphics[0], "length")
    rejects(lambda: state.validate(replace(base, ref=replace(base.ref, revision=1))), "gsps.target")
assert read_gsps(presentation(mode="MAGNIFY"), token, base).magnification == 2.
assert read_gsps(presentation(lut="INVERSE"), token, base).inverse
rejects(lambda: read_gsps(presentation(flip="N"), token, base), "gsps.order")
rejects(lambda: read_gsps(presentation(n=1), token, base), "gsps.target")
rejects(lambda: read_gsps(presentation(anchor=(1.2, .2)), token, base), "gsps.units")
rejects(lambda: read_gsps(presentation(angle=19), token, base), "gsps.transform")
rejects(lambda: read_gsps(presentation(lut="INVALID"), token, base), "gsps.lut")
rejects(lambda: read_gsps(presentation(), token, replace(base, pixels=base.pixels[:26])), "gsps.bounds")
print("通过：两种编码的帧范围、窗值、旋转和翻转次序、显示区、图文与失效")
