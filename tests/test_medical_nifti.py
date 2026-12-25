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
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, open_nifti, read_nifti, volume_at,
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

class Tracked:
    """仅在合理范围内提供文件头及末层，禁止尝试读取整份文件。"""

    def __init__(self, data, length=None):
        self.data = data
        self.size = length or len(data)
        self.calls = []

    def read_at(self, offset, length):
        self.calls.append((offset, length))
        assert length <= len(self.data)
        if offset >= len(self.data):
            return self.data[-length:]
        return self.data[offset:offset+length]


for v1 in (True, False):
    for order in ("<", ">"):
        raw = header(v1, order)
        obj = Tracked(raw)
        source = SourceSet({"v": obj}, limits=Limits(decoded_bytes=8))
        token = SourceToken("view", 3)
        info = open_nifti(source, token, key="key", revision=4)
        assert info.shape == (2, 2, 2, 2) and sum(n for _, n in obj.calls) == len(raw)-32
        one = info.frame(1, time=1)
        assert obj.calls[-1] == (len(raw)-8, 8) and not one.pixels.flags.writeable
        assert one.ref.fields == (1, 1) and one.ref.token == token and one.ref.revision == 4
        assert one.timestamp_ns == 125_000_000 and one.probe(1, 1) == 13
        assert np.allclose(one.geometry.to_world((1, 1, 0)), (11, 11, 3))
        assert info.frame(0).probe(0, 1) == 5 and info.frame(0).timestamp_ns == 0
        rejects(lambda: read_nifti(source, token), "limit")
        rejects(lambda: open_nifti(SourceSet({"v": raw[:-1]}), token), "truncated")
        rejects(lambda: open_nifti(SourceSet({"v": gzip.compress(raw)}), token), "nifti.compressed")
        rejects(lambda: info.frame(0, cancel=cancel), "cancelled")
        rejects(lambda: info.frame(1, time=-1), "volume.time")
        rejects(lambda: info.frame(2), "nifti.layer")
        rejects(lambda: info.frame(False), "nifti.layer")
        blocked = open_nifti(SourceSet({"v": header(v1, order, True)}), token)
        assert not blocked.frame(1).geometry.calibrated

# 稀疏读取跨越 32 位字节偏移，未分配整卷。
raw = bytearray(header(False))
pack_into("<8q", raw, 16, 3, 2, 2, 700_000_001, 1, 1, 1, 1)
sparse = Tracked(bytes(raw), 544+8*700_000_001)
bounds = Limits(max_bytes=sparse.size, max_frames=700_000_001, decoded_bytes=8)
info = open_nifti(SourceSet({"v": sparse}, limits=bounds), token)
last = info.frame(700_000_000)
assert last.probe(0, 0) == 13 and last.ref.fields == (700_000_000,) and last.timestamp_ns is None
assert sparse.calls == [(0, 4), (4, 540), (sparse.size-8, 8)]
rejects(lambda: info.frame(0, time=1), "volume.time")
print("通过：单层访问原始数据、时相、几何、取消、四字节以上偏移与容量分离。")
