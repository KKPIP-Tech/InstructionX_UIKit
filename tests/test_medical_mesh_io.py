# -*- coding: utf-8 -*-
"""多种网格表示的结构、顶点颜色与私有扩展。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from struct import pack
import numpy as np

from InstructionX_UIKit.medical import (
    Adapter, Manifest, MedicalError, Probe, Registry, SourceToken, SourceSet, read_mesh,
)

token = SourceToken("test", 1)

def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)



def parse(raw, **kwargs):
    return read_mesh(SourceSet({"geometry": raw}), token, **kwargs)


triangle = np.array([[0, 0, 0], [3, 0, 0], [0, 4, 0]], np.float32)
binary = b"solid".ljust(80, b" ")+pack("<I12fH", 1, 0, 0, 1, *triangle.flat, 0)
ascii_stl = b"solid\nfacet normal 0 0 1\nouter loop\n"
ascii_stl += b"".join(b"vertex %d %d %d\n" % tuple(x) for x in triangle)
ascii_stl += b"endloop\nendfacet\nendsolid\n"
obj = b"v 0 0 0\nv 3 0 0\nv 0 4 0\nf -3 -2 -1\n"
header = (b"ply\nformat %s 1.0\nelement vertex 3\nproperty uchar blue\nproperty float y\n"
          b"property float x\nproperty uchar red\nproperty float z\nproperty uchar green\n"
          b"element face %d\nproperty list uchar int vertex_indices\nend_header\n")
rows = [(0, 0, 0, 255, 0, 0), (0, 0, 3, 0, 0, 255), (255, 4, 0, 0, 0, 0)]
xyz = b"".join(b"%d %d %d %d %d %d\n" % p for p in rows)
ply = header % (b"ascii", 1)+xyz+b"3 0 1 2\n"
files = [binary, ascii_stl, obj, ply]
for mode, endian in ((b"binary_little_endian", "<"), (b"binary_big_endian", ">")):
    files.append(header % (mode, 1) + b"".join(pack(endian+"BffBfB", *row) for row in rows)
                 + pack(endian+"B3i", 3, 0, 1, 2))
for payload in files:
    surface = parse(payload)
    assert not surface.unit and not surface.calibration and len(surface.faces) == 1
    v = surface.vertices[surface.faces[0]]
    assert np.array_equal(v, triangle)
    assert np.linalg.norm(v[2]-v[1]) == 5.
    if surface.ref.parser == "PLY":
        assert np.array_equal(surface.colors, np.eye(3))
cloud = parse(header % (b"ascii", 0)+xyz)
assert cloud.faces is None and cloud.colors.shape == (3, 3)
rejects(lambda: parse(ply[:-2]+b"4\n"), "mesh.index")
rejects(lambda: parse(binary[:-12], format="stl"), "mesh.truncated")
bad = parse(obj+b"f 1 1 3\n")
assert bad.materials["degenerate"] == (1,) and len(bad.faces) == 1
tex = parse(obj.split(b"f ")[0]+b"vt 0 0\nvt 1 0\nvt 0 1\nf 1/3 2/1 3/2\n")
assert np.allclose(tex.uv, [[0, 1], [0, 0], [1, 0]])
print("通过 STL、两端序 PLY、点云、乱序颜色、OBJ、截断与坏面")


class Private(Adapter):
    def read(self, source, selection, cancel):
        wire = source.read(cancel=cancel)
        return read_mesh(SourceSet({"part": wire[4:]}), token, partition="a", unit="mm",
                         calibration="scale", scale=2., cancel=cancel)


registry = Registry()
manifest = Manifest("shape", "1", "block", ("1",), "mesh", ("read",),
                    proof="local", license_ref="local")
probe = lambda data, _: Probe(95, chr(data[3])) if data.startswith(b"MES") else Probe(0)
registry.install(manifest, probe, Private, approved=True)
with registry.open(SourceSet({"frame": b"MES1"+binary})) as session:
    mesh = session.read()
    assert np.array_equal(mesh.vertices, parse(binary).vertices)
    assert mesh.unit == "mm" and mesh.scale == 2.
rejects(lambda: registry.open(SourceSet({"frame": b"MES2"+binary})), "unsupported_version")
registry.disable("shape")
assert parse(binary).faces.size == 3
print("通过 模拟口扫适配器、版次协商和共享网格模型")
