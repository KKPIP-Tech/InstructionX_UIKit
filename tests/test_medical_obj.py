# -*- coding: utf-8 -*-
"""OBJ 贴图与法向接缝保留源拓扑。"""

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
from InstructionX_UIKit.medical import SourceSet, SourceToken, read_mesh, MedicalError
from InstructionX_UIKit.medical._surface_geometry import SurfaceIndex, fingerprint
from InstructionX_UIKit.medical._render.mesh_geometry import DrawPart
from PySide6.QtCore import QPointF


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

token = SourceToken("viewer", 7)
data = b"""v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
vt 0 1
vt 0 0
vt 1 0
vt 1 1
vn 0 0 1
vn 0 1 0
usemtl A
f 1/2/1 2/3/1 3/4/1
usemtl B
f -4/2/2 -2/4/2 -1/1/2
"""


def read(raw):
    return read_mesh(SourceSet({"model":raw}), token, partition="p")


m = read(data)
assert tuple(m.source_vertices) == (0, 1, 2, 0, 2, 3) and not m.source_vertices.flags.writeable
assert tuple(m.uv[2]) == (1., 1.) and tuple(m.uv[5]) == (0., 1.)
assert tuple(m.normals[3]) == (0., 1., 0.) and tuple(m.normals[0]) == (0., 0., 1.)
a = dict(partition="p", face=0, barycentric=(0.,1.,0.))
b = dict(partition="p", face=1, barycentric=(0.,0.,1.))
path = SurfaceIndex(m).path(a,b)
assert np.allclose(path[[0,-1]], ((1,0,0), (0,1,0)))
assert np.isclose(np.linalg.norm(np.diff(path, axis=0),axis=1).sum(), 2.)
assert np.isclose(np.linalg.norm(path[0]-path[-1]), np.sqrt(2))
split = replace(m, source_vertices=np.arange(6))
assert fingerprint(split) != fingerprint(m)
rejects(lambda: SurfaceIndex(split).path(a,b), "surface.disconnected")
try:
    replace(m, source_vertices=np.zeros(6, int))
except ValueError as exc:
    assert str(exc) == "mesh.source_vertices"
else:
    raise AssertionError("不同坐标不应视为同一点")
hit = DrawPart(m, np.eye(4), np.eye(4)).hit(QPointF(60,20), 100,100)
assert hit["source_face_vertices"] == (0,2,3)
assert np.allclose(hit["normal"], (0,1,0)) and np.allclose(hit["uv"], (.2,.6))
degraded = read(data.replace(b"-4/2/2", b"-4"))
assert degraded.uv is None and degraded.normals is None
assert degraded.materials["incomplete_uv"] and degraded.materials["incomplete_normals"]
rejects(lambda: read(data.replace(b"2/3/1", b"2/6/1")), "mesh.index")
rejects(lambda: read(data.replace(b"vn 0 0 1", b"vn nan 0 1")), "mesh.normal")
part = read(data.replace(b"usemtl B", b"f 1/2/1 1/2/1 3/4/1\nusemtl B"))
assert part.materials["groups"] == ((0,"A"), (1,"B"))
print("通过 OBJ 角点属性、法向接缝、源编号、独立面、坏面与缺失属性")
