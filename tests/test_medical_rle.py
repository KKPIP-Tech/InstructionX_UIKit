# -*- coding: utf-8 -*-
"""逐帧还原独立构造的字节平面，损坏帧不得替换好帧。"""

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

def chunk(first, last):
    return pack("<3I", 2, 64, 64+len(first))+bytes(52)+first+last


a = chunk(b"\2\x0f\x00\x00\2\x08\x00\x00", b"\2\xff\x00\x01\2\x00\x02\x03")
b = chunk(b"\xfe\x00\xfe\x00", b"\xfe\x11\xfe\x33")
bot = pack("<II", 0, len(a)+8)
assert pixels(document([a])).tolist() == [[-1, 0, 1], [-2048, 2, 3]]
for opt in ({}, {"bot":bot}, {"extra":element(0x7fe00001, "OV", pack("<QQ", 0, len(a)+8))+
                              element(0x7fe00002, "OV", pack("<QQ", len(a), len(b)))}):
    scan = document([a, b], frames=2, **opt)
    assert np.array_equal(pixels(scan), pixels(document([a])))
    assert pixels(scan, 1).tolist() == [[17]*3, [51]*3]
bad = document([a, b[:-2]], frames=2)
assert pixels(bad)[0, 0] == -1
rejects(lambda: pixels(bad, 1), "dicom.rle_run")
assert bad.value(0x00080018) == "1.2.3"
rejects(lambda: pixels(document([a, b], frames=2, bot=pack("<II", 0, 23))), "dicom.offsets")
rejects(lambda: pixels(document([a, b], frames=2, bot=pack("<I", 0))), "dicom.offsets")
rejects(lambda: pixels(document([a[:60], a[60:], b], frames=2)), "dicom.ambiguous_fragments")
rejects(lambda: pixels(document([a[:60], a[60:]])), "dicom.fragment")
rejects(lambda: pixels(document([bytes(64)])), "dicom.rle_header")
rejects(lambda: pixels(document([chunk(b"\xfb\0", b"\xfe\x11\xfe\x33")])), "dicom.rle_run")
rejects(lambda: pixels(document([a+bytes(2)])), "dicom.rle_trailing")
rejects(lambda: pixels(document([a], limits=Limits(decoded_bytes=8))), "limit")
unknown = document([a], syntax=jpeg+"51")
assert unknown.value(0x00280010) == 2
rejects(lambda: pixels(unknown), "dicom.no_decoder")
assert not pixels(unknown, codecs={unknown.syntax:lambda *_: bytes(12)}).any()
rejects(lambda: pixels(unknown, codecs={unknown.syntax:lambda *_: b""}), "dicom.decoder_size")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: pixels(bad, cancel=cancel), "cancelled")
print("通过 封装分帧、基本和扩展偏移表、双字节 RLE、跨行拒绝、截断后标签与解码器边界")
