# -*- coding: utf-8 -*-
"""按内容读取 STL、PLY 与 OBJ。无标尺来源时单位保持未知，绝不自动访问外部材质。"""

from dataclasses import replace
from io import BytesIO
from math import isfinite
from struct import unpack_from

import numpy as np

from .documents import Mesh
from .models import DocumentRef
from .source import CancelToken, MedicalError


def _capacity(limits, count, itemsize=64):
    if count < 0 or count*itemsize > limits.decoded_bytes:
        raise MedicalError("limit")


def _finish(ref, options, vertices, faces, *, normals=None, colors=None, uv=None, materials=None):
    meta = dict(materials or {})
    v = np.asarray(vertices, dtype=float)
    if not len(v) or v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all():
        raise MedicalError("mesh.vertices")
    f = None
    if faces is not None and len(faces):
        f = np.asarray(faces, dtype=np.int64)
        if f.ndim != 2 or f.shape[1] != 3:
            raise MedicalError("mesh.faces")
        invalid = np.flatnonzero(((f < 0) | (f >= len(v))).any(axis=1))
        if len(invalid):
            raise MedicalError("mesh.index", "read", candidates=tuple(map(int, invalid[:64])))
        valid = np.empty(len(f), bool)
        for start in range(0, len(f), 65536):
            part = slice(start, start+65536)
            a, b, c = np.moveaxis(v[f[part]], 1, 0)
            normal = np.cross(b-a, c-a)
            valid[part] = np.isfinite(normal).all(axis=1) & (normal != 0).any(axis=1)
        if not valid.all():
            rejected = np.flatnonzero(~valid)
            meta["degenerate"] = tuple(map(int, rejected[:1024]))
            meta["rejected_faces"] = len(rejected)
            if not valid.any():
                raise MedicalError("mesh.degenerate", candidates=meta["degenerate"])
            if meta.get("groups"):
                kept = np.concatenate(([0], np.cumsum(valid)))
                meta["groups"] = [(int(kept[start]), label) for start, label in meta["groups"]]
            f = f[valid]
    return Mesh(ref, v, f, **options, colors=colors, normals=normals, uv=uv, materials=meta)


def _stl(data, limits, cancel, ref, options):
    count = unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if count and len(data) == 84+50*count:
        _capacity(limits, count, 168)
        dtype = np.dtype([("normal", "<3f"), ("vertices", "<9f"), ("attribute", "<u2")])
        raw = np.frombuffer(data, dtype=dtype, offset=84)
        vertices = raw["vertices"].reshape(-1, 3)
        if not np.isfinite(raw["normal"]).all():
            raise MedicalError("mesh.normal")
    else:
        if not data.lstrip().lower().startswith(b"solid") or b"\x00" in data:
            raise MedicalError("mesh.truncated")
        stream = iter(BytesIO(data))

        def tokens():
            for line in stream:
                if len(line) > 65536:
                    raise MedicalError("limit")
                if line.strip():
                    return line.lower().split()
            return []
        tokens()
        vertices = []
        while True:
            cancel.check()
            row = tokens()
            if row[:1] == [b"endsolid"]:
                if tokens():
                    raise MedicalError("mesh.trailing")
                break
            if len(row) != 5 or row[:2] != [b"facet", b"normal"]:
                raise MedicalError("mesh.facet")
            if not all(isfinite(float(v)) for v in row[2:]) or tokens() != [b"outer", b"loop"]:
                raise MedicalError("mesh.facet")
            for _ in range(3):
                row = tokens()
                if len(row) != 4 or row[0] != b"vertex":
                    raise MedicalError("mesh.vertex")
                vertices.append(tuple(map(float, row[1:])))
            _capacity(limits, len(vertices), 128)
            if tokens() != [b"endloop"] or tokens() != [b"endfacet"]:
                raise MedicalError("mesh.facet")
    if not len(vertices):
        raise MedicalError("mesh.empty")
    cancel.check()
    points, indices = np.unique(np.asarray(vertices), axis=0, return_inverse=True)
    return _finish(ref, options, points, indices.reshape(-1, 3))


