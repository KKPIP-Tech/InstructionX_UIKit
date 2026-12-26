# -*- coding: utf-8 -*-
"""用独立交错位序检查大网格的拾取索引。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from InstructionX_UIKit.medical import DocumentRef, Mesh, SourceToken
from InstructionX_UIKit.medical._render.mesh_geometry import FaceIndex, corners
from itertools import product


def morton(mesh):
    """独立逐位交错，保持同码面原顺序并核对每个叶块的包围盒。"""
    v, f = mesh.vertices, mesh.faces
    low, high = v.min(axis=0), v.max(axis=0)
    assert np.array_equal(corners(mesh), list(product(*zip(low, high))))
    scale = 1023/np.maximum(np.ptp(v, axis=0), 1.e-12)
    centers = ((v[f].mean(axis=1)-low)*scale).astype(np.uint32)
    values = np.zeros(len(f), dtype=np.uint32)
    for i in range(10):
        for axis in range(3):
            values |= ((centers[:, axis] >> i) & 1) << (3*i+axis)
    expected = np.argsort(values, kind="stable")
    index = FaceIndex(mesh)
    assert np.array_equal(index.order, expected)
    for i, start in enumerate(range(0, len(f), index.stride)):
        points = v[f[expected[start:start+index.stride]]].reshape(-1, 3)
        assert np.array_equal(index.lo[i], points.min(axis=0))
        assert np.array_equal(index.hi[i], points.max(axis=0))


ref = DocumentRef(SourceToken("grid", 1), "scan")
rng = np.random.default_rng(149)
for dtype, size in ((np.uint8, 7), (np.int16, 128), (np.uint16, 129),
                    (np.uint32, 65536), (np.uint64, 65539), (np.int64, 131081)):
    points = rng.normal(size=(min(size, np.iinfo(dtype).max), 3))
    points[::4, 1] = 0.
    if dtype == np.uint64:
        points[:, 2] = 42.
    faces = rng.integers(0, len(points), (size, 3), dtype=dtype)
    faces[-3:] = faces[:3]
    mesh = Mesh(ref, points, faces)
    morton(mesh)
    assert np.array_equal(points, mesh.vertices) and np.array_equal(faces, mesh.faces)

morton(Mesh(ref, [[1., 2., 3.]], [[0, 0, 0]]))
print("网格包围盒、无符号索引、重复面与跨批稳定拾取顺序一致")
