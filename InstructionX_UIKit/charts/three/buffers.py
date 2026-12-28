# -*- coding: utf-8 -*-
"""三维图元的 QRhi 缓冲布局与脏区比较。位置与样式分开上传。"""

from pathlib import Path

import numpy as np
from PySide6.QtGui import QShader

PROGRAMS = {"point": "marks", "line": "segments", "triangle": "faces"}
FORMATS = {
    "point": ((2,), (3,), (4, 2)),
    "line": ((2,), (3, 3), (4, 4, 2)),
    "triangle": ((3,), (4,)),
}
QUAD = np.asarray([[-1, -1], [1, -1], [1, 1], [1, 1], [-1, 1], [-1, -1]], np.float32)


def shader(program, stage):
    filename = Path(__file__).with_name("shaders") / f"{program}.{stage}.qsb"
    result = QShader.fromSerialized(filename.read_bytes())
    if not result.isValid():
        raise RuntimeError(f"三维着色器未就绪 {filename.name}")
    return result


def pack(batch, origin):
    n, corners, _ = batch.vertices.shape
    vertices = np.ascontiguousarray(batch.vertices - origin, np.float32).reshape(n, -1)
    colors = batch.colors
    if colors.ndim == 2:
        colors = np.broadcast_to(colors[:, None, :], (n, corners, 4))
    if batch.kind == "triangle":
        return vertices.reshape(-1, 3), np.ascontiguousarray(colors.reshape(-1, 4), np.float32)
    style = np.empty((n, corners*4 + 2), np.float32)
    style[:, :-2] = colors.reshape(n, -1)
    style[:, -2] = batch.width
    if batch.kind == "line":
        style[:, -1] = {"dashed": 4., "dotted": 1.}.get(batch.meta.get("pattern"), 0.)
    else:
        style[:, -1] = {"square":-1., "diamond":-2.}.get(
            batch.meta.get("symbol"),float(batch.meta.get("sphere", True)))
    return vertices, style


def pack_indexed(batch, origin):
    """先减去世界原点再转单精度。索引独立驻留，不受改色或移动顶点影响。"""
    positions = np.ascontiguousarray(batch.points - origin, np.float32)
    indices = np.ascontiguousarray(batch.indices, np.uint32)
    return positions, np.ascontiguousarray(batch.rgba, np.float32), indices


def dirty(old, new):
    """无变化不写入，只返回变化行的半开字节区间。"""
    if old is None or new.shape != old.shape:
        return [(0, new.nbytes)]
    changed = np.any(old != new, axis=1)
    if not changed.any():
        return []
    boundaries = np.flatnonzero(np.diff(changed, prepend=False, append=False))
    if len(boundaries) > 256:
        boundaries = boundaries[[0, -1]]
    return [(int(a), int(b)) for a, b in (boundaries * new.strides[0]).reshape(-1, 2)]
