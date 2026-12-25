# -*- coding: utf-8 -*-
"""JPEG 基线色彩、封装和有损标记。"""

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

from io import BytesIO
from PIL import Image

def encode(source, *, rgb=False, progressive=False):
    out = BytesIO()
    Image.fromarray(source).save(out, format="JPEG", quality=95, subsampling=0,
                                 keep_rgb=rgb, progressive=progressive)
    return out.getvalue()


def jpeg_doc(blob, *, syntax=jpeg+"50", **params):
    return document([blob], syntax=syntax, bits=8, signed=0, depth=8, rows=16, cols=24, **params)


gray = np.tile(np.arange(24, dtype=np.uint8)*10, (16, 1))
colors = np.stack((gray, gray[:, ::-1], np.full_like(gray, 5)), axis=-1)
for array, photo in ((gray, "MONOCHROME2"), (colors, "RGB"), (colors, "YBR_FULL")):
    blob = encode(array, rgb=photo == "RGB")
    expected = np.asarray(Image.open(BytesIO(blob)))
    doc = jpeg_doc(blob, photo=photo)
    frame = read_dicom_frame(doc, token)
    assert frame.dimensions["lossy"] and not frame.allows("geometry")
    assert np.max(np.abs(frame.pixels.astype(int)-expected)) <= 3
    if photo == "RGB":
        # 移除 APP14 后只能从传输数据集确定 RGB 意义。
        adobe = blob.index(b"Adobe")-4
        bare = blob[:adobe]+blob[adobe+16:]
        assert np.max(np.abs(pixels(jpeg_doc(bare, photo=photo)).astype(int)-expected)) <= 3

blob = encode(gray)
start = len(blob)//4*2
parts = [blob[:start], blob[start:], blob]
second = len(blob)+len(blob)%2+16
scan = document(parts, syntax=jpeg+"50", bits=8, signed=0, depth=8, rows=16, cols=24, frames=2,
                bot=pack("<II", 0, second))
assert np.array_equal(pixels(scan), pixels(scan, 1))
rejects(lambda: pixels(jpeg_doc(blob[:-5])), "dicom.jpeg_truncated")
rejects(lambda: pixels(jpeg_doc(encode(gray, progressive=True))), "dicom.jpeg_header")
rejects(lambda: pixels(jpeg_doc(blob, photo="RGB")), "dicom.jpeg_header")
rejects(lambda: pixels(jpeg_doc(blob, syntax=jpeg+"51")), "dicom.no_decoder")
print("通过 JPEG 基线分片、无变换 RGB、亮色分量、位深、标记与错误语法隔离")
