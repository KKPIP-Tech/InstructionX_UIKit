# -*- coding: utf-8 -*-
"""科研体的有界文本头和单个授权载荷。"""

import numpy as np

from ._inflate import inflate
from .documents import Geometry, Volume
from .models import DocumentRef
from .source import MedicalError


def lines(source, name, cancel):
    buf = bytearray()
    offset = 0
    limit = min(source.size(name), 1 << 20)
    cursor = 0
    while offset < limit:
        block = source.read(name, offset=offset, length=min(4096, limit-offset), cancel=cancel)
        offset += len(block)
        buf.extend(block)
        while (end := buf.find(b"\n", cursor)) >= 0 or offset == limit == source.size(name) and cursor < limit:
            if end < 0:
                end = limit
            try:
                line = buf[cursor:end].decode("utf8").strip()
            except UnicodeError:
                raise MedicalError("volume.header") from None
            cursor = end+1
            yield line, min(cursor, limit)
    if limit != source.size(name):
        raise MedicalError("limit")


def numbers(text, count, kind=float):
    try:
        parts = text.split()
        if len(parts) == count:
            values = tuple(kind(t) for t in parts)
            if kind is int or np.isfinite(values).all():
                return values
    except (TypeError, ValueError, OverflowError):
        pass
    raise MedicalError("volume.header")


def spatial(origin, directions, space, fmt, scale):
    if origin is None or directions is None:
        return Geometry()
    a = np.eye(4)
    a[:3, :3] = np.transpose(directions)
    a[:3, 3] = origin
    if scale is not None:
        a[:3] *= np.array(scale).reshape(-1, 1)
    try:
        return Geometry(a, space, "mm" if scale is not None else "", fmt)
    except (ValueError, np.linalg.LinAlgError):
        raise MedicalError("volume.transform") from None


def read_array(source, name, offset, external, shape, dtype, encoding, cancel, *, planes=None):
    required = source.limits.product(*shape, itemsize=dtype.itemsize)
    if planes is None:
        planes = required // (shape[-1]*shape[-2]*dtype.itemsize)
    if planes > source.limits.max_frames:
        raise MedicalError("limit")
    if external is not None:
        target = source.related(external, relative_to=name)
        if target == name:
            raise MedicalError("volume.reference")
        name = target
    available = source.size(name)-offset
    if encoding == "raw":
        if available != required:
            raise MedicalError("truncated" if available < required else "volume.trailing")
        raw = source.read(name, offset=offset, length=required, cancel=cancel)
    else:
        raw = inflate(source, name, cancel, gzip=encoding == "gzip", offset=offset, limit=required)
        if len(raw) != required:
            raise MedicalError("truncated")
    cancel.check()
    a = np.frombuffer(raw, dtype=dtype).reshape(shape)
    return a.astype(dtype.newbyteorder("="), copy=False)


def make_volume(token, key, revision, fmt, a, geometry, meta, cancel):
    ref = DocumentRef(token, key or "volume", revision, fmt)
    result = Volume(ref, a, geometry, dimensions=meta)
    cancel.check()
    return result
