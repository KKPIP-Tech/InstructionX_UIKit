# -*- coding: utf-8 -*-
"""压缩媒体集、目录缺件、路径、展开上限及坏包。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from io import BytesIO
from struct import pack
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
from InstructionX_UIKit.medical import (
    CancelToken, Limits, SourceSet, MedicalError, dicom_index, media_sources,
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



def media(files, limits=None):
    result = BytesIO()
    with ZipFile(result, "w", compression=ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return SourceSet({"zip":result.getvalue()}, limits=limits)


items = [item(element(0x00041500, "CS", "S\\"+name)+element(0x00041511, "UI", uid))
         for name, uid in (("A", "1"), ("B", "2"))]
files = {"ROOT/DICOMDIR":part10(element(0x00041220, "SQ", b"".join(items))),
         "ROOT/S/A":image_data(uid="1")}
index = dicom_index(media_sources(media(files)))
assert len(index.datasets) == 1 and index.failures[0][1] == "missing_part"
files["ROOT/S/B"] = image_data(uid="2", z=3)
index = dicom_index(media_sources(media(files)))
assert not index.failures and index.series[0].distances == (0., 3.)
rejects(lambda: media_sources(media({"../A":b"x"})), "resource_path")
rejects(lambda: media_sources(media({"A":b"", "a":b""})), "media.path")
link = ZipInfo("link")
link.external_attr = 0o120777 << 16
rejects(lambda: media_sources(media({link: b"other"})), "media.member")
rejects(lambda: media_sources(media({**files, "DICOMDIR":b""})), "media.ambiguous")
rejects(lambda: media_sources(media(files, Limits(decoded_bytes=100))), "limit")
rejects(lambda: media_sources(media({"A":bytes(1024*1024)})), "limit")
rejects(lambda: media_sources(SourceSet({"z":b"bad"})), "media.archive")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: media_sources(media(files), cancel=cancel), "cancelled")
print("通过 单层 ZIP、缺件后重新导入、越界、歧义、软链接、展开上限及取消")
