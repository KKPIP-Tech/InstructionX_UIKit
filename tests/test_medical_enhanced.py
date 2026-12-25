# -*- coding: utf-8 -*-
"""增强型多维几何、组合与缺失层。"""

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


def study(keys, mr=True, implicit=False, missing=False):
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
    data = image_data(modality="MR" if mr else "CT", implicit=implicit, raw=bytes(raw), extra=extra)
    return read_dicom(SourceSet({"obj":data}))


keys = [(t, echo, z) for z in (2, 0, 1) for echo in (1, 0) for t in (1, 0)]
for implicit in (False, True):
    data = enhanced_series(study(keys, implicit=implicit), token, revision=7)
    assert data.index.token == token and not data.conflicts
    assert [a.key for a in data.index.axes] == ["time", "echo", "layer"]
    assert data.index.axes[1].labels == ("12", "24")
    for i, coord in enumerate(data.positions):
        assert data.frame(coord).ref == data.index.resolve(coord)
        assert data.frame(coord).dimensions["frame"] == i+1
    vol = data.volume(dict(time=1, echo=0))
    assert np.array_equal(vol.voxels[:, 0, 0], [100, 101, 102])
    assert np.allclose(vol.geometry.to_world([1, 1, 2]), [10.5, 20.8, 4.])
    assert vol.frame_keys == tuple(data.frame((1, 0, i)).ref for i in range(3))
    bad = enhanced_series(study(keys[:-1]+[keys[0]], implicit=implicit), token)
    assert bad.conflicts == ((1, 1, 2),)
    rejects(lambda: bad.volume(dict(time=1, echo=1)), "dicom.duplicate")
    rejects(lambda: bad.volume(dict(time=0, echo=0)), "dicom.missing_frame")
    assert bad.volume(dict(time=0, echo=1)).voxels[0, 0, 0] == 10
    rejects(lambda: enhanced_series(study(keys, missing=True), token), "dicom.functional_group")
    ct = enhanced_series(study([(0, 0, i) for i in range(3)], mr=False, implicit=implicit), token)
    assert not any(axis.key == "echo" for axis in ct.index.axes)
    assert ct.volume({"time":0,"tag-00610008":0}).unit == "HU"
print("通过 增强多帧显隐式功能组、交错回波、时相、未知维度、重复和缺层")
