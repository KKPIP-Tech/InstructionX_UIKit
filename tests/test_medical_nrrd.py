# -*- coding: utf-8 -*-
"""NRRD 内嵌、分离载荷、非空间轴、标签与方向完整性。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


import gzip
import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, MedicalError, SourceSet, SourceToken, read_nrrd,
)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)


def load(*, split=False, zipped=False, endian="little", stacked=False, remove=False,
         dirs="(0,2,0) (1, 0, 0) (0,0,3)", unit="mm", path="v.raw", trim=0, **opts):
    a = np.zeros((4, 3, 2), dtype=("<" if endian == "little" else ">")+"i2")
    a[1, 2, 1] = 7
    if stacked:
        a = np.stack((a, a+4), axis=-1).astype(a.dtype)
    h = [
        "NRRD0005", "# test", "type: short", "dimension: "+str(a.ndim),
        "space: left-posterior-superior", "sizes: "+" ".join(map(str, a.shape[::-1])),
        "space directions: "+("none " if stacked else "")+dirs,
        f'space units: "{unit}" "{unit}" "{unit}"',
        "kinds: "+("list " if stacked else "")+"domain domain domain",
        "endian: "+endian, "encoding: "+("gzip" if zipped else "raw"),
        "space origin: (10,20,30)", "custom:=private",
    ]
    if split:
        h.append("data file: "+path)
    head = ("\r\n".join(h)+"\r\n\r\n").encode()
    data = a.tobytes()
    if zipped:
        data = gzip.compress(data)
    data = data[:len(data)-trim]
    source = {"folder/head": head if split else head+data}
    if split and not remove:
        source["folder/v.raw"] = data
    return read_nrrd(SourceSet(source, limits=opts.pop("limits", None)), SourceToken("view", 1), **opts)


for split in (False, True):
    for zipped in (False, True):
        for endian in ("little", "big"):
            v = load(split=split, zipped=zipped, endian=endian)
            assert v.dimensions["detached"] == split and v.geometry.space == "LPS"
            assert tuple(v.geometry.to_world((1, 2, 1))) == (12., 22., 33.)
            assert v.voxels[1, 2, 1] == 7 and v.voxels.sum() == 7
            assert not v.voxels.flags.writeable and v.voxels.dtype == np.int16
            layer = load(split=split, zipped=zipped, endian=endian, stacked=True)
            assert layer.voxels.shape == (2, 4, 3, 2) and layer.voxels[1, 1, 2, 1] == 11
            assert layer.dimensions["axis"] == "list"
assert tuple(load(unit="cm").geometry.to_world((1, 2, 1))) == (120., 220., 330.)
assert not load(unit="").geometry.calibrated
assert not load(dirs="none none none").geometry.calibrated
rejects(lambda: load(split=True, remove=True), "missing_part")
rejects(lambda: load(split=True, path="../v.raw"), "resource_path")
rejects(lambda: load(trim=2), "truncated")
rejects(lambda: load(zipped=True, trim=3), "truncated")
rejects(lambda: load(limits=Limits(decoded_bytes=47)), "limit")
rejects(lambda: load(stacked=True, limits=Limits(max_frames=7)), "limit")
rejects(lambda: load(dirs="(0,1,0) (0,1,0) (0,0,1)"), "volume.transform")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: load(cancel=cancel), "cancelled")
print("通过：内嵌和分离科研体、方向与原点、标签存储、非空间轴和边界")
