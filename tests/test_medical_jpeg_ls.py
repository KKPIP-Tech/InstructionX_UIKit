# -*- coding: utf-8 -*-
"""逐帧 JPEG-LS 码字和可选独立发布参考图像。"""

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

from tests.medical_inputs import complete, sample_root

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


def segment(tag, data):
    return b"\xff"+bytes([tag])+pack(">H", len(data)+2)+data


def ls(payload, *, mode=0, near=0, depth=8, preset=None, color=False,
       syntax=None, rows=2, cols=2):
    bands = 3 if color else 1
    sof = pack(">BHHB", depth, rows, cols, bands)+b"".join(bytes([i+1, 17, 0]) for i in range(bands))
    extra = segment(248, b"\1"+pack(">5H", *preset)) if preset else b""
    scan = bytes([bands])+b"".join(bytes([i+1, 0]) for i in range(bands))+bytes([near, mode, 0])
    blob = b"\xff\xd8"+segment(247, sof)+extra+segment(218, scan)+payload+b"\xff\xd9"
    uid = syntax or ("81" if near else "80")
    return document([blob], rows=rows, cols=cols, syntax=jpeg+uid, signed=0,
                    photo="RGB" if color else "MONOCHROME2", bits=8 if depth <= 8 else 16, depth=depth)


# 两行各有两个零样本。首四位都是长度为 1 的完整游程，末尾以零补足。
for depth in (8, 12, 16):
    for near in (0, 3):
        frame = read_dicom_frame(ls(b"\xf0", near=near, depth=depth), token)
        assert not frame.pixels.any() and frame.dimensions["lossy"] == bool(near)
        assert frame.bits == depth
assert not pixels(ls(b"\xf0", mode=2, color=True)).any()
assert not pixels(ls(b"\xff\x78", mode=1, color=True)).any()
assert not pixels(ls(b"\xf0", preset=(255, 9, 9, 9, 31))).any()
# 1×1 非零样本，游程终止、预测误差 -1 和 +1 的独立码字。
assert pixels(ls(b"\x40", rows=1, cols=1))[0, 0] == 255
assert pixels(ls(b"\x50", rows=1, cols=1))[0, 0] == 1
rejects(lambda: pixels(ls(b"\xf0", near=1, syntax="80")), "dicom.ls_mode")
rejects(lambda: pixels(ls(b"\xf0", preset=(255, 9, 8, 9, 31))), "dicom.ls_preset")
rejects(lambda: pixels(ls(b"\xff\x01")), "dicom.ls_stuff")
rejects(lambda: pixels(ls(b"\xf1")), "dicom.ls_trailing")
rejects(lambda: pixels(ls(b"\x00")), "dicom.ls_truncated")
rejects(lambda: pixels(ls(b"\xf0", mode=1)), "dicom.ls_mode")
print("通过 JPEG-LS 无损和近无损、默认与非默认参数、位填充和交织")

external = sample_root() / "temp/med-codecs"
verified = 0
for family in ("t16", "t8c0", "t8c1", "t8c2", "t8nd"):
    for limit in (0, 3):
        path = external/f"{family}e{limit}.jls"
        rgb = family.startswith("t8c")
        reference = external/("test16.pgm" if family == "t16" else "test8.ppm" if rgb else "test8bs2.pgm")
        if not complete(path, reference):
            continue
        size = 128 if family == "t8nd" else 256
        bits, depth = (16, 12) if family == "t16" else (8, 8)
        scan = document([path.read_bytes()], rows=size, cols=size, bits=bits, signed=0, depth=depth,
                        photo="RGB" if rgb else "MONOCHROME2", syntax=jpeg+("81" if limit else "80"))
        data = np.frombuffer(reference.read_bytes().split(b"\n", 3)[-1], ">u2" if depth == 12 else "u1")
        actual = pixels(scan).ravel().astype(int)
        assert np.max(np.abs(actual-data)) <= limit, path.name
        if path.name == "t16e3.jls" and complete(external/"t16e3.pgm"):
            target = np.frombuffer((external/"t16e3.pgm").read_bytes().split(b"\n", 3)[-1], ">u2")
            assert np.array_equal(actual, target)
        verified += 1
print(f"外部合规样本核对 {verified} / 10")
if verified < 10:
    print(f"[跳过] 缺少 {10-verified} 组 JPEG-LS 码流或参考像素")
