# -*- coding: utf-8 -*-
"""三维参考网格。按真实相机选择背面，正对坐标平面时不画重合的侧面。"""

import numpy as np
from PySide6.QtGui import QColor

from ...theme import T
from .geometry import Batch


def _plane(bounds, axis, side, count):
    low,high = np.asarray(bounds,float)
    a,b = (i for i in range(3) if i!=axis)
    if low[a]>=high[a] or low[b]>=high[b]:
        return None
    # 同一平面内的两组线必须各自贯穿另一个维度，法向坐标全程不变。
    n = count+1
    vertices = np.tile(low,(2*n,2,1))
    vertices[:,:,axis] = bounds[side,axis]
    for i,(along,across) in enumerate(((a,b),(b,a))):
        part = vertices[i*n:(i+1)*n]
        part[:,:,across] = np.linspace(low[across],high[across],n)[:,None]
        part[:,1,along] = high[along]
    soft = np.array(QColor(T("color.border")).getRgbF())
    ink = np.array(QColor(T("color.text.secondary")).getRgbF())
    colors = np.tile(.91*soft+.09*ink,(2*n,1))
    boundary = [0,n-1,n,2*n-1]
    colors[boundary] = .69*soft+.31*ink
    widths = np.ones(2*n)
    widths[boundary] = 1.2
    return Batch("line",vertices,colors,np.arange(2*n),widths,
                 meta=dict(plane=(axis,side), pickable=False))


class BoxGrid:
    """六面各自驻留。相机过轴时只切换投绘批次，无需重建网格或数据系列。"""

    def __init__(self, bounds, count=6):
        self.bounds = np.array(bounds,dtype=float)
        self.planes = {}
        for axis in range(3):
            for side in range(1 if bounds[0,axis]==bounds[1,axis] else 2):
                batch = _plane(self.bounds,axis,side,count)
                if batch:
                    self.planes[(axis,side)] = batch

    def active(self, projection):
        q = projection
        direction = q.basis[2]
        eye = q.pivot + direction / (q.p*q.scale) if q.p else None
        for axis,d in enumerate(direction):
            lo, hi = self.bounds[:,axis]
            if eye is None:
                if abs(d)<1.e-8:
                    continue
                side = int(d<0)
            elif eye[axis]>hi:
                side = 0
            elif eye[axis]<lo:
                side = 1
            else:
                # 视点在两边界之间时，任一侧板都会把视线挡在数据前方。
                continue
            key = axis,0 if lo==hi else side
            if key in self.planes:
                yield key

    def batches(self, projection, all_faces=False):
        for key in self.planes if all_faces else self.active(projection):
            yield (-1,2*key[0]+key[1]),self.planes[key]
