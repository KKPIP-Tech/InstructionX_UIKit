# -*- coding: utf-8 -*-
"""乱序影像、符号扩展、媒体引用、私有块重排与跨层几何。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from struct import pack
from InstructionX_UIKit.medical import SourceSet, MedicalError, SourceToken, read_dicom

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

import numpy as np
from InstructionX_UIKit.medical import dicom_index, read_dicom_frame

token = SourceToken("image", 1)
for mode in (False, True):
    for modality in ("CT", "MR"):
        source = SourceSet({k: image_data(z=z, modality=modality, implicit=mode,
                                          uid=str(z), private=0x10+z)
                            for k, z in zip(("a", "b", "c"), (4, 0, 2))})
        index = dicom_index(source)
        assert not index.failures and len(index.series) == 1
        s = index.series[0]
        assert s.distances == (0., 2., 4.) and not s.reasons
        assert [d.name for d in s.datasets] == ["b", "c", "a"]
        for d in s.datasets:
            assert d.private(0x19, "unit", 1, vr="US") == 37
            assert d.private(0x19, "unknown", 1) is None
        frame = read_dicom_frame(s.datasets[0], token)
        assert frame.pixels[0, 0] == -1 and frame.pixels[1, 0] == -2048
        assert frame.unit == ("HU" if modality == "CT" else "")
        assert frame.probe(0, 0) == (-102 if modality == "CT" else -1)
        assert np.allclose(frame.geometry.to_world([2, 1, 0]), [11, 20.8, 0])
        volume = s.volume(token)
        assert np.allclose(volume.geometry.to_world([0, 1, 2]), [10, 20.8, 4])
bad = {str(i): image_data(z=z, uid=str(i)) for i,z in enumerate((0, 2, 2, 7))}
bad["loc"] = image_data(orientation="0\\0\\1\\0\\1\\0")
bad["t"] = image_data()[:-1]
index = dicom_index(SourceSet(bad))
assert len(index.series) == 2 and index.failures == (("t", "truncated"),)
assert index.series[0].reasons == ("duplicate", "spacing")
rejects(lambda: index.series[0].volume(token), "dicom.irregular")
f = read_dicom_frame(read_dicom(SourceSet({"k": image_data(padding=True, mono="MONOCHROME1")})), token)
assert f.probe(0, 1) is None and f.photometric == "MONOCHROME1"
assert f.probe(2, 0) == -98
entries = [item(element(0x00041500, "CS", key)+element(0x00041511, "UI", uid))
           for key, uid in (("D\\B", "2"), ("D\\A", "1"), ("MISSING", "5"), ("..\\A", "4"))]
media = {"DICOMDIR": part10(element(0x00041220, "SQ", b"".join(entries))),
         "D/A": image_data(uid="1"), "D/B": image_data(uid="2", z=1)}
index = dicom_index(SourceSet(media))
assert {d.name for d in index.datasets} == {"D/A", "D/B"}
assert {error for _, error in index.failures} == {"resource_path", "missing_part"}
print("双小端、乱序、符号、几何、媒体引用和私有创建者通过")
