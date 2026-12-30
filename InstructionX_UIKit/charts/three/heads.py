# -*- coding: utf-8 -*-
"""三维六棱箭头共享模板。查询、软件输出和原生实例采用相同的局部基底。"""

from functools import cached_property

import numpy as np


_ANGLE = np.arange(6)*np.pi*2/6
_RING = np.column_stack((np.cos(_ANGLE),np.sin(_ANGLE),np.ones(6)))
CONE = np.stack((_RING,np.roll(_RING,-1,axis=0),np.zeros_like(_RING)),axis=1).astype(np.float32)


class Heads:
    kind = "triangle"
    width = 1.

    def __init__(self, tips, axis, left, up, colors, ids, rows, values, attributes):
        if (not np.isfinite(tips).all() or not np.isfinite(axis).all()
                or not np.isfinite(left).all() or not np.isfinite(up).all()
                or not np.isfinite(colors).all()):
            raise ValueError("三维箭头数据含无效坐标或颜色")
        self.tips, self.axis, self.left, self.up = tips, axis, left, up
        self.rgba = colors
        self.source_ids, self.source_rows = ids, rows
        self.source_values, self.attributes = values, attributes or {}

    def select(self, indices):
        values = self.source_values[indices] if self.source_values is not None else None
        return Heads(self.tips[indices],self.axis[indices],self.left[indices],self.up[indices],
                     self.rgba[indices],self.source_ids[indices],self.source_rows[indices],values,
                     {k:v[indices] for k,v in self.attributes.items()})

    @cached_property
    def vertices(self):
        rim = (self.tips-self.axis)[:,None]+(self.left[:,None]*_RING[None,:,0,None]
                                             + self.up[:,None]*_RING[None,:,1,None])
        facets = np.stack((rim, np.roll(rim,-1,axis=1), np.broadcast_to(self.tips[:,None],rim.shape)),axis=2)
        return facets.reshape(-1,3,3)

    @cached_property
    def ids(self):
        return np.repeat(self.source_ids,6)

    @cached_property
    def colors(self):
        return np.repeat(self.rgba,6,axis=0)

    @cached_property
    def values(self):
        return None if self.source_values is None else np.repeat(self.source_values,6,axis=0)

    @cached_property
    def meta(self):
        return {"rows": np.repeat(self.source_rows,6), "constant":True,
                "attributes": {k: np.repeat(v,6,axis=0) for k,v in self.attributes.items()}}

    @cached_property
    def _bounds(self):
        # 三对对径顶点投影的绝对极值，不展开重复的三角形和逐面属性。
        base = self.tips-self.axis
        x = np.abs(self.left)
        radius = np.maximum(x, .5*x+np.sqrt(.75)*np.abs(self.up))
        lo, hi = base-radius, base+radius
        return np.array([[min(a.min(), b.min()) for a,b in zip(lo.T,self.tips.T)],
                         [max(a.max(), b.max()) for a,b in zip(hi.T,self.tips.T)]])

    def extent(self):
        return self._bounds

    def pack(self, origin):
        points = np.empty((len(self.tips),12),np.float32)
        points[:,:3] = self.tips-origin
        points[:,3:6] = self.axis
        points[:,6:9] = self.left
        points[:,9:] = self.up
        return points, np.ascontiguousarray(self.rgba,np.float32)
