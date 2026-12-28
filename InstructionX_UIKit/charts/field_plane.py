# -*- coding: utf-8 -*-
"""规则场的一帧数值和有效域。设备采样失败时用相同的源与插值规则生成参考纹理。"""

import numpy as np
from PySide6.QtCore import QSize

from .intensity import image_of


class FieldPlane:
    """仅引用本帧数据，不持有视口、图层或图表。"""

    def __init__(self, key, field, scale, rect, bounds, size, smooth, renormalize):
        self.key = key
        self.field = field
        self.scale = scale
        self.rect = rect
        self.bounds = bounds
        self.size = QSize(*size)
        self.smooth = smooth
        self.renormalize = renormalize
        self._image = None

    def region(self):
        """输出首个像素中心之前的边界及跨度，以输入样点下标为单位。"""
        x0,y0,x1,y1 = self.bounds
        x,y = self.field.x,self.field.y
        sx,sy = (len(x)-1)/(x[-1]-x[0]),(len(y)-1)/(y[-1]-y[0])
        return (x0-x[0])*sx,(y0-y[0])*sy,(x1-x0)*sx,(y1-y0)*sy

    def reference(self):
        if self._image is None:
            self._image = sampled(self.field,self.scale,self.size.toTuple(),self.bounds,
                                  self.smooth,self.renormalize)
        return self._image


def sampled(field,scale,size,bounds,smooth,renormalize):
    """按真实物理像素逆映射，非等距和旋转坐标也走这条路径。"""
    width,height = size
    rgba = np.empty((height,width,4),np.uint8)
    x0,y0,x1,y1 = bounds
    x = x0 + (np.arange(width)+.5)*(x1-x0)/width
    for j in range(0,height,128):
        y = y0 + (np.arange(j,min(j+128,height))+.5)*(y1-y0)/height
        z,valid,_ = field.sample(x,y[:,None],"bilinear" if smooth else "nearest",renormalize=renormalize)
        rgba[j:j+len(y)] = scale.rgba(z,valid)
    return image_of(rgba)


def compatible(f,scale):
    if not np.array_equal(f.direction,np.eye(2)):
        return False
    for a in (f.x,f.y):
        # 允许 float32 均匀坐标的舍入，局部误差仍不得达到一个采样间距的千分之一。
        step = (a[-1]-a[0])/(len(a)-1)
        if not np.allclose(a,np.linspace(a[0],a[-1],len(a)),rtol=0.,atol=abs(step)*.0005):
            return False
    return numeric_range(f.values, f.valid, scale)


MAX_CUTS = 64


def numeric_range(values,valid,scale):
    """单精度不能区分输入量程时保留双精度参考路径。"""
    if scale.mode not in ("linear","log","diverging","piecewise"):
        return False
    lo,hi = scale.domain
    precision = np.finfo(np.float32)
    if (not precision.tiny < hi-lo < float(precision.max)
            or max(abs(lo),abs(hi))>min(1.e3*(hi-lo),float(precision.max))):
        return False
    if scale.mode=="log" and (lo < np.finfo(np.float32).tiny or hi/lo>1.e30):
        return False
    if values.dtype.itemsize>4 and np.any(valid & (np.abs(values)>precision.max)):
        return False
    if scale.mode=="piecewise":
        cuts = scale.thresholds()
        if len(cuts)>MAX_CUTS or np.any(np.abs(cuts)>precision.max):
            return False
        edges = cuts.astype(np.float32)
        if np.any(edges[1:]<=edges[:-1]):
            return False
        if len(cuts) and values.dtype.itemsize>4:
            # 样点处的分段归属不能因降低精度而改变。
            z = values[valid]
            if not np.array_equal(np.searchsorted(cuts,z,side="right"),
                                  np.searchsorted(edges,z.astype(np.float32),side="right")):
                return False
    return True
