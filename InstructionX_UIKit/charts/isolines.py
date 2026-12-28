# -*- coding: utf-8 -*-
"""二维、三维共享的逐单元等值线。只在完整有效的单元中连接，边以原网格编号。"""

import numpy as np


def _tile_bound(values, levels, step=32):
    """每格最多四个端点。相邻四块的合并值域包含对应块内所有单元的四个顶点。"""
    h, w = values.shape
    y, x = np.arange(0, h, step), np.arange(0, w, step)

    def limits(op):
        a = op.reduceat(op.reduceat(values, x, axis=1), y, axis=0)
        a[:-1] = op(a[:-1], a[1:])
        a[:, :-1] = op(a[:, :-1], a[:, 1:])
        return a

    # 掩码外样本也计入上界。非有限值可能遮住真正的极值，交给精确路径处理。
    low, high = limits(np.minimum), limits(np.maximum)
    if not np.isfinite(low).all() or not np.isfinite(high).all():
        return None
    bottom, top = np.searchsorted(levels, (low, high), side="right")
    return int((top - bottom).sum(dtype=np.int64)) * step * step * 4


def check_size(field, levels):
    """只在最坏情况可能超额时分行核对交点数。无交线的大网格不受源行数限制。"""
    from .core import _MAX_GEOMETRY_POINTS
    h,w = field.values.shape
    if (h-1)*(w-1)*len(levels)*4 <= _MAX_GEOMETRY_POINTS:
        return
    if (32 <= min(h, w) and h*w <= 4_194_304 and len(levels) >= 4
            and field.values.dtype.itemsize <= 8):
        limit = _tile_bound(field.values, levels)
        if limit is not None and limit <= _MAX_GEOMETRY_POINTS:
            return
    # 每个单元有零、二或四个交点。一条线段两个端点，鞍点有两条。
    total = 0
    rows = max(1,262144//w)
    for j in range(0,h-1,rows):
        values = field.values[j:j+rows+1]
        m = field.valid[j:j+rows+1]
        valid = m[:-1,:-1]&m[1:,:-1]&m[:-1,1:]&m[1:,1:]
        if not valid.any():
            continue
        raw = values if m.all() else values[m]
        lo,hi = np.searchsorted(levels,[raw.min(),raw.max()],side="right")
        for level in levels[lo:hi]:
            above = values>=level
            horizontal = above[:,:-1]!=above[:,1:]
            vertical = above[:-1]!=above[1:]
            total += sum(int(np.count_nonzero(edges&valid)) for edges in (
                horizontal[1:],horizontal[:-1],vertical[:,1:],vertical[:,:-1]))
            if total>_MAX_GEOMETRY_POINTS:
                raise ValueError("等值线交点超出屏幕几何预算")


def _segments(z, on, start, width, level, table):
    """相邻块共享一行一列。水平边编号为 2*(y*width+x)，竖直边加一。"""
    row,col = start
    above = (z>=level).astype(np.uint8)
    case = (above[:-1,:-1] | (above[:-1,1:]<<1) | (above[1:,1:]<<2) | (above[1:,:-1]<<3))
    valid = (case!=0)&(case!=15)
    if on is not None:
        valid &= on
    flat = np.flatnonzero(valid)
    if not len(flat):
        return None
    y,x = np.divmod(flat,case.shape[1])
    base = ((y+row)*width+x+col)*2
    states = case.ravel()[flat]
    saddle = (states==5)|(states==10)
    segments = table[states]+base[:,None]
    if not saddle.any():
        return segments
    # 双线性渐近判别。鞍点的两条线段紧邻，保留先后顺序，避免改变标签落点。
    i,j = x[saddle],y[saddle]
    q = ((z[j,i]-level)*(z[j+1,i+1]-level)-(z[j,i+1]-level)*(z[j+1,i]-level))
    end = np.arange(len(base))+saddle.cumsum()
    pairs = np.empty((end[-1]+1,2),np.intp)
    pairs[end] = segments
    last = end[saddle]
    pairs[last-1] = base[saddle,None]+np.column_stack((np.zeros(len(q),np.intp),np.where(q>=0,3,1)))
    pairs[last] = base[saddle,None]+np.where((q>=0)[:,None],[2*width,1],[3,2*width])
    return pairs


def _chains(links):
    """每条交边最多有两个邻居。先走开口，再从首个未访问的交边开始闭环。"""
    a,b = links.T.tolist()
    next_edge = {}
    alt = {}
    for x,y in zip(a,b):
        if x in next_edge:
            alt[x] = y
        else:
            next_edge[x] = y
        if y in next_edge:
            alt[y] = x
        else:
            next_edge[y] = x
    ends = [e for e in next_edge if e not in alt]
    chains = []
    for first in ends+list(next_edge):
        if first not in next_edge:
            continue
        edge, prev = first,None
        chain = []
        while edge in next_edge:
            chain.append(edge)
            other = next_edge.pop(edge)
            edge,prev = (other if other!=prev else alt.get(edge)),edge
        if edge==first:
            chain.append(first)
        chains.append(chain)
    return chains


def _stitch(f, tiles, level):
    parts = [v for _,_,segments in tiles.values() if (v:=segments.get(level)) is not None]
    if not parts:
        return []
    chains = _chains(np.concatenate(parts))
    sizes = list(map(len,chains))
    edges = np.fromiter((e for path in chains for e in path),np.intp,sum(sizes))
    j, i = np.divmod(edges//2,len(f.x))
    y, x = j+edges%2,i+1-edges%2
    z0 = f.values[j,i].astype(float)
    t = (level-z0)/(f.values[y,x].astype(float)-z0)
    xx, yy = f.world(f.x[i]+t*(f.x[x]-f.x[i]),f.y[j]+t*(f.y[y]-f.y[j]))
    pos = np.column_stack((xx,yy))
    # 全部链一次消除重复顶点，等值边和遮罩间隙不能跨链合并。
    starts = np.cumsum(sizes)-sizes
    keep = np.empty(len(pos),bool)
    keep[1:] = (xx[1:]!=xx[:-1])|(yy[1:]!=yy[:-1])
    keep[starts] = True
    if not keep.all():
        pos = pos[keep]
        starts = np.cumsum(keep)[starts]-1
    return [pos[a:b] for a,b in zip(starts,(*starts[1:],len(pos))) if b-a>1]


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
        table = np.array([(0,0),(0,1),(0,3),(3,1),(3,2*w),(0,0),(0,2*w),(2*w,1),
                          (2*w,1),(0,2*w),(0,0),(3,2*w),(3,1),(0,3),(0,1),(0,0)],np.intp)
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
                    full = m.all()
                    valid = a if full else a[m]
                    # 与交点插值使用相同精度，避免阈值被缩回 float32 后漏掉一条边。
                    low, high = float(valid.min()), float(valid.max())
                    active = [level for level in levels if low<level<=high]
                    if active:
                        z = a.astype(np.float64,copy=False)
                        on = None if full else m[:-1,:-1]&m[:-1,1:]&m[1:,1:]&m[1:,:-1]
                        for level in active:
                            part[level] = _segments(z,on,(j,i),w,level,table)
                self.tiles[j, i] = (a.copy(), m.copy(), part)
        return {z: _stitch(field, self.tiles, z) for z in levels}
