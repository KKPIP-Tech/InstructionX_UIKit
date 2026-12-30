# -*- coding: utf-8 -*-
"""可见六边形的稠密索引。保留屏幕桶顺序，按需恢复原始行号。"""

import math

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor

from .primitives import path_of


def hex_grid(x, y, radius):
    """立方坐标舍入。边界优先级与逐点立方坐标修正一致。"""
    q = (math.sqrt(3)/3*x-y/3)/radius
    r = (2/3*y)/radius
    s = -q-r
    a, b, c = np.rint(q), np.rint(r), np.rint(s)
    dx, dy, dz = abs(a-q), abs(b-r), abs(c-s)
    left = (dx > dy) & (dx > dz)
    right = ~left & (dy > dz)
    return np.where(left, -b-c, a).astype(np.int64), np.where(right, -a-c, b).astype(np.int64)


def buckets(px, py, size, width, height, weights):
    # 根据投影范围设置两侧余量。以 r 为主键，保证与逐桶稳定排序相同。
    pad = math.ceil(height/(3*size))+2
    cols = pad+math.ceil(width/(math.sqrt(3)*size))+3
    rows = math.ceil(height/(1.5*size))+3
    if cols*rows > min(2**20, max(32768, 16*len(px))):
        # 大幅面、极小半径下禁止按屏幕尺寸分配巨型空数组。
        q, r = hex_grid(px,py,size)
        keys, codes, counts = np.unique(r*cols+q+pad,return_inverse=True,return_counts=True)
        totals = counts.astype(float) if weights is None else np.bincount(codes,weights)
        return keys%cols-pad, keys//cols, codes, np.arange(len(keys)), counts, totals
    codes = np.empty(len(px),np.intp)
    for i in range(0,len(px),16384):
        part = slice(i,i+16384)
        q,r = hex_grid(px[part],py[part],size)
        codes[part] = r*cols+q+pad
    counts = np.bincount(codes)
    keys = np.flatnonzero(counts)
    counts = counts[keys]
    totals = counts.astype(float) if weights is None else np.bincount(codes,weights)[keys]
    return keys%cols-pad, keys//cols, codes, keys, counts, totals


class Cells:
    """鼠标悬停只访问命中的桶，完整遍历时才生成稳定的行号分组。"""

    def __init__(self, name, plot, size, ids, grouping):
        self.name,self.size,self.ids = name,size,ids
        self.q,self.r,self.codes,self.keys,self.counts,self.totals = grouping
        self.x = plot.left()+math.sqrt(3)*size*(self.q+self.r*.5)
        self.y = plot.top()+1.5*size*self.r
        self.unit = path_of([QPointF(size*math.sin(i*math.pi/3),size*math.cos(i*math.pi/3))
                             for i in range(6)],True)
        self.order = None

    def __len__(self):
        return len(self.keys)

    def _info(self,i):
        if self.order is None:
            indices = np.flatnonzero(self.codes==self.keys[i])
        else:
            start = self.starts[i]
            indices = self.order[start:start+self.counts[i]]
        if self.ids is not None:
            indices = self.ids[indices]
        index = int(indices[0])
        value = float(self.totals[i])
        return dict(series=self.name,dataIndex=index,index=index,value=value,
                    pos=QPointF(self.x[i],self.y[i]),count=int(self.counts[i]),weight=value,
                    axial=(int(self.q[i]),int(self.r[i])),sourceIndices=indices,rawValue=value)

    def __getitem__(self,i):
        return self.unit.translated(self.x[i],self.y[i]),self._info(i)

    def __iter__(self):
        if self.order is None:
            self.starts = np.cumsum(self.counts)-self.counts
            self.order = np.argsort(self.codes,kind="stable")
        for i in range(len(self)):
            yield self[i]

    def at(self,pos):
        x,y = pos.toTuple()
        possible = (np.abs(self.x-x)<=self.size)&(np.abs(self.y-y)<=self.size)
        for i in np.flatnonzero(possible)[::-1]:
            if self.unit.translated(self.x[i],self.y[i]).contains(pos):
                return self._info(i)

    def draw(self,geom,colors,stroke,width):
        for x,y,rgba in zip(self.x.tolist(),self.y.tolist(),colors.tolist()):
            geom.shape(self.unit.translated(x,y),QColor(*rgba),stroke,width)
