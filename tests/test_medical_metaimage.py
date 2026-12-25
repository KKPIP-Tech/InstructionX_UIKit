# -*- coding: utf-8 -*-
"""MetaImage 双入口、原始字节序、旋转、负偏移和授权边界。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import zlib

import numpy as np

from InstructionX_UIKit.medical import (
    Limits, MedicalError, SourceSet, SourceToken, read_metaimage,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


class Probe:
    def __init__(self, value):
        self.value, self.size, self.calls = value, len(value), 0

    def read_at(self, offset, length):
        self.calls += 1
        return self.value[offset:offset+length]


def load(split=False, big=False, compressed=False, *, raw=None, dims="2 3 4", path="part.raw",
         offset=0, mat=True, **options):
    data = np.zeros((4, 3, 2), (">" if big else "<")+"u2")
    data[1, 2, 1] = 258
    payload = zlib.compress(data.tobytes()) if compressed else data.tobytes()
    h = ["ObjectType = Image", "NDims = 3", "BinaryData = True",
         f"ElementByteOrderMSB = {big}", f"CompressedData = {compressed}",
         "Position = 10 20 30", "ElementSpacing = .5 2 3", f"DimSize = {dims}",
         "ElementType = MET_USHORT", f"HeaderSize = {offset}"]
    if mat:
        h.append("TransformMatrix = 0 1 0 -1 0 0 0 0 1")
    if compressed:
        h.append("CompressedDataSize = "+str(len(payload)))
    h.append("ElementDataFile = "+(path if split else "LOCAL"))
    head = ("\r\n".join(h)+"\r\n").encode()
    data = raw if raw is not None else b"!"*abs(offset)+payload
    items = {"x/i": head if split else head+data}
    if split:
        items["x/part.raw"] = data
    return read_metaimage(SourceSet(items, limits=options.pop("limits", None)), SourceToken("z", 1), **options)


for detached in (False, True):
    for big in (False, True):
        for compressed in (False, True):
            for skip in (0, 5):
                v = load(detached, big, compressed, offset=skip)
                assert v.voxels[1, 2, 1] == v.voxels.sum() == 258 and v.voxels.nbytes == 48
                assert tuple(v.geometry.to_world((1, 2, 1))) == (6., 20.5, 33.)
                assert v.dimensions["msb"] == big and v.dimensions["detached"] == detached
                assert not v.voxels.flags.writeable
assert load(True, offset=-1).voxels.sum() == 258
assert not load(mat=False).geometry.calibrated
assert not load(unit_mm=None).geometry.calibrated
assert tuple(load(unit_mm=10.).geometry.to_world((1, 2, 1))) == (60., 205., 330.)
probe = Probe(bytes(46))
rejects(lambda: load(True, raw=probe), "truncated")
rejects(lambda: load(True, raw=probe, path="../part.raw"), "resource_path")
rejects(lambda: load(True, raw=probe, path="D:\\part.raw"), "resource_path")
rejects(lambda: load(True, raw=probe, dims="1000000 1000000 1000000"), "limit")
rejects(lambda: load(True, raw=probe, limits=Limits(decoded_bytes=47)), "limit")
assert not probe.calls
rejects(lambda: load(True, raw=bytes(49)), "volume.trailing")
rejects(lambda: load(True, raw=bytes(12), compressed=True), "metaimage.compressed_size")
print("通过：内嵌和独立体数据、两种端序、起始位置、压缩、非对称方向、未授权与短读")
