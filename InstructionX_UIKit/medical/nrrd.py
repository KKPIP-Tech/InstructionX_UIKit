# -*- coding: utf-8 -*-
"""NRRD 与独立 NHDR，区分世界方向、存储轴和非空间轴。"""

import re

import numpy as np

from ._volume_input import lines, make_volume, numbers, read_array, spatial
from .source import CancelToken, MedicalError

_TYPES = {
    "signed char": "i1", "int8": "i1", "int8_t": "i1",
    "uchar": "u1", "unsigned char": "u1", "uint8": "u1", "uint8_t": "u1",
    "short": "i2", "short int": "i2", "signed short": "i2", "signed short int": "i2",
    "int16": "i2", "int16_t": "i2", "ushort": "u2", "unsigned short": "u2",
    "unsigned short int": "u2", "uint16": "u2", "uint16_t": "u2",
    "int": "i4", "signed int": "i4", "int32": "i4", "int32_t": "i4",
    "uint": "u4", "unsigned int": "u4", "uint32": "u4", "uint32_t": "u4",
    "float": "f4", "double": "f8", "int64": "i8", "int64_t": "i8", "longlong": "i8",
    "uint64": "u8", "uint64_t": "u8", "ulonglong": "u8",
}
_SPACES = {"right-anterior-superior": "RAS", "left-posterior-superior": "LPS",
           "left-anterior-superior": "LAS", "ras": "RAS", "lps": "LPS", "las": "LAS",
           "scanner-xyz": "scanner-xyz", "3d-right-handed": "3D-right-handed",
           "3d-left-handed": "3D-left-handed"}
_SCALE = {"mm": 1., "cm": 10., "m": 1000., "um": .001, "µm": .001, "μm": .001}


def _fields(source, name, cancel):
    fields = {}
    offset = 0
    for n, (line, offset) in enumerate(lines(source, name, cancel)):
        if not n:
            if not re.fullmatch("NRRD000[1-5]", line):
                raise MedicalError("nrrd.magic")
        elif not line:
            break
        elif not line.startswith("#"):
            key, sep, text = line.partition(":")
            if text.startswith("="):
                continue
            key = key.lower().replace(" ", "")
            if key in fields or not key or not sep or not text.strip():
                raise MedicalError("nrrd.header")
            fields[key] = text.strip()
        if n > source.limits.max_elements:
            raise MedicalError("limit")
    else:
        if "datafile" not in fields:
            raise MedicalError("nrrd.header")
    return fields, offset


def _vectors(text, count):
    if not text:
        return (None,)*count
    tokens = re.findall(r"\([^()]*\)|\S+", text.lower())
    if len(tokens) != count:
        raise MedicalError("nrrd.vector")
    vectors = []
    for v in tokens:
        if v == "none":
            vectors.append(None)
        elif v.startswith("(") and v.endswith(")") and v.count(",") == 2:
            vectors.append(numbers(v[1:-1].replace(",", " "), 3))
        else:
            raise MedicalError("nrrd.vector")
    return tuple(vectors)


def read_nrrd(source, token, *, name=None, key=None, revision=0, cancel=None):
    """读取标量或带一个 list、vector、time 轴的体。空间单位未注明时不授予毫米换算。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = name or source.primary
    f, offset = _fields(source, name, cancel)
    nd, = numbers(f.get("dimension", ""), 1, int)
    if nd not in (3, 4):
        raise MedicalError("dimension")
    sizes = numbers(f.get("sizes", ""), nd, int)
    kinds = tuple(f.get("kinds", "domain "*nd).lower().split())
    spatial_axes = tuple(i for i, k in enumerate(kinds) if k in ("domain", "space", "???"))
    other = tuple(i for i, k in enumerate(kinds) if i not in spatial_axes)
    if (len(kinds) != nd or len(spatial_axes) != 3 or
            any(kinds[i] not in ("time", "list", "vector") for i in other)):
        raise MedicalError("nrrd.axes")
    code = _TYPES.get(f.get("type", "").lower())
    if not code:
        raise MedicalError("nrrd.type")
    order = {"little": "<", "big": ">"}.get(f.get("endian", "").lower())
    if order is None and code[1] != "1":
        raise MedicalError("nrrd.endian")
    dtype = np.dtype((order or "|")+code)
    encoding = f.get("encoding", "").lower()
    if encoding not in ("raw", "gzip", "gz") or f.get("lineskip", "0") != "0":
        raise MedicalError("nrrd.encoding")
    if encoding == "gz":
        encoding = "gzip"
    external = f.get("datafile")
    if external and ("%" in external or external.split()[0].upper() == "LIST"):
        raise MedicalError("volume.reference")
    skip, = numbers(f.get("byteskip", "0"), 1, int)
    if skip < 0:
        raise MedicalError("nrrd.skip")

    dirs = _vectors(f.get("spacedirections"), nd)
    if any(dirs[i] is not None for i in other) or f.get("spacedimension", "3") != "3":
        raise MedicalError("nrrd.axes")
    axes = [dirs[i] for i in spatial_axes]
    units = re.findall(r'"([^"]*)"', f.get("spaceunits", ""))
    scale = tuple(_SCALE.get(u.lower()) for u in units)
    geometry = spatial(_vectors(f.get("spaceorigin"), 1)[0],
                       axes if None not in axes else None, _SPACES.get(f.get("space", "").lower(), ""),
                       "NRRD", scale if len(scale) == 3 and None not in scale else None)
    planes = sizes[spatial_axes[2]] * (sizes[other[0]] if other else 1)
    a = read_array(source, name, (0 if external else offset)+skip, external,
                   sizes[::-1], dtype, encoding, cancel, planes=planes)
    if other:
        a = np.moveaxis(a, nd-1-other[0], 0)
    meta = dict(kinds=kinds, sizes=sizes, spatial_axes=spatial_axes, encoding=encoding,
                axis=kinds[other[0]] if other else "", detached=bool(external))
    return make_volume(token, key, revision, "NRRD", a, geometry, meta, cancel)
