# -*- coding: utf-8 -*-
"""按授权边界查找 MTL 和纹理。"""

import os
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")


from dataclasses import replace
from struct import pack
from zlib import compress, crc32
import numpy as np

from InstructionX_UIKit.medical import (
    CancelToken, Limits, SourceSet, SourceToken, MedicalError, read_mesh,
)


def rejects(fn, code):
    try:
        fn()
    except MedicalError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(code)

def chunk(name, payload):
    return pack(">I", len(payload)) + name + payload + pack(">I", crc32(name+payload))


def png():
    head = pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)
    data = (b"\0"+bytes((255,0,0))*4+bytes((0,255,0))*4)*4
    data += (b"\0"+bytes((0,0,255))*4+bytes((255,255,0))*4)*4
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", head)+chunk(b"IDAT", compress(data))+chunk(b"IEND", b""))


obj = b"""mtllib ./res/color.mtl
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
vt 1 1
vt 0 1
vt 0 0
vt 1 0
vn 0 0 1
usemtl coat
f 1/3/1 2/4/1 3/1/1
f 1/3/1 3/1/1 4/2/1
"""
mtl = b"newmtl coat\nKd 1 1 1\nd 1\nmap_Kd pic.png\n"
token = SourceToken("model", 3)
key = "doc/square.obj"
library = "doc/res/color.mtl"
raster = "doc/res/pic.png"


def bundle(source=obj, data=mtl, texture=None, **kwargs):
    return SourceSet({key:source, library:data, raster:png() if texture is None else texture}, **kwargs)


def parse(source, **kwargs):
    return read_mesh(source, token, partition="p", materials=True, **kwargs)

from InstructionX_UIKit.medical._mesh_feed import MeshFeed, storage


class Recording(SourceSet):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = []

    def read(self, name=None, **kwargs):
        self.calls.append(name or self.primary)
        return super().read(name, **kwargs)


source = Recording({key:obj, library:mtl, raster:png()})
bare = read_mesh(source, token)
assert source.calls == [key] and "appearance" not in bare.materials
mesh = parse(source)
assert source.calls == [key,key,library,raster]
spans, paints, maps = mesh.materials["appearance"]
assert spans == ((0,2,0),) and paints == (((1.,1.,1.,1.),0),)
assert maps[0][:2] == (8,8) and maps[0][2][:4] == bytes((255,0,0,255))
assert not mesh.materials["issues"]
assert storage(mesh) == storage(bare)+256
rejects(lambda: MeshFeed(max_bytes=storage(mesh)-1, max_parts=2).reset([mesh]), "mesh.limit")
for bad in (b"../secret", b"/tmp/pic.png", b"C:/private", b"//share/xyz",
            b"https://example.invalid/pic", b"data:image/png;base64,AA", b"..\\pic.png"):
    source = Recording({key:obj, library:mtl.replace(b"pic.png", bad)})
    shape = parse(source)
    assert shape.materials["issues"] == ("blocked",)
    assert not shape.materials["appearance"] and np.array_equal(shape.faces, bare.faces)
    assert source.calls == [key, library]
    source = Recording({key:obj.replace(b"./res/color.mtl", bad)})
    assert "blocked" in parse(source).materials["issues"] and source.calls == [key]
for source, issue in [(SourceSet({key:obj}), "library"), (SourceSet({key:obj,library:mtl}), "texture"),
                      (bundle(texture=b"<svg/>"), "texture"), (bundle(data=b"newmtl absent\n"), "material"),
                      (bundle(data=mtl.replace(b"pic.png", b"-s 2 pic.png")), "map_options"),
                      (bundle(data=mtl.replace(b"1 1 1", b"2 0 0")), "coefficient"),
                      (bundle(source=obj.replace(b"1/3/1", b"1")), "uv")]:
    fallback = parse(source)
    assert issue in fallback.materials["issues"] and not fallback.materials["appearance"]
    assert fallback.faces.shape == (2,3)
two = obj.replace(b"\nf 1/3/1 3", b"\nusemtl second\nf 1/3/1 3")
second = parse(bundle(two, mtl+b"newmtl second\nKd 1 .5 0\nTr .25\nmap_Kd pic.png\n"))
spans, paints, maps = second.materials["appearance"]
assert spans == ((0,1,0),(1,1,1)) and len(maps)==1
assert paints[1] == ((1.,.5,0.,.75),0)
rejects(lambda: replace(mesh, materials=dict(appearance=(((1,1,0),),paints,maps))), "mesh.materials")
rejects(lambda: replace(mesh, materials=dict(appearance=(spans,paints,((1,2,b"no"),)))), "mesh.materials")
rejects(lambda: parse(bundle(limits=Limits(decoded_bytes=storage(mesh)-1))), "limit")
cancel = CancelToken()
cancel.cancel()
rejects(lambda: parse(bundle(),cancel=cancel), "cancelled")
print("通过 可选本地 MTL、四区位图、分面材质、贴图去重、缺失降级和越界阻断")
