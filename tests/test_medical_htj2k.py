# -*- coding: utf-8 -*-
"""核验 HTJ2K 传输语法、无损精度和有损容差。"""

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
from PIL import Image, features

if not features.check("jpg_2000"):
    print("[跳过] 当前安装缺少 JPEG 2000 插件")
    raise SystemExit(0)


# 独立 OpenJPH 0.33.0 生成的 16 × 16 人工阶梯与有损回读，均无医学数据。
# 三级分解，.201 采用 LRCP，.202 采用 RPCL + TLM + 按分辨率分块，.203 量化步长 0.0039。
# 冻结容差为无损逐点相等、有损最大 4 且平均 1 灰阶。
v201 = bytes.fromhex(
    "ff4fff510029400000000010000000100000000000000000000000100000001000000000000000000001070101ff"
    "500008000200000002ff52000c00000001000304044001ff5c000d2048505050505050484848ff64001700014f70"
    "656e4a50482056657220302e33332e302eff90000a0000000000520001ff93c02a00ff6d22da00419400c0134012"
    "0010c80102740088135300c0151004a0866118aa70827500e2c7ecb400c02b201380eeeeeeeee7c0a7a7a7c27800"
    "00fd83aeba9600ffd9"
)
v202 = bytes.fromhex(
    "ff4fff5100294000000000100000001000000000000000000000001000000010000000000000000000010f0101ff"
    "50000800020000000aff52000c00020001000304044001ff5c000d2088909090909090888888ff64001700014f70"
    "656e4a50482056657220302e33332e302eff55001c006000000000001e00000000002400000000002d0000000000"
    "3eff90000a00000000001e0004ff93c0002b00ff7f4bdba225fedb01419400ff90000a0000000000240104ff93c0"
    "0015100004e0901248c90502740028899200c35400ff90000a00000000002d0204ff93c000159000056046881162"
    "841821aa748275008214441041fec05281ecb600ff90000a00000000003e0304ff93c0002d580005a81ec0037800"
    "0fe0013c8007f000e7ca7a7a74027800000200000000000000fefd90807bf64201ecba00ffd9"
)
v203 = bytes.fromhex(
    "ff4fff510029400000000010000000100000000000000000000000100000001000000000000000000001070101ff"
    "500008000200000022ff52000c00020001000304044000ff5c001722672f67466746675e50005000504257cc57cc"
    "575bff64001700014f70656e4a50482056657220302e33332e302eff90000a0000000000600001ff93c00550b5fe"
    "11148bfe00a19400c0054c004809120810f00102b400de335300c015f004c0d6a6894e5b3b4d34fd324bca9b7600"
    "04fed5ecb400c016b0764655cfa8ea19553da3fa5c95fc95fc95fe2b8b7b00ffd9"
)
vrgb = bytes.fromhex(
    "ff4fff51002f40000000001000000010000000000000000000000010000000100000000000000000000307010107"
    "0101070101ff500008000200000003ff52000c00020001010304044001ff5c000d2050585858585858505050ff64"
    "001700014f70656e4a50482056657220302e33332e302eff90000a00000000010f0001ff93c01500f7f296f60083"
    "3400c015201c2e5c0afe00c73400c013801121fe018d7400c009a004c00cf30082740048e400235400c009a004c0"
    "08c401027400999900435400c009a004c008c401027400878700435400c00a8801528410f2aa70027500a210e2c0"
    "0001ecb600c00a880154822008aa70827500cb6559fec01081ecb600c00a880154822008aa70827500c36118fec0"
    "1081ecb600c016dc0156000000000000000000000000000001380d4e035380d62c54adbd006edbb6fd927bf649ec"
    "b800c0159005a0cccccccce7c0a7a7a7c278006108218410fefd80007bf60001ecba00c015900560cccccccce7c0"
    "a7a7a7c27800bdbbbbbbfdf27bf7c9ecb800ffd9"
)
voutput = bytes.fromhex(
    "00102030405060708090a0b0c0d0e0f000112131415161718191a1b1c1d1e0f101122232425262728292a2b2c2d2"
    "e1f203132333435363738393a3b3c3d3e3f304142434445464748494a4b4c4d4e4f405152535455565758595a5b5"
    "c5d5e5f506162636465666768696a6b6c6d6e6f606172737475767778797a7b7c7d7e7f707182838485868788898"
    "a8b8c8d8e8f809192939495969798999a9b9c9d9e9f90a1a2a3a4a5a6a7a8a9aaabacadaeafa0b1b2b3b4b5b6b7b"
    "8b9babbbcbdbebfb0b1c2c3c4c5c6c7c8c9cacbcccdcecfc0d1d2d3d4d5d6d7d8d9dadbdcdddedfd0e1e2e3e4e5e"
    "6e7e8e9eaebecedeeefe0e1f2e3f4f5e6e7e8e9fafbecedfeeff"
)


