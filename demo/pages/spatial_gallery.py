# -*- coding: utf-8 -*-
"""读取本地公开 3DGS PLY。将 y 向下的视觉重建绕 X 轴转到 Z 向上，保留原始透明度。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil, pi, sqrt
from pathlib import Path

import numpy as np

from InstructionX_UIKit.spatial import BlockInfo, GaussianBlock, SceneIndex, upright

FILE = "22860.ply"
COLLECTION = "https://huggingface.co/datasets/cfahlgren1/met-splats-ply/tree/main/splats32k"
DOWNLOAD = "https://huggingface.co/datasets/cfahlgren1/met-splats-ply/resolve/main/splats32k/"+FILE
_COLUMNS = ("x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
            "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3")


def sources(root):
    root = Path(root)
    paths = {}
    for folder in (root, root/"splats32k"):
        for p in folder.glob("*.ply"):
            if p.stem.isdecimal() and p.is_file() and p.resolve().is_relative_to(root.resolve()):
                paths.setdefault(p.stem, p)
    return tuple(sorted(paths.values(), key=lambda p: (p.name != FILE, int(p.stem))))


def _header(f):
    if f.readline(256).strip() != b"ply" or f.readline(256).strip() != b"format binary_little_endian 1.0":
        raise ValueError("PLY")
    count, columns = 0, []
    for _ in range(128):
        line = f.readline(512).decode("ascii").strip().split()
        if not line:
            raise ValueError("PLY")
        if line[0] in ("comment", "obj_info"):
            continue
        if line[:2] == ["element", "vertex"] and len(line) == 3 and not count:
            count = int(line[2])
        elif line[:2] == ["property", "float"] and len(line) == 3 and count:
            columns.append(line[2])
        elif line == ["end_header"]:
            if 0 < count <= 65536 and tuple(columns) == _COLUMNS:
                return count
            break
        else:
            break
    raise ValueError("PLY 字段或长度不匹配")


def count(path):
    with path.open("rb") as f:
        n = _header(f)
        if path.stat().st_size != f.tell()+n*4*len(_COLUMNS):
            raise ValueError("PLY 不完整")
    return n


def load(path, origin=(0., 0., 0.)):
    path = Path(path)
    with path.open("rb") as f:
        n = _header(f)
        data = f.read(n*len(_COLUMNS)*4+1)
        if len(data) != n*len(_COLUMNS)*4:
            raise ValueError("PLY 不完整")
    values = np.frombuffer(data, dtype="<f4").reshape(n, len(_COLUMNS))
    if not np.isfinite(values).all() or np.max(np.abs(values[:, 10:13])) > 60.:
        raise ValueError("PLY 数值越界")
    xyz = values[:, [0, 2, 1]].copy()
    xyz[:, 2] *= -1.
    # 左乘绕 X 轴负 90° 的四元数，源顺序 wxyz，输出 xyzw。
    w, x, y, z = values[:, 13:].T
    q = np.column_stack((x-w, y+z, z-y, w+x)) / np.float32(sqrt(2))
    alpha = 1./(1.+np.exp(-np.clip(values[:, 9], -80., 80.)))
    return GaussianBlock(path.stem, xyz, np.exp(values[:, 10:13]), q, alpha, values[:, None, 6:9],
                         origin=origin, revision=1)


@dataclass(frozen=True)
class Gallery:
    paths: dict
    index: SceneIndex
    first: tuple

    def overview(self, camera):
        """正对展墙，给参考标志和底部说明预留视口边缘。"""
        face = replace(camera, basis=upright(pi, 0.), pin=None, camera=0)
        fitted = face.fitted(*self.index.bounds(set()), margin=1.02)
        height = max(camera.height*.6, camera.height-92)
        return replace(fitted, span=(fitted.span[0], fitted.span[1]*camera.height/height))

    def read(self, info):
        return load(self.paths[info.block_id], info.origin)


def gallery(paths, *, cancelled, aspect=1.):
    """墙面位置只用于浏览。每件藏品为一个独立页，屏幕外的 PLY 只读取头部。"""
    width = min(len(paths), max(2, ceil(sqrt(len(paths)*max(.6, min(aspect, 2.4))))))
    items, table = [], {}
    for i, path in enumerate(paths):
        if cancelled():
            raise InterruptedError()
        origin = np.array((-(i%width)*1.7, 0., -(i//width)*1.7))
        bounds = (origin-1.6, origin+1.6)
        table[path.stem] = path
        items.append(BlockInfo(path.stem, bounds, count(path), kind="gaussian", origin=origin,
                               revision=1, bytes_per_element=56))
    return Gallery(table, SceneIndex(tuple(items), version=1), (-min(2, width-1)*.85, 0., -.85 if len(paths) > width else 0.))
