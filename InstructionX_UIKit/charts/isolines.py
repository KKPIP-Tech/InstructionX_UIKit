# -*- coding: utf-8 -*-
"""二维、三维共享的逐单元等值线。只在完整有效的单元中连接，边以原网格编号。"""

import numpy as np


def _segments(values, valid, start, size, level):
    """分片共享一行和一列；同一全局边只沿坐标递增方向求交。"""
    row, col = start
    height, width = size
    z = values.astype(np.float64, copy=False)
    above = z >= level
    case = (above[:-1, :-1].astype(np.uint8) | (above[:-1, 1:] << 1)
            | (above[1:, 1:] << 2) | (above[1:, :-1] << 3))
    on = valid[:-1, :-1] & valid[:-1, 1:] & valid[1:, 1:] & valid[1:, :-1]
    y, x = np.nonzero(on & (case != 0) & (case != 15))
    if not len(x):
        return ()
    # 水平边编号 2*(y*width+x)，竖直边加一。首尾相等的段也参与拓扑拼接。
    flat = ((y + row) * width + x + col) * 2
    sides = (0, 3, 2*width, 1)
    table = ((), (0, 3), (0, 1), (1, 3), (1, 2), (), (0, 2), (2, 3),
             (2, 3), (0, 2), (), (1, 2), (1, 3), (0, 1), (0, 3), ())
    result = []
    for key, j, i, index in zip(case[y, x], y, x, flat):
        pair = table[key]
        base = int(index)
        if pair:
            result.append((base+sides[pair[0]], base+sides[pair[1]]))
        else:
            # 双线性渐近判别。刚好穿过鞍点时使用统一、确定的对角线。
            q = ((z[j, i]-level)*(z[j+1, i+1]-level)
                 - (z[j, i+1]-level)*(z[j+1, i]-level))
            a, b, c, d = (0, 1, 2, 3) if q >= 0 else (0, 3, 1, 2)
            result.extend(((base+sides[a], base+sides[b]), (base+sides[c], base+sides[d])))
    return result


def _stitch(f, tiles, level):
    adjacent = {}
    for _, _, segments in tiles.values():
        for a, b in segments.get(level, ()):
            adjacent.setdefault(a, []).append(b)
            adjacent.setdefault(b, []).append(a)
    if not adjacent:
        return []
    edges = np.fromiter(adjacent, np.int64)
    j, i = np.divmod(edges//2, len(f.x))
    y, x = j + edges%2, i + 1 - edges%2
    z0 = f.values[j, i].astype(float)
    t = (level-z0)/(f.values[y, x].astype(float)-z0)
    xx, yy = f.world(f.x[i]+t*(f.x[x]-f.x[i]), f.y[j]+t*(f.y[y]-f.y[j]))
    vertices = dict(zip(adjacent, zip(xx, yy)))
    paths = []
    # 先处理开口，再处理闭环。每条共享边对应一个交点，等值顶点不按浮点距离合并。
    ends = [k for k, v in adjacent.items() if len(v) == 1]
    for first in ends + list(adjacent):
        if first not in adjacent:
            continue
        prev, edge = None, first
        chain = []
        while edge in adjacent:
            chain.append(vertices[edge])
            neighbors = adjacent.pop(edge)
            prev, edge = edge, next((n for n in neighbors if n != prev), None)
        if edge == first:
            chain.append(vertices[first])
        a = np.asarray(chain)
        a = a[np.r_[True, np.any(a[1:] != a[:-1], axis=1)]]
        if len(a) > 1:
            paths.append(a)
    return paths


class Contours:
    """只持有当前各分片及当前阈值的索引。相邻单元自然覆盖共享样本的变化。"""

    def __init__(self, tile=64):
        if tile <= 0:
            raise ValueError("分块宽度必须为正")
        self.tile = tile
        self.tiles = {}
        self.changed = 0
        self._key = None

    def extract(self, field, levels):
        from .field_data import ordered
        levels = tuple(map(float, ordered(levels, "levels")))
        values = field.values
        h, w = values.shape
        key = h, w, levels
        if key != self._key:
            self.tiles.clear()
            self._key = key
        size = self.tile
        self.changed = 0
        for j in range(0, h-1, size):
            for i in range(0, w-1, size):
                sl = np.s_[j:j+size+1, i:i+size+1]
                a, m = values[sl], field.valid[sl]
                previous = self.tiles.get((j, i))
                if (previous and np.array_equal(previous[1], m)
                        and np.array_equal(previous[0], a, equal_nan=True)):
                    continue
                self.changed += 1
                part = {}
                if m.any():
                    low, high = a[m].min(), a[m].max()
                    for level in levels:
                        if low < level <= high:
                            part[level] = _segments(a, m, (j, i), values.shape, level)
                self.tiles[j, i] = (a.copy(), m.copy(), part)
        return {z: _stitch(field, self.tiles, z) for z in levels}
