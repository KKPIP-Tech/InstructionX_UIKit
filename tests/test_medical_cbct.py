# -*- coding: utf-8 -*-
"""颅颌面三种输入与严格绑定的跨对象定位。"""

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
    CancelToken, SourceSet, SourceToken, MedicalError, read_dicom, enhanced_series,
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
    size = (b"\0\0"+pack("<I", len(data)) if vr in ("SQ", "OW", "OB", "UN", "UT")
            else pack("<H", len(data)))
    return prefix+vr.encode()+size+data


def item(data):
    return pack("<HHI", 0xfffe, 0xe000, len(data)) + data


def part10(body, syntax="1.2.840.10008.1.2.1"):
    return bytes(128)+b"DICM"+element(0x00020010, "UI", syntax)+body

def image_data(*, z=0, modality="CT", uid="1", implicit=False, orientation="1\\0\\0\\0\\1\\0",
               private=0x10, padding=False, mono="MONOCHROME2", raw=None, extra=b""):
    def e(tag, vr, data):
        return element(tag, vr, data, implicit=implicit)
    body = (e(0x00080018, "UI", uid)+e(0x00080060, "CS", modality)
            +e(0x00190000 | private, "LO", "unit")+e(0x00190001 | private<<8, "US", 37)
            +e(0x0020000D, "UI", "2")+e(0x0020000E, "UI", "3")+e(0x00200052, "UI", "4")
            +e(0x00200032, "DS", f"10\\20\\{z}")+e(0x00200037, "DS", orientation)
            +e(0x00280002, "US", 1)+e(0x00280004, "CS", mono)
            +e(0x00280010, "US", 2)+e(0x00280011, "US", 3)+e(0x00280030, "DS", "0.8\\0.5")
            +e(0x00280100, "US", 16)+e(0x00280101, "US", 12)+e(0x00280102, "US", 11)
            +e(0x00280103, "US", 1)+extra)
    if padding:
        body += e(0x00280120, "SS", -2048)
    if modality == "CT":
        body += e(0x00281052, "DS", "-100")+e(0x00281053, "DS", "2")+e(0x00281054, "LO", "HU")
    blob = raw if raw is not None else pack("<6H", 0xfff, 0, 1, 0x800, 2, 3)
    body += e(0x7FE00010, "OW", blob)
    return part10(body, "1.2.840.10008.1.2" if implicit else "1.2.840.10008.1.2.1")


token = SourceToken("scan", 1)


def study(keys, mr=False, implicit=False, missing=False, uid="2.1"):
    def e(tag, vr, value):
        return element(tag, vr, value, implicit=implicit)
    def group(tag, *contents):
        return e(tag, "SQ", b"".join(item(c) for c in contents))
    def pointer(tag):
        return e(0x00209165, "AT", pack("<HH", tag >> 16, tag & 65535))
    content = []
    raw = bytearray()
    for t, echo, layer in keys:
        values = pack("<3I", t+1, echo+1, layer+1)
        pos = group(0x00209111, e(0x00209128, "UL", t+1)+e(0x00209057, "UL", layer+1)
                    +e(0x00209157, "UL", values))
        pos += group(0x00209113, e(0x00200032, "DS", f"10\\20\\{layer*2}"))
        if mr:
            pos += group(0x00189114, e(0x00189082, "FD", pack("<d", 12.*(echo+1))))
        content.append(pos)
        raw.extend(pack("<6H", *([t*100+echo*10+layer]*6)))
    pointers = [pointer(0x00209128), pointer(0x00189082 if mr else 0x00610008), pointer(0x00209057)]
    shared = group(0x00289110, e(0x00280030, "DS", "0.8\\0.5"))
    shared += group(0x00209116, e(0x00200037, "DS", "1\\0\\0\\0\\1\\0"))
    extra = (e(0x00280008, "IS", str(len(keys)))+group(0x00209222, *pointers)
             +group(0x52009229, shared)+group(0x52009230, *(content[1:] if missing else content)))
    extra += element(0x00080016, "UI", storage+uid)
    data = image_data(modality="DX" if uid == "13.1.2" else "CT", implicit=implicit, raw=bytes(raw), extra=extra)
    return read_dicom(SourceSet({"obj":data}))


