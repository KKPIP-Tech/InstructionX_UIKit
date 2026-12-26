# -*- coding: utf-8 -*-
"""网格空间分块、表面重心与剖切。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from PySide6.QtCore import QPointF, QRectF
import numpy as np
from InstructionX_UIKit.medical import DocumentRef, Mesh, SourceToken
from InstructionX_UIKit.medical._render.mesh_geometry import (
    FaceIndex, DrawPart, MeshScene, section_lines, source_point,
)

ref = DocumentRef(SourceToken("geometry", 1), "mesh")
x, y = np.meshgrid(np.linspace(-1, 1, 202), np.linspace(-1, 1, 203))
pts = np.column_stack((x.ravel(), y.ravel(), np.zeros(x.size)))
ids = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
f = np.concatenate((np.column_stack((ids, ids+1, ids+202)),
                    np.column_stack((ids+202, ids+1, ids+203))))
m = Mesh(ref, pts, f, partition="a")
tree = FaceIndex(m)
for i in (0, 1, 5, 128, 2300, 15834, 65534, len(f)-1):
    p = source_point(m, i, (.2, .3, .5))
    d, face, weights = tree.pick(p-(0, 0, 1), np.array([0., 0., 1.]))
    assert face == i and np.isclose(d, 1.) and np.allclose(weights, (.2, .3, .5))
part = DrawPart(m, np.eye(4), np.eye(4))
scene = MeshScene((part,), QRectF(0, 0, 256, 128), (256, 128))
p = source_point(m, 3401, (.4, .2, .4))
pos = scene.project("a", p)
hit = part.hit(pos, 256, 128, tree)
assert np.allclose(hit["local"], p) and hit["face"] == 3401 and hit["vertex"] is None
part.state = "pending"
assert part.hit(pos, 256, 128, tree) is None
part.state = "ready"
part.style = "points"
hit = part.hit(QPointF(0, 128), 256, 128, tree)
assert hit["face"] is None and hit["vertex"] == 0
part.style = "solid"
part.clip = (1., 0., 0., -.95)
assert not part.hit(QPointF(128, 64), 256, 128, tree)
lines = section_lines(m, (1., 0., 0., 0.))
assert len(lines) == 404 and np.allclose(lines[..., 0], 0.)
assert np.isclose(np.linalg.norm(lines[:, 1]-lines[:, 0], axis=1).sum(), 2.)
print("通过",len(f),"面网格的射线、分区状态、点云和截面")
