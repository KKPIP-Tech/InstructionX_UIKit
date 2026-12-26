# -*- coding: utf-8 -*-
"""验证三维局部锚点、角度和有界沿面搜索。"""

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

from InstructionX_UIKit.medical import Mesh, SourceToken, DocumentRef, MedicalError, CancelToken
from InstructionX_UIKit.medical._surface_geometry import SurfaceIndex, angle, fingerprint, position, section

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

ref = DocumentRef(SourceToken("triangles", 0), "mesh")
vertices = [[0, 0, 0], [3, 0, 0], [0, 4, 0], [3, 4, 0], [3, 0, 0], [3, 4, 0], [4, 2, 0]]
mesh = Mesh(ref, vertices, [[0, 1, 2], [1, 2, 3], [4, 5, 6], [0, 0, 4]])
graph = SurfaceIndex(mesh)


def point(face, a, b, c):
    return {"partition":"", "face":face, "barycentric":(a, b, c)}


p, q = point(0, 0., 1., 0.), point(0, 0., 0., 1.)
path = graph.path(p, q)
assert not path.flags.writeable and np.linalg.norm(path[-1]-path[0]) == 5.
assert angle([path[0], vertices[0], path[1]]) == 90.
rejects(lambda: angle([path[0]]*3), "surface.zero")
assert np.allclose(position(mesh, point(0, .25, .25, .5)), (.75, 2., 0.))
rejects(lambda: position(mesh, point(-1, 0., 0., 1.)), "mesh.face")
rejects(lambda: position(mesh, point(3, 0., 0., 1.)), "mesh.degenerate")
rejects(lambda: position(mesh, point(1, .5, .5, .5)), "mesh.barycentric")
rejects(lambda: position(mesh, dict(partition="", vertex=7)), "surface.anchor")
rejects(lambda: graph.path(q, point(2, 1., 0., 0.)), "surface.disconnected")
cloud = replace(mesh, faces=None)
assert np.array_equal(position(cloud, dict(partition="", vertex=5)), vertices[5])
rejects(lambda: SurfaceIndex(cloud), "surface.faces")
rejects(lambda: SurfaceIndex(mesh, max_bytes=1), "surface.limit")
t = CancelToken()
t.cancel()
rejects(lambda: SurfaceIndex(mesh, cancel=t), "cancelled")
rejects(lambda: graph.path(q, p, cancel=t), "cancelled")
path = graph.path(point(0, 1., 0., 0.), point(1, 0., 0., 1.))
assert np.linalg.norm(np.diff(path, axis=0), axis=1).sum() == 7.
assert fingerprint(mesh) != fingerprint(replace(mesh, faces=mesh.faces[::-1]))
assert fingerprint(mesh) == fingerprint(replace(mesh, faces=mesh.faces.astype("u4")))
a = section(mesh, ((1., 0., 0.), (1., 1., 0.), (1., 1., 1.)))
assert a.shape == (2, 2, 3) and np.allclose(a[:, :, 0], 1.)
rejects(lambda: section(mesh, (vertices[1],)*3), "surface.plane")
print("通过 网格边路径、三维角度、相交剖面、重排、退化和断开表面")
