# -*- coding: utf-8 -*-
"""三类分割、跨字节像素、一基源引用和偏移网格。"""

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




token = SourceToken("seg", 1)


def document(kind="BINARY", *, bits=None, fraction="PROBABILITY", maximum=100, groups=True,
             irregular=False, repeat=False, missing=False, trunc=False, implicit=False, value=None):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)

    def seq(tag, parts):
        return e(tag, "SQ", b"".join(item(p) for p in parts))

    label = kind == "LABELMAP"
    fractional = kind == "FRACTIONAL"
    bits = bits or (16 if label else 8 if fractional else 1)
    frames = (2, 0, 1)
    n = len(frames)
    a = np.zeros((n, 5, 7), dtype=np.uint16)
    a[:, 4, 3] = value if value is not None else 7 if label else 42 if fractional else 1
    a[1, 0, 0] = 7 if label else 1
    if bits == 1:
        raw = np.packbits(a.astype(np.uint8), bitorder="little").tobytes()
    else:
        raw = a.astype("<u2" if bits == 16 else "u1").tobytes()
    parts = (0, 7) if label else (7, 12) if repeat else (7,)
    segs = [e(0x00620004, "US", k)+e(0x00620005, "LO", str(k)) for k in parts]
    content = e(0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.66."+("7" if label else "4"))
    content += e(0x00080018, "UI", "1.2.3")+e(0x00200052, "UI", "1.2.4")
    content += e(0x00280002, "US", 1)+e(0x00280004, "CS", "MONOCHROME2")
    content += e(0x00280008, "IS", str(n))+e(0x00280010, "US", 5)+e(0x00280011, "US", 7)
    content += e(0x00280100, "US", bits)+e(0x00280101, "US", bits)+e(0x00280102, "US", bits-1)
    content += e(0x00280103, "US", 0)+e(0x00620001, "CS", kind)+seq(0x00620002, segs)
    if fractional:
        content += e(0x0062000E, "US", maximum)+e(0x00620010, "CS", fraction)
    shared = seq(0x00289110, [e(0x00280030, "DS", "1\\1")+e(0x00180088, "DS", "1")])
    shared += seq(0x00209116, [e(0x00200037, "DS", "1\\0\\0\\0\\1\\0")])
    content += seq(0x52009229, [shared])
    items = []
    for i, z in enumerate(frames):
        z = 4 if irregular and z == 2 else z
        data = seq(0x00209113, [e(0x00200032, "DS", f"2\\0\\{z}")]) if not missing or i else b""
        if not label:
            data += seq(0x0062000A, [e(0x0062000B, "US", 12 if repeat and not i else 7)])
        src = e(0x00081155, "UI", "1.2.77")+e(0x00081160, "IS", str(z+1))
        items.append(data+seq(0x00089124, [seq(0x00082112, [src])]))
    if groups:
        content += seq(0x52009230, items)
    content += e(0x7FE00010, "OB", raw[:-2] if trunc else raw)
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"file": part10(content, syntax)}))

from InstructionX_UIKit.medical import (
    Geometry, Volume, DocumentRef, SpatialMapping, Segmentation, Segment, read_seg,
)


for implicit in (True, False):
    for kind in ("BINARY", "LABELMAP", "FRACTIONAL"):
        d = read_seg(document(kind, implicit=implicit), token)
        mask = d.for_segment(7)
        assert len(d.masks) == 1 and d.reference == "1.2.4"
        assert [f.layer for f in d.frames] == [2, 0, 1]
        assert d.frames[0].sources == (("1.2.77", (3,)),)
        assert mask.grid.frame_keys == (2, 3, 1)
        assert np.all(mask.samples[:, 4, 3] == (1 if kind == "BINARY" else 7 if kind == "LABELMAP" else 42))
        assert mask.samples[0, 0, 0] and not mask.samples[2, 0, 0]
        assert not mask.samples.flags.writeable
        assert np.allclose(mask.grid.geometry.to_world((3, 4, 1)), (5, 4, 1))
        s = mask.statistics(7)
        assert s["count"] == 4
        if kind == "FRACTIONAL":
            assert s["weight"] == 1.27 and s["volume_mm3"] is None
        else:
            assert s["volume_mm3"] == 4.
        other = Volume(DocumentRef(token, "base"), np.ones((4, 5, 8)), Geometry(np.eye(4), "LPS", "mm", "test"))
        mapping = SpatialMapping(other.ref, mask.grid.ref, np.eye(4), 1, True)
        assert tuple(mapping.map_index(other, mask.grid, (5, 4, 1))) == (3., 4., 1.)
assert read_seg(document("LABELMAP", bits=8), token).for_segment(7).samples.dtype == np.uint8
assert read_seg(document("FRACTIONAL", fraction="OCCUPANCY"), token).for_segment(7).statistics(7)["volume_mm3"] == 1.27
pair = read_seg(document(repeat=True), token)
assert len(pair.masks) == 2 and pair.for_segment(12).samples.shape == (1, 5, 7)
rejects(lambda: read_seg(document("FRACTIONAL", value=101), token), "mask.value")
rejects(lambda: read_seg(document("LABELMAP", value=8), token), "seg.undefined")
rejects(lambda: read_seg(document(trunc=True), token), "seg.length")
rejects(lambda: read_seg(document(groups=False), token), "seg.geometry")
rejects(lambda: read_seg(document(missing=True), token), "seg.geometry")
rejects(lambda: read_seg(document(irregular=True), token), "seg.irregular")
rejects(lambda: Segmentation(other, (Segment(7, "part"),)), "mask.type")
print("通过：二值跨帧位流、八位分数、两种标签深度、源帧方向和修订、整网格统计")