def scan(data, syntax, bits=8, photo="MONOCHROME2"):
    return document(data, syntax=jpeg+syntax, signed=0, rows=16, cols=16, depth=bits, bits=bits,
                    photo=photo)


from unittest.mock import patch
with patch.object(features, 'version', return_value="2.4.0"):
    rejects(lambda: pixels(scan([v201], "201")), "dicom.no_decoder")
if tuple(map(int, features.version("jpg_2000").split(".")[:2])) < (2, 5):
    print("通过 缺解码器路径")
    print("[跳过] 当前插件无 HTJ2K 支持，未验证解码像素")
    raise SystemExit(0)

x, y = np.indices((16,16), dtype=np.uint8)[::-1]
ramp = x*16+y
color = np.stack([ramp, y*16+x, ramp[::-1]], -1)
for blob, uid, depth, photo, expected in (
        (v201,"201",8,"MONOCHROME2",ramp),
        (v202,"202",16,"MONOCHROME1",ramp.astype(np.uint16)*257),
        (vrgb,"201",8,"YBR_RCT",color)):
    frame = read_dicom_frame(scan([blob], uid, depth, photo), token)
    assert np.array_equal(frame.pixels, expected)
    assert not frame.dimensions["lossy"]
    assert expected.ndim == 3 or frame.allows("probe")

image = read_dicom_frame(scan([v203],"203"), token)
assert image.dimensions["lossy"] and not image.allows("probe")
for src in (ramp, np.frombuffer(voutput,np.uint8).reshape(16,16)):
    errors = abs(image.pixels.astype(int)-src)
    assert errors.max() <= 4 and errors.mean() <= 1
    print("有损误差",errors.max(),errors.mean())
rejects(lambda: pixels(scan([v201],"90")), "dicom.jp2_syntax")
rejects(lambda: pixels(scan([v201],"202")), "dicom.jp2_rpcl")
rejects(lambda: pixels(scan([v203],"201")), "dicom.jp2_irreversible")
rejects(lambda: pixels(scan([v201[:80],v201[80:]],"201")), "dicom.fragment")
rejects(lambda: pixels(scan([v201[:-2]],"201")), "dicom.jpeg_truncated")
for marker, offset, code in ((0x55,11,'tile'),(0x50,6,'syntax'),(0x52,12,'syntax')):
    bad = bytearray(v202)
    bad[bad.index(bytes([255,marker]))+offset] ^= 1
    rejects(lambda: pixels(scan([bytes(bad)],"202",16)), "dicom.jp2_"+code)
doc = document([v201,v201[:-3]], frames=2, syntax=jpeg+"201", rows=16, cols=16, bits=8, depth=8, signed=0)
assert np.array_equal(pixels(doc),ramp)
rejects(lambda: pixels(doc,1), "dicom.jpeg_truncated")
assert doc.value(0x00080018) == "1.2.3"
print("通过 HTJ2K 三种传输语法、彩色变换、能力与分片冲突、截断末帧和标签保留")