from dataclasses import replace
from InstructionX_UIKit.medical import (
    dicom_index, read_cbct, Mesh, MprView, DocumentRef, SpatialMapping,
)

storage = "1.2.840.10008.5.1.4.1.1."
keys = [(0, 0, z) for z in (2, 0, 1)]
classic = {}
for z in (2, 0, 1):
    extra = element(0x00080016, "UI", storage+"2")+element(0x00080008, "CS", "ORIGINAL\\PRIMARY\\AXIAL")
    raw = image_data(z=z*2, uid=str(z+1), extra=extra)
    classic[str(z)] = raw.replace(element(0x00281054, "LO", "HU"), b"")
series = dicom_index(SourceSet(classic)).series[0]
assert series.volume(token).unit == "HU"
classic_volume = read_cbct(series, token)
assert not classic_volume.unit and classic_volume.dimensions["cbct"]
enhanced = read_cbct(study(keys), token)
assert enhanced.unit == "HU" and enhanced.dimensions["explicit_unit"]
from InstructionX_UIKit.medical import projection_info, read_dicom_frame
cranio_source = study(keys, uid="13.1.2")
assert projection_info(cranio_source) is None
rejects(lambda:projection_info(cranio_source,kind="dx"),"projection.type")
assert read_dicom_frame(cranio_source,token).geometry.space=="LPS"
cranio = read_cbct(cranio_source, token)
assert not cranio.unit and np.array_equal(cranio.voxels[:, 1, 2], [0, 1, 2])
rejects(lambda: read_cbct(study(keys, uid="4"), token), "cbct.storage")
rejects(lambda: read_cbct(study(keys+[(1, 0, z) for z in (0, 1, 2)]), token), "dimension.keys")
ref = DocumentRef(SourceToken("mesh", 1), "upper", 4, "STL")
mesh = Mesh(ref, [[.5, .4, 1.4], [1, 0, 0], [2, 0, 0]], [[0, 1, 2]], "upper", "dental", "mm", 2., "host")
hit = dict(ref=mesh.ref, partition="upper", local=tuple(mesh.vertices[0]), world=(200, 201, 202))
pose = np.eye(4)
pose[:3, 3] = (10, 20, 0)
for volume in (classic_volume, enhanced, cranio):
    mapping = SpatialMapping(mesh.ref, volume.ref, pose, 3, confirmed=True)
    assert not mapping.accepts(volume, mesh)
    mark = mapping.locate_surface(mesh, volume, hit)
    assert np.allclose(mark["world"], [11, 20.8, 2.8])
    assert np.allclose(mark["index"], [2, 1, 1.4])
    assert max(abs(np.subtract(mark["nearest"], mark["index"]))) <= .5
    assert np.allclose(mapping.inverse().map_index(volume, mesh, mark["index"]), hit["local"])
    view = MprView()
    view.set_document(volume)
    view.set_angles(12., -9., 20.)
    view.set_position(mark["world"])
    expose(view, 760, 512)
    assert np.allclose(view.position()["index"], mark["index"])
    if volume is cranio:
        assert view.sample_at() == 1
    assert not view.render_info()["failure"]
    dispose(view)
    for blocked in (replace(mapping, confirmed=False), replace(mapping, source=replace(ref, revision=5))):
        rejects(lambda: blocked.locate_surface(mesh, volume, hit), "mapping.unconfirmed")
    rejects(lambda: mapping.locate_surface(mesh, volume, dict(hit, partition="lower")), "mapping.pick")
    rejects(lambda: mapping.locate_surface(mesh, volume, dict(hit, local=(4, 0, 0))), "mapping.bounds")
    rejects(lambda: replace(mapping, matrix=np.zeros((4, 4))), "mapping.invalid")
print("通过 经典与增强 CT、颅颌面多帧、单位隔离、斜切与原始网格点双向追溯")
