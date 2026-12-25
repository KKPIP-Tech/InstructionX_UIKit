# -*- coding: utf-8 -*-
"""按实例、帧号和空间反查分割和测量。"""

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

from InstructionX_UIKit.medical import MeasurementReport, ReportCode, ReportItem, ReportTarget, read_sr, read_seg


def structured(*, implicit=False, missing=False, extra=False):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)

    def seq(tag, *parts):
        return e(tag, "SQ", b"".join(item(p) for p in parts))

    def code(n, label, scheme="DCM", tag=0x0040A043):
        return seq(tag, e(0x00080100, "SH", n)+e(0x00080102, "SH", scheme)+e(0x00080104, "LO", label))

    def node(kind, payload=b"", children=(), relation="CONTAINS"):
        k = e(0x0040A010, "CS", relation) if relation else b""
        return k+e(0x0040A040, "CS", kind)+payload+(seq(0x0040A730, *children) if children else b"")

    def ref(suffix, key, details):
        return seq(0x00081199, e(0x00081150, "UI", "1.2.840.10008.5.1.4.1.1."+suffix)
                   + e(0x00081155, "UI", key)+details)

    def template(n):
        return seq(0x0040A504, e(0x00080105, "CS", "DCMR")+e(0x0040DB00, "CS", n))

    a = node("TEXT", code("112039", "Tracker")+e(0x0040A160, "UT", "Ref-1"), relation="HAS OBS CONTEXT")
    b = node("UIDREF", code("112040", "Tracker UID")+e(0x0040A124, "UI", "1.2.113"))
    c = node("IMAGE", code("121191", "Segment")+ref("66.4", "1.2.3", e(0x0062000B, "US", 7)))
    image = node("IMAGE", ref("2", "1.2.77", e(0x00081160, "IS", "2")), relation="SELECTED FROM")
    spatial = node("SCOORD", e(0x00700023, "CS", "POLYLINE")
                   +e(0x00700022, "FL", pack("<4f", .5, 2.5, 10.5, 2.5)),
                   [] if missing else [image], "INFERRED FROM")
    num = node("NUM", code("410668003", "Length", "SCT")+seq(0x0040A300,
               e(0x0040A30A, "DS", "10.00")+code("mm", "millimeter", "UCUM", 0x004008EA)), [spatial])
    children = [a, b, c, num]
    if extra:
        children.append(node("FUTURE", e(0x00110011, "LO", "local")))
        children.append(e(0x0040DB73, "UL", pack("<3I", 1, 1, 4)))
        children.append(e(0x0040DB73, "UL", pack("<3I", 1, 1, 7)))
    group = node("CONTAINER", code("125007", "Group")+template("1411"), children)
    payload = e(0x00080016, "UI", "1.2.840.10008.5.1.4.1.1.88.33")+e(0x00080018, "UI", "1.2.123")
    payload += node("CONTAINER", code("126000", "Report")+template("1500"), [group], "")
    syntax = "1.2.840.10008.1.2"+("" if implicit else ".1")
    return read_dicom(SourceSet({"report": part10(payload, syntax)}))

from dataclasses import replace
from InstructionX_UIKit.medical import ReportReferences, DocumentRef, FrameRef, Geometry


def images(count=3):
    for i in range(count):
        a = np.eye(4)
        a[2, 3] = i
        ref = DocumentRef(token, "1.2.77", parser="DICOM", fields=(i+1,))
        y, x = np.indices((24, 32))
        yield FrameRef(ref, (x*y%251).astype('u1'), Geometry(a, "LPS", "mm", "spacing"),
                       dict(frame=i+1, frames=count, storage="1.2.840.10008.5.1.4.1.1.2",
                            reference="1.2.4", modality="CT"))


frames = tuple(images())
report = read_sr(structured(extra=True), token)
seg = read_seg(document(), token)
index = ReportReferences(frames, [seg])
key = (1, 1, 4)

v = index.locations(report, key)
assert len(v) == 4 and v[0].frame is frames[1]
assert v[0].points == ((0., 2.), (10., 2.)) and v[0].graphic == "POLYLINE"
assert v[0].mapping() is None and report.items[key].value == "10.00"
assert all(x.mask is seg.masks[0] and x.segment == 7 for x in v[1:])
assert [x.number for x in v[1:]] == [1, 2, 3]
assert index.segments_for(frames[1]) == ((seg.ref, seg.frames[2]),)
assert index.referring_items(report, seg.ref, segment=7) == ((1, 1, 3),)
assert index.referring_items(report, seg.ref, segment=5) == ()
assert index.referring_items(report, frames[1].ref) == (key+(1, 1),)
assert index.referring_items(report, replace(frames[1].ref, revision=7)) == ()
assert np.allclose(v[1].mapping().map_index(v[1].frame, v[1].mask.grid, (5, 4, 0)), (3, 4, 2))
rejects(lambda: ReportReferences(frames).locations(report, key), "report.missing")
assert report.items[key].display == "10.00 mm"
rejects(lambda: ReportReferences([frames[0], frames[2]], [seg]).locations(report, key), "report.missing")
rejects(lambda: ReportReferences([*frames, frames[1]]), "report.range")
rejects(lambda: index.locations(read_sr(structured(missing=True), token), key), "report.missing")
rejects(lambda: index.locations(report, (1, 1, 5)), "report.unsupported")
rejects(lambda: index.locations(report, (1, 1, 7)), "report.dangling")
wrong = replace(frames[1], geometry=frames[0].geometry)
rejects(lambda: ReportReferences([frames[0], wrong, frames[2]], [seg]).locations(report, key), "report.plane")
wrong = replace(frames[1], dimensions={**frames[1].dimensions, "storage": "1.2.3"})
rejects(lambda: ReportReferences([wrong]).locations(report, key), "report.class")
print("通过：结构化数值与几何、分割及帧反查、偏移半像素、缺件及错平面")
