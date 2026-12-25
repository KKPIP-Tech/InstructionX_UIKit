# -*- coding: utf-8 -*-
"""双版本科研体、压缩、数据域、空间冲突、无单位和损坏头。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import gzip
from struct import pack_into

import numpy as np
from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_nifti, volume_at,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def header(v1=True, endian="<", flip=False, units=10, count=2):
    length = 348 if v1 else 540
    data = bytearray(length+4)
    def field(first, second, *vals):
        pos, fmt = first if v1 else second
        pack_into(endian+fmt, data, pos, *vals)
    field((0, "i"), (0, "i"), length)
    field((344, "4s"), (4, "8s"), b"n+1\0" if v1 else b"n+2\0\r\n\x1a\n")
    field((40, "8h"), (16, "8q"), 4, 2, 2, 2, count, 1, 1, 1)
    field((70, "2h"), (12, "2h"), 4, 16)
    field((76, "8f"), (104, "8d"), -1, 2, 3, 4, .125, 0, 0, 0)
    field((108, "f"), (168, "q"), length+4)
    field((112, "2f"), (176, "2d"), 2., -1.)
    field((123, "B"), (500, "i"), units)
    field((252, "2h"), (344, "2i"), 1, 1)
    field((268, "3f"), (376, "3d"), 9., 8., 7.)
    field((280, "12f"), (400, "12d"), (-2 if flip else 2), 0, 0, 9, 0, 3, 0, 8, 0, 0, -4, 7)
    return bytes(data) + np.repeat([3, 7], 8).astype(endian+"i2").tobytes()


def load(data, *, limit=None, **options):
    return read_nifti(SourceSet({"source": data}, limits=limit), SourceToken("test", 1), **options)


for v1 in (True, False):
    for endian in ("<", ">"):
        raw = header(v1, endian)
        for data in (raw, gzip.compress(raw)):
            vol = load(data)
            assert vol.voxels.shape == (2, 2, 2, 2) and not vol.voxels.flags.writeable
            assert vol.dimensions["interval_ns"] == 125_000_000 and not vol.dimensions["conflict"]
            assert vol.geometry.space == "RAS" and np.allclose(vol.geometry.to_world((1, 1, 1)), (11, 11, 3))
            for n, val in enumerate((5, 13)):
                one = volume_at(vol, n)
                assert one.ref.fields == (n,) and one.voxels[0, 0, 0]*one.slope+one.intercept == val
                assert one.geometry is vol.geometry
            rejects(lambda: volume_at(vol, 2), "volume.time")
        conflict = header(v1, endian, True)
        blocked = load(conflict)
        assert blocked.dimensions["conflict"] and not blocked.geometry.calibrated
        assert load(conflict, transform="sform").geometry.to_world((1, 0, 0))[0] == 7.
        assert load(conflict, transform="qform").geometry.to_world((1, 0, 0))[0] == 11.
        assert not load(header(v1, endian, units=0)).geometry.calibrated
rejects(lambda: load(raw[:-2]), "truncated")
rejects(lambda: load(gzip.compress(raw)[:-2]), "truncated")
rejects(lambda: load(gzip.compress(raw)+b"x"), "compressed.trailing")
rejects(lambda: load(gzip.compress(raw), limit=Limits(decoded_bytes=40)), "limit")
rejects(lambda: load(raw, limit=Limits(max_frames=1)), "limit")
rejects(lambda: load(header(count=-1)), "dimension")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: load(raw, cancel=cancel), "cancelled")
print("通过 四维 NIfTI 单文件两端序、两版次、压缩和原始值、冲突阻断与显式解释")