_TYPES = dict(char="i1", int8="i1", uchar="u1", uint8="u1", short="i2", int16="i2",
              ushort="u2", uint16="u2", int="i4", int32="i4", uint="u4", uint32="u4",
              float="f4", float32="f4", double="f8", float64="f8")


def _triangulate(indices, target):
    if len(indices) < 3 or len(indices) > 4096:
        raise MedicalError("mesh.face_size")
    for i in range(1, len(indices)-1):
        target.append((indices[0], indices[i], indices[i+1]))


def _vertex_attributes(vertex):
    """按列的原始类型独立归一化颜色。缺失一部分分量时不猜通道。"""
    def columns(keys, error):
        count = sum(k in vertex.dtype.names for k in keys)
        if count == 0:
            return None
        if count != len(keys):
            raise MedicalError(error)
        values = []
        for k in keys:
            column = vertex[k]
            if error == "mesh.color" and column.dtype.kind in "iu":
                column = column.astype(float)/np.iinfo(column.dtype).max
            if not np.isfinite(column).all() or (error == "mesh.color" and
                                                  np.any((column < 0) | (column > 1))):
                raise MedicalError(error)
            values.append(column)
        return np.column_stack(values)

    names = vertex.dtype.names
    colors = ("red", "green", "blue")
    if "alpha" in names:
        colors += ("alpha",)
    return dict(vertices=columns(("x", "y", "z"), "mesh.vertices"),
                colors=columns(colors, "mesh.color"),
                normals=columns(("nx", "ny", "nz"), "mesh.normal"),
                uv=columns(("u", "v"), "mesh.uv"))


