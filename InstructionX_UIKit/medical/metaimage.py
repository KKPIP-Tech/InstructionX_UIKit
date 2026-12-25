# -*- coding: utf-8 -*-
"""MetaImage 标量体，内嵌数据精确从 ElementDataFile 行尾开始。"""

import numpy as np

from ._volume_input import lines, make_volume, numbers, read_array, spatial
from .source import CancelToken, MedicalError

_TYPES = {"MET_CHAR": "i1", "MET_UCHAR": "u1", "MET_SHORT": "i2", "MET_USHORT": "u2",
          "MET_INT": "i4", "MET_UINT": "u4", "MET_LONG_LONG": "i8", "MET_ULONG_LONG": "u8",
          "MET_FLOAT": "f4", "MET_DOUBLE": "f8"}
_ALIASES = {"origin": "offset", "position": "offset", "orientation": "transformmatrix",
            "rotation": "transformmatrix", "elementbyteordermsb": "binarydatabyteordermsb"}


def _flag(fields, key, default=False):
    if key not in fields:
        return default
    raw = fields[key].lower()
    if raw not in ("true", "false", "1", "0"):
        raise MedicalError("metaimage.flag")
    return raw in ("true", "1")


def _header(source, name, cancel):
    f = {}
    for n, (line, offset) in enumerate(lines(source, name, cancel)):
        if n > source.limits.max_elements:
            raise MedicalError("limit")
        if not line or line.startswith("#"):
            continue
        k, sep, v = line.partition("=")
        k = k.strip().lower()
        k, v = _ALIASES.get(k, k), v.strip()
        if not k or not sep or k in f:
            raise MedicalError("metaimage.header")
        f[k] = v
        if k == "elementdatafile":
            if not v or "%" in v or v.split()[0].upper() == "LIST":
                raise MedicalError("volume.reference")
            return f, offset, None if v.upper() == "LOCAL" else v
    raise MedicalError("metaimage.header")


def read_metaimage(source, token, *, name=None, key=None, revision=0, cancel=None,
                   space="LPS", unit_mm=1.):
    """读取二进制 MHA 或 MHD 加单个 RAW。默认采用 ITK 毫米约定，可显式指定空间和单位比例。"""
    cancel = cancel or CancelToken(source.limits.timeout_ms)
    name = name or source.primary
    f, offset, external = _header(source, name, cancel)
    if (f.get("objecttype", "Image").lower() != "image" or f.get("ndims") != "3" or
            f.get("elementnumberofchannels", "1") != "1" or not _flag(f, "binarydata", True)):
        raise MedicalError("metaimage.object")
    code = _TYPES.get(f.get("elementtype", "").upper())
    if not code:
        raise MedicalError("metaimage.type")
    dtype = np.dtype((">" if _flag(f, "binarydatabyteordermsb") else "<")+code)
    shape = numbers(f.get("dimsize", ""), 3, int)[::-1]
    size = source.limits.product(*shape, itemsize=dtype.itemsize)
    if shape[0] > source.limits.max_frames:
        raise MedicalError("limit")
    skip, = numbers(f.get("headersize", "0"), 1, int)
    compressed = _flag(f, "compresseddata")
    if skip < 0 and (skip != -1 or not external or compressed):
        raise MedicalError("metaimage.offset")
    start = skip if external else offset+skip
    if external and skip == -1:
        start = source.size(source.related(external, relative_to=name))-size
        if start < 0:
            raise MedicalError("truncated")
    if compressed and "compresseddatasize" in f:
        length, = numbers(f["compresseddatasize"], 1, int)
        data_name = source.related(external, relative_to=name) if external else name
        if length <= 0 or length != source.size(data_name)-start:
            raise MedicalError("metaimage.compressed_size")
    spacing = numbers(f.get("elementspacing", f.get("elementsize", "1 1 1")), 3)
    if min(spacing) <= 0 or unit_mm is not None and (not np.isfinite(unit_mm) or unit_mm <= 0):
        raise MedicalError("metaimage.spacing")
    origin = numbers(f["offset"], 3) if "offset" in f else None
    # 文件中每三个相邻系数是一根轴在物理空间内的方向余弦。
    axes = None
    if "transformmatrix" in f:
        directions = numbers(f["transformmatrix"], 9)
        axes = np.array(directions).reshape(3, 3)*np.array(spacing)[:, None]
    explicit = "elementspacing" in f or "elementsize" in f
    geometry = spatial(origin, axes, space, "MetaImage", unit_mm if explicit else None)
    encoding = "zlib" if compressed else "raw"
    voxels = read_array(source, name, start, external, shape, dtype, encoding, cancel)
    meta = dict(detached=bool(external), encoding=encoding, spacing=spacing if explicit else None,
                msb=_flag(f, "binarydatabyteordermsb"))
    return make_volume(token, key, revision, "MetaImage", voxels, geometry, meta, cancel)
