# -*- coding: utf-8 -*-
"""测量视图的万节点滚动、逐帧原图、遗漏目标及过期。"""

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

from InstructionX_UIKit.medical import MeasurementReportView
from InstructionX_UIKit.i18n import set_language
from tools.audit_components import audit_widget

v = MeasurementReportView()
events = []
v.reference_activated.connect(events.append)
expose(v, 942, 520)
assert not audit_widget(v, "MeasurementReportView")
v.set_document(report, index, path=key)
settle()
assert v.location_count == 4 and v.location.frame is frames[1]
assert v._value.text() == "10.00 mm" and v._preview.frame is frames[1]
v._go.click()
assert events[-1]["target"] == frames[1].ref and events[-1]["points"][0] == (0., 2.)
v.set_grouped(True)
v._next.click()
settle()
assert v.selected == key and v.location.segmentation == seg.ref and v._preview._mask.available
assert v.activate_reference() and events[-1]["segmentation_frame"] == 1 and events[-1]["segment"] == 7
v.set_references(ReportReferences(frames), expected=report.ref)
settle()
assert v._value.text() == "10.00 mm" and v._preview.frame is None
assert not v.activate_reference() and not v._go.isEnabled() and v.issue == "report.missing"
assert len(events) == 2 and not v._preview._mask.available
v.select((1, 1, 5))
assert v.issue == "report.unsupported"
v.set_texts({"srTitle": "Review", "srMissing": "Missing"})
assert v._title.text() == "Review" and v._preview.hint == "Missing"
v.set_texts({})
v.set_read_only(True)
v._modes.set_current(0)
v.set_references(index)
v.select(key)
v.resize(386, 538)
theme.set_mode("dark")
set_language("en", root=v)
settle(60)
assert v._tree.viewport().rect().intersects(v._tree.visualRect(v._tree.currentIndex()))
assert v._go.text() == "Locate source" and v._preview.frame is frames[1]
assert not audit_widget(v, "MeasurementReportView")
v.resize(944, 535)
root = ReportItem((1,), "CONTAINER")
ref2 = replace(report.ref, revision=2)
big = MeasurementReport(ref2, [root, *(ReportItem((1, i), "IMAGE",
        ReportCode(str(i)), targets=(ReportTarget("1.2.77", frames=((i % 3)+1,)),))
        for i in range(1, 10001))])
v.set_document(big, index)
v._expand.click()
settle(50)
assert v._model.rowCount(v._model.at((1,))) == 10000
rejects(lambda: v.set_references(index, expected=report.ref), "stale")
for n in (10000, 1, 8966, 169, 4301, 9830, 18):
    v.select((1, n))
    settle(18)
    assert v.activate_reference() and events[-1]["target"] == frames[n % 3].ref
    assert v._tree.viewport().rect().intersects(v._tree.visualRect(v._tree.currentIndex()))
assert not v._preview.render_info()["failure"]
if app.platformName() not in ("offscreen", "minimal", "minimalegl"):
    assert v._preview.backend == "rhi"
v.set_document(report, path=key)
assert not v.activate_reference() and not v._preview.frame
v.clear()
assert not v.selected and v._model.rowCount() == 0 and not v._go.isEnabled()
dispose(v)
print("通过：万节点浏览、图形与分割复核、四种选区、失效与清源", app.platformName())