def _ply(data, limits, cancel, ref, options):
    stream = BytesIO(data)
    if stream.readline(256).strip() != b"ply":
        raise MedicalError("mesh.header")
    form = stream.readline(256).decode("ascii").strip().split()
    if len(form) != 3 or form[0] != "format" or form[2] != "1.0":
        raise MedicalError("mesh.ply_version")
    order = {"ascii": "=", "binary_little_endian": "<", "binary_big_endian": ">"}.get(form[1])
    if not order:
        raise MedicalError("mesh.encoding")
    elements = {}
    fields = None
    while stream.tell() < 65536:
        row = stream.readline(4096).decode("ascii").strip().split()
        if not row:
            raise MedicalError("mesh.header")
        if row[0] in ("comment", "obj_info"):
            continue
        if row == ["end_header"]:
            break
        if row[0] == "element" and len(row) == 3:
            name, n = row[1], int(row[2])
            if name not in ("vertex", "face") or name in elements:
                raise MedicalError("mesh.element")
            _capacity(limits, n)
            fields = {}
            elements[name] = n, fields
        elif row[0] == "property" and fields is not None:
            if len(fields) >= 64 or row[-1] in fields:
                raise MedicalError("mesh.properties")
            if len(row) == 3 and row[1] in _TYPES:
                fields[row[2]] = order+_TYPES[row[1]]
            elif len(row) == 5 and row[1] == "list" and name == "face":
                length, index = (np.dtype(order+_TYPES[k]) for k in row[2:4])
                if length.kind not in "iu" or index.kind not in "iu":
                    raise MedicalError("mesh.index_type")
                fields[row[-1]] = length, index
            else:
                raise MedicalError("mesh.properties")
        else:
            raise MedicalError("mesh.header")
    else:
        raise MedicalError("limit")
    if "vertex" not in elements:
        raise MedicalError("mesh.vertex")
    ascii_mode = order == "="
    faces = []
    for name, (n, fields) in elements.items():
        if name == "vertex":
            if not {"x", "y", "z"}.issubset(fields):
                raise MedicalError("mesh.properties")
            dtype = np.dtype(list(fields.items()))
            _capacity(limits, n, dtype.itemsize+48)
            if ascii_mode:
                vertex = np.empty(n, dtype=dtype)
                ranges = [(j, np.iinfo(dt), k) for j, (k, dt) in enumerate(fields.items())
                          if np.dtype(dt).kind in "iu"]
                for i in range(n):
                    if not i % 2048:
                        cancel.check()
                    row = stream.readline(65536).split()
                    if len(row) != len(fields):
                        raise MedicalError("mesh.row")
                    for j, bounds, k in ranges:
                        if not bounds.min <= int(row[j]) <= bounds.max:
                            raise MedicalError("mesh.color" if k in ("red", "green", "blue", "alpha")
                                               else "mesh.row", candidates=(i,))
                    vertex[i] = tuple(row)
            else:
                vertex = np.frombuffer(data, dtype=dtype, count=n, offset=stream.tell())
                stream.seek(n*dtype.itemsize, 1)
        else:
            field = next((k for k in ("vertex_indices", "vertex_index") if k in fields), None)
            if n and (not field or not isinstance(fields[field], tuple)):
                raise MedicalError("mesh.properties")
            for i in range(n):
                if not i % 2048:
                    cancel.check()
                if ascii_mode:
                    tokens = iter(stream.readline(65536).split())
                for k, dt in fields.items():
                    if not isinstance(dt, tuple):
                        if ascii_mode:
                            np.dtype(dt).type(next(tokens))
                        elif len(stream.read(np.dtype(dt).itemsize)) != np.dtype(dt).itemsize:
                            raise MedicalError("mesh.truncated")
                        continue
                    length, index = dt
                    size = int(next(tokens)) if ascii_mode else int(
                        np.frombuffer(stream.read(length.itemsize), length, 1)[0])
                    if not 0 <= size <= min(4096, np.iinfo(length).max):
                        raise MedicalError("mesh.face_size")
                    if ascii_mode:
                        indices = [int(next(tokens)) for _ in range(size)]
                        valid = np.iinfo(index)
                        if any(x < valid.min or x > valid.max for x in indices):
                            raise MedicalError("mesh.index", candidates=(i,))
                    else:
                        indices = np.frombuffer(stream.read(index.itemsize*size), index, size)
                    if k == field:
                        if any(x < 0 or x >= elements["vertex"][0] for x in indices):
                            raise MedicalError("mesh.index", candidates=(i,))
                        _capacity(limits, len(faces)+size, 120)
                        _triangulate(indices, faces)
                if ascii_mode and next(tokens, None) is not None:
                    raise MedicalError("mesh.row")
    if stream.read().strip():
        raise MedicalError("mesh.trailing")
    return _finish(ref, options, faces=faces, **_vertex_attributes(vertex))


def _index(text, n):
    i = int(text)
    value = i-1 if i > 0 else n+i
    if not i or not 0 <= value < n:
        raise MedicalError("mesh.index")
    return value


