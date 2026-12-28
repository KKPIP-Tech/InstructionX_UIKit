# -*- coding: utf-8 -*-
"""同一图层的填色与边框实例保留原始覆盖顺序，导出仍使用原始路径。"""

import math
import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor

from .primitives import path_of
from .vector_rhi import ArrowPlane, ArrowPass


class TilePlane(ArrowPlane):
    def instances(self):
        return self.arrows.buffer


class TilePass(ArrowPass):
    stride = 32
    program = fragment = "tile"


class Tiles:
    """描边宽度非负。圆角字段取 -1 表示尖顶六边形，取 -2 表示斜纹。"""

    head = False
    width = 0.

    def __init__(self, x, y, half_w, half_h, fill, stroke, width, radius):
        self.ids = range(len(x))
        self.buffer = a = np.empty((len(x),8),np.float32)
        a[:,0], a[:,1], a[:,2], a[:,3] = x,y,half_w,half_h
        a[:,5], a[:,6] = np.maximum(0.,width),radius
        raw = a.view(np.uint8)
        raw[:,16:20] = fill
        raw[:,28:32] = stroke

    def draw(self,geom):
        a = self.buffer
        raw = a.view(np.uint8)
        shape = size = None
        for row,color,line in zip(a.tolist(),raw[:,16:20].tolist(),raw[:,28:32].tolist()):
            x,y,w,h,_,width,radius,_ = row
            if radius>=0.:
                geom.box(QRectF(x-w,y-h,2*w,2*h),QColor(*color),QColor(*line),width,radius)
                continue
            if radius==-3.:
                geom.line([QPointF(x-w,y-h),QPointF(x+w,y+h)],QColor(*line),width)
                continue
            if radius==-2.:
                geom.line([QPointF(x-w,y+h),QPointF(x+w,y-h)],QColor(*color))
                continue
            if shape is None or h!=size:
                size = h
                shape = path_of([QPointF(h*math.sin(i*math.pi/3),h*math.cos(i*math.pi/3))
                                 for i in range(6)],True)
            geom.shape(shape.translated(x,y),QColor(*color),QColor(*line),width)


def native(layer,count):
    return count>=64 and getattr(getattr(layer.chart,"_viewport",None),"field_passes",None) is not None


def emit(layer,geom,tiles):
    geom.items.append(TilePlane(layer._series_index,tiles,geom.plot,layer.chart.devicePixelRatioF()))
