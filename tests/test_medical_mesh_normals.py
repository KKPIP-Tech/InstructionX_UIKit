# -*- coding: utf-8 -*-
"""分区网格的面积法向与显式法向保持原顶点映射。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
import numpy as np
from InstructionX_UIKit import medical as m
from InstructionX_UIKit.medical._render.mesh_device import vertices


def reference(mesh):
    """按面和顶点顺序分别累加面积法向，利用多维索引独立对照。"""
    result = np.zeros((len(mesh.vertices), 3))
    for start in range(0, len(mesh.faces), 65536):
        faces = mesh.faces[start:start+65536]
        a, b, c = np.moveaxis(mesh.vertices[faces], 1, 0)
        cross = np.cross(b-a, c-a)
        for corner in range(3):
            np.add.at(result, faces[:, corner], cross)
    length = np.linalg.norm(result, axis=1, keepdims=True)
    return np.divide(result, length, out=result, where=length != 0).astype(np.float32)


ref = m.DocumentRef(m.SourceToken("model", 2), "one")
rng = np.random.default_rng(8310)
points = rng.normal(size=(311, 3))
for dtype, count in ((np.uint16, 65536), (np.int32, 65537), (np.uint64, 131091), (np.int64, 7)):
    faces = rng.integers(0, 310, size=(count, 3), dtype=dtype)
    faces[:3] = ((0, 0, 0), (1, 2, 3), (3, 2, 1))
    mesh = m.Mesh(ref, points, faces, uv=points[:, :2], colors=rng.uniform(size=(311, 4)))
    result = vertices(mesh)
    assert result.shape == (311, 12) and result.dtype == np.float32
    np.testing.assert_array_equal(result[:, :3], np.float32(mesh.vertices))
    np.testing.assert_array_equal(result[:, 3:6], reference(mesh))
    assert not result[-1, 3:6].any()
    np.testing.assert_array_equal(result[:, 6:10], mesh.colors.astype(np.float32))
    np.testing.assert_array_equal(result[:, 10:], mesh.uv.astype(np.float32))
    supplied = replace(mesh, normals=points[::-1])
    np.testing.assert_array_equal(vertices(supplied)[:, 3:6], supplied.normals.astype(np.float32))
for f in (None, np.zeros((0, 3), np.uint32), [[1, 2, 3], [1, 3, 2]]):
    mesh = m.Mesh(ref, points, f)
    np.testing.assert_array_equal(vertices(mesh)[:, 3:6], 0.)
print("通过 缺省法向分批累加、共顶点、反向重合面、未引用点、点云、材质坐标与原始法向")
