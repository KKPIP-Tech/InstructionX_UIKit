# -*- coding: utf-8 -*-
"""独立列出的样本差分与预测结果。"""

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

def segment(tag, payload):
    return b"\xff"+bytes([tag])+pack(">H", len(payload)+2)+payload


def compressed(mode, *, bits=8, diffs=None, restart=False):
    prefix = b"\xff\xd8"+segment(195, pack(">BHHB", bits, 2, 3, 1)+b"\x01\x11\x00")
    # 长度统一为 5 位，码值直接等于差分类别。差分序列独立指定。
    prefix += segment(196, bytes(5)+bytes([17])+bytes(11)+bytes(range(17)))
    if restart:
        prefix += segment(221, pack(">H", 3))
    prefix += segment(218, bytes([1, 1, 0, mode, 0, 0]))

    def scan(items):
        code = ""
        for delta in items:
            length = abs(delta).bit_length()
            code += format(length, "05b")
            if length not in (0, 16):
                field = delta if delta > 0 else (1 << length)-1+delta
                code += format(field, "0"+str(length)+"b")
        code += "1"*((-len(code)) % 8)
        return int(code, 2).to_bytes(len(code)//8, "big").replace(b"\xff", b"\xff\0")

    values = diffs or [2, 10, -5, -5, 1, 2]
    body = scan(values[:3])+b"\xff\xd0"+scan(values[3:]) if restart else scan(values)
    return prefix+body+b"\xff\xd9"


def read_ll(data, *, uid="57", bits=8):
    return pixels(document([data], syntax=jpeg+uid, bits=bits, depth=bits, signed=0))


expected = ([125, 126, 128], [125, 141, 137], [125, 131, 142], [125, 136, 133],
            [125, 131, 130], [125, 138, 136], [125, 133, 136])
for n, second in enumerate(expected, 1):
    assert read_ll(compressed(n)).tolist() == [[130, 140, 135], second], n
assert read_ll(compressed(1, restart=True), uid="70").tolist() == [[130, 140, 135], [123, 124, 126]]
assert read_ll(compressed(1, bits=16, diffs=[32768, 200, -201, 2, 5, -3]),
               bits=16).tolist() == [[0, 200, 65535], [2, 7, 4]]
rejects(lambda: read_ll(compressed(2), uid="70"), "dicom.jpeg_prediction")
rejects(lambda: read_ll(compressed(1)[:-3]+b"\xff\xd9"), "dicom.jpeg_truncated")
rejects(lambda: read_ll(compressed(1, restart=True).replace(b"\xff\xd0", b"\xff\xd2")),
        "dicom.jpeg_restart")
rejects(lambda: read_ll(compressed(0)), "dicom.jpeg_prediction")
print("通过 无损 JPEG 七种预测、16 位模差分、按行重启和错误压缩码")
