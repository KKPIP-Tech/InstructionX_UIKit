# -*- coding: utf-8 -*-
"""以独立读入对照八个方向和多页，拒绝损坏的照片。"""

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

import numpy as np
from PIL import Image, ImageOps
from InstructionX_UIKit.medical import (
    Limits, SourceSet, SourceToken, MedicalError, CancelToken, read_photo,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("photo", 1)
image = np.zeros((24, 32, 3), np.uint8)
image[:12, :16, 0] = 255
image[12:, :16, 1] = 255
image[:12, 16:, 2] = 255
image[12:, 16:] = 255


def make(fmt, turn=1, *, paged=False, pixels=image):
    stream = BytesIO()
    first = Image.fromarray(pixels)
    exif = first.getexif()
    exif[274] = turn
    opts = dict(save_all=True, append_images=[Image.fromarray(pixels[:12])]) if paged else {}
    first.save(stream, format=fmt, exif=exif, quality=95, **opts)
    return stream.getvalue()


def read(data, *, limits=None, **params):
    return read_photo(SourceSet({"local":data}, limits=limits), token, **params)


for orientation in range(1, 9):
    for kind in ("PNG", "JPEG", "TIFF"):
        source = make(kind, orientation)
        frame = read(source, key="a", revision=2)
        assert frame.ref.fields == (0,) and frame.ref.key == "a" and frame.ref.revision == 2
        assert frame.dimensions["orientation"] == orientation and not frame.geometry.calibrated
        assert frame.dimensions["lossy"] == (kind == "JPEG")
        assert frame.allows("statistics") == (kind != "JPEG")
        expected = np.asarray(ImageOps.exif_transpose(Image.open(BytesIO(source))))
        assert expected.shape == frame.pixels.shape
        # 基线 JPEG 两个独立读取入口的逐通道误差上限为 3 级，其他必须逐像素一致。
        assert np.max(np.abs(expected.astype(int)-frame.pixels)) <= (3 if kind == "JPEG" else 0)
        rejects(lambda: read(source, page=1), "photo.page")
        rejects(lambda: read(source, limits=Limits(decoded_bytes=1024)), "limit")
tiff = make("TIFF", 1, paged=True)
page = read(tiff, page=1)
assert page.dimensions["frames"] == 2 and page.ref.fields == (1,)
assert np.array_equal(page.pixels, image[:12])
rejects(lambda: read(tiff, limits=Limits(max_frames=1)), "limit")
rejects(lambda: read(tiff, page=2), "photo.page")
rejects(lambda: read(tiff[:4]+pack("<I", len(tiff))+tiff[8:]), "photo.tiff")
ramp = np.arange(1024, dtype=np.uint16).reshape(32, 32)*63
for kind in ("PNG", "TIFF"):
    frame = read(make(kind, pixels=ramp))
    assert frame.pixels.dtype == np.uint16 and np.array_equal(frame.pixels, ramp), (kind, frame.pixels.dtype)
rejects(lambda: read(b"random"), "photo.format")
rejects(lambda: read(make("JPEG")[:-2]), "photo.jpeg")
rejects(lambda: read(make("PNG")[:-12]), "truncated")
bad = bytearray(make("PNG"))
bad[-14] ^= 1
rejects(lambda: read(bytes(bad)), "photo.png")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: read(tiff, cancel=cancel), "cancelled")
print("通过 照片八种方向、颜色、原始 16 位灰阶、分页、越界和损坏文件")
