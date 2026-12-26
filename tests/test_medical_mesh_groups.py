# -*- coding: utf-8 -*-
"""两级包围盒筛选保留叶块顺序、精确重心与裁剪。"""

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
from InstructionX_UIKit.medical._render.mesh_geometry import FaceIndex, _intersect

token = SourceToken("mesh", 1)
random = np.random.default_rng(7432)
checked = 0
for width, height in ((2, 2), (37, 33), (259, 163)):
    x, y = np.meshgrid(np.linspace(-1., 1., width), np.linspace(-1., 1., height))
    points = np.column_stack((x.ravel(), y.ravel(), (.07*np.sin(9*x)*np.cos(4*y)).ravel()))
    ids = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    faces = np.concatenate((np.column_stack((ids, ids+1, ids+width)),
                            np.column_stack((ids+width, ids+1, ids+width+1))))
    # 重合三角形保留排序后的首个面，最后一组大小不一定为整块。
    faces = np.vstack([faces, faces[0], faces[0]])
    mesh = Mesh(DocumentRef(token, str(width)), points, faces, partition="a")
    index = FaceIndex(mesh)
    assert bool(index._groups is not None) == (width == 259)
    rays = [(np.array([v, 0., -1.]), np.array([0., 0., 1.])) for v in (-1., -.001, 0., 1., 2.)]
    for point in points[::1+len(points)//20]:
        rays.append((point-(0., 0., 1.), np.array([1.e-17, 0., 1.])))
    for _ in range(90):
        start = random.uniform(-1.3, 1.3, 3)
        rays.append((start, random.uniform(-1., 1., 3)))
    for start, direction in rays:
        flat = np.flatnonzero(_intersect(index.lo-1.e-9, index.hi+1.e-9, start, direction))
        assert np.array_equal(index._candidates(start, direction), flat)
        for clip in (None, (.15, -.8, -.2, -.24)):
            actual = index.pick(start, direction, clip)
            saved, index._groups = index._groups, None
            expected = index.pick(start, direction, clip)
            index._groups = saved
            assert actual == expected
            checked += 1

# 所有盒子互相重叠时，回退到逐块筛选。等深命中不能被粗索引重新排序。
f = np.repeat([[0, 1, 2]], 16385, axis=0)
index = FaceIndex(Mesh(DocumentRef(token, "tie"), [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]],
                       f, partition="tie"))
hit = index.pick(np.array([.25, .5, -2.]), np.array([0., 0., 1.]))
assert hit == (2., 0, (.25, .25, .5)), hit
print("通过", checked, "次分组与平铺射线拾取对照，覆盖边界、裁剪、相同深度、平行与未命中")