def _obj(data, limits, cancel, ref, options):
    vertices, normals, uv, faces, colors = [], [], [], [], []
    order, entries, libraries = {}, [], []
    groups = []
    for line_number, line in enumerate(BytesIO(data)):
        if not line_number % 1024:
            cancel.check()
        if len(line) > 1 << 20:
            raise MedicalError("limit")
        row = line.split(b"#", 1)[0].split()
        if not row:
            continue
        tag = row[0]
        if tag == b"v":
            if len(row) not in (4, 5, 7):
                raise MedicalError("mesh.vertex")
            point = tuple(map(float, row[1:4]))
            if len(row) == 5 and float(row[4]) != 1.:
                raise MedicalError("mesh.homogeneous")
            vertices.append(point)
            if len(row) == 7:
                colors.append(tuple(map(float, row[4:])))
        elif tag in (b"vn", b"vt"):
            coords = tag == b"vt"
            if len(row) not in ((3, 4) if coords else (4,)):
                raise MedicalError("mesh.vertex")
            values = tuple(map(float, row[1:]))
            if not all(map(isfinite, values)):
                raise MedicalError("mesh.uv" if coords else "mesh.normal")
            (uv if coords else normals).append(values[:2] if coords else values)
        elif tag == b"f":
            face = []
            for token in row[1:]:
                attr = token.split(b"/")
                if not 1 <= len(attr) <= 3:
                    raise MedicalError("mesh.index")
                a = _index(attr[0], len(vertices))
                b = _index(attr[1], len(uv)) if len(attr) > 1 and attr[1] else None
                c = _index(attr[2], len(normals)) if len(attr) > 2 and attr[2] else None
                corner = (a, b, c)
                if corner not in order:
                    order[corner] = len(entries)
                    entries.append(corner)
                face.append(order[corner])
            _triangulate(face, faces)
        elif tag in (b"mtllib", b"usemtl"):
            value = b" ".join(row[1:]).decode("utf8")
            if not value or len(value) > 4096 or len(groups)+len(libraries) >= min(65536, limits.max_elements):
                raise MedicalError("limit")
            if tag == b"mtllib":
                libraries.append(value)
            else:
                groups.append((len(faces), value))
        elif tag not in (b"o", b"g", b"s", b"p", b"l"):
            raise MedicalError("mesh.obj_record")
        _capacity(limits, len(vertices)+len(normals)+len(uv)+len(entries)+len(faces), 128)
    if not vertices or colors and len(vertices) != len(colors):
        raise MedicalError("mesh.vertex")
    if colors and any(not 0. <= c <= 1. for color in colors for c in color):
        raise MedicalError("mesh.color")
    if not faces:
        return _finish(ref, options, vertices, None, colors=colors or None)
    index, texture, normal = zip(*entries)
    selected = np.asarray(index, dtype=np.intp)
    options = dict(options, source_vertices=selected)
    meta = {"libraries": libraries, "groups": groups}
    if any(v is None for v in normal) and any(v is not None for v in normal):
        meta["incomplete_normals"] = True
    if any(v is None for v in texture) and any(v is not None for v in texture):
        meta["incomplete_uv"] = True
    return _finish(ref, options, np.asarray(vertices)[selected], faces, materials=meta,
                   colors=np.asarray(colors)[selected] if colors else None,
                   normals=np.asarray(normals)[list(normal)] if None not in normal else None,
                   uv=np.asarray(uv)[list(texture)] if None not in texture else None)


def read_mesh(source, token, *, name=None, format=None, key="mesh", partition="", revision=0,
              space="", unit="", scale=1., calibration="", cancel=None, materials=False):
    """读取三角网或点云。仅显式 materials=True 时解析 OBJ 同包 MTL 和本地纹理。"""
    if type(materials) is not bool:
        raise MedicalError("mesh.materials")
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    data = source.read(name, cancel=cancel)
    hint = data.lstrip()[:source.limits.probe_bytes]
    if format is None:
        if hint.startswith(b"ply"):
            format = "ply"
        elif len(data) >= 84 and 84+50*unpack_from("<I", data, 80)[0] == len(data):
            format = "stl"
        elif hint.lower().startswith(b"solid"):
            format = "stl"
        elif any(row.lstrip().startswith((b"v ", b"mtllib ", b"o ", b"g ", b"vn ", b"vt "))
                 for row in hint.splitlines()):
            format = "obj"
        else:
            raise MedicalError("mesh.format")
    parser = {"stl": _stl, "ply": _ply, "obj": _obj}.get(format.lower())
    if parser is None:
        raise MedicalError("mesh.format")
    ref = DocumentRef(token, key, revision, format.upper())
    options = dict(partition=partition, space=space, unit=unit, scale=scale, calibration=calibration)
    try:
        mesh = parser(data, source.limits, cancel, ref, options)
        if materials and parser is _obj and (mesh.materials.get("libraries") or mesh.materials.get("groups")):
            from ._materials import resolve
            mesh = replace(mesh, materials=resolve(source, name or source.primary, mesh, cancel))
        cancel.check()
        return mesh
    except MedicalError:
        raise
    except (OverflowError, IndexError, ValueError, StopIteration, TypeError, KeyError, UnicodeError):
        raise MedicalError("mesh.malformed") from None
