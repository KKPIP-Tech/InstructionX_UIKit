# -*- coding: utf-8 -*-
"""带方向、线宽和颜色的短线实例。显示与拾取保持原始顺序，断点不产生线段。"""

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainterPathStroker

from .axes import AxisModel, GridCoord
from .primitives import path_of, ellipse
from .vector_rhi import ArrowPlane, ArrowPass


def project(coord,xy):
    """只对原生线性轴批量映射，保留调用方覆盖的坐标投影。"""
    x,y,p = coord.x_axis,coord.y_axis,coord.plot
    if (type(coord).map_point is GridCoord.map_point and
            type(x).map is type(y).map is AxisModel.map and
            x.type==y.type=="value" and x.vmax!=x.vmin and y.vmax!=y.vmin):
        x1 = p.left()+(p.right()-p.left())*((xy[:,0]-x.vmin)/(x.vmax-x.vmin))
        y1 = p.bottom()+(p.top()-p.bottom())*((xy[:,1]-y.vmin)/(y.vmax-y.vmin))
        return np.column_stack((x1,y1))
    return np.asarray([coord.map_point(a,b).toTuple() for a,b in xy]).reshape(-1,2)


class Segments:
    """先筛选包围盒，精确命中区域在实际拾取时按 Qt 原描边规则生成。"""

    def __init__(self,a,b,width,radius=0.):
        self.a,self.b,self.radius = a,b,radius
        self.stroke = QPainterPathStroker()
        self.stroke.setWidth(width)
        pad = max(radius,width)+1.
        self.low,self.high = np.minimum(a,b)-pad,np.maximum(a,b)+pad

    def __len__(self):
        return len(self.a)

    def __getitem__(self,i):
        a,b = QPointF(*self.a[i]),QPointF(*self.b[i])
        shape = self.stroke.createStroke(path_of([a,b]))
        if self.radius:
            shape = shape.united(ellipse(b,self.radius))
        return shape,self.info(i)

    def at(self,pos):
        hit = self.nearest(pos)
        return hit[1] if hit else None

    def nearest(self, pos):
        from ._utils import dist_point_segment
        x,y = pos.x(),pos.y()
        possible = ((self.low[:,0]<=x) & (self.low[:,1]<=y) &
                    (self.high[:,0]>=x) & (self.high[:,1]>=y))
        best = None
        for i in np.flatnonzero(possible)[::-1]:
            distance = dist_point_segment(pos, QPointF(*self.a[i]), QPointF(*self.b[i]))**2
            if best and distance >= best[0]:
                continue
            shape,info = self[int(i)]
            if shape.contains(pos):
                best = distance, info
                if not distance:
                    break
        return best


def records(a,b,rgba,width,head=0.):
    """实例由中心、方向、打包色、线宽和头长组成。"""
    out = np.empty((len(a),7),np.float32)
    out[:,:2] = (b+a)*.5
    out[:,2:4] = b-a
    out.view(np.uint8)[:,16:20] = rgba
    out[:,5],out[:,6] = width,head
    return out


class Trails:
    head = False
    width = 0.

    def __init__(self,buffer):
        self.buffer = buffer
        self.ids = range(len(buffer))

    def draw(self,geom):
        from .series_field import arrow
        colors = self.buffer.view(np.uint8)[:,16:20]
        for row,rgba in zip(self.buffer.tolist(),colors.tolist()):
            x,y,dx,dy,_,width,head = row
            center = QPointF(x,y)
            color = QColor(*rgba)
            if dx==dy==0.:
                if head<0.:
                    w = width*.5+head
                    geom.dot(center,(width-w)*.5,None,color,w)
                else:
                    geom.dot(center,width*.5,color)
            else:
                half = QPointF(dx*.5,dy*.5)
                if head>0.:
                    arrow(geom,center-half,center+half,color,width,head)
                else:
                    geom.line([center-half,center+half],color,width)


class TrailPlane(ArrowPlane):
    def instances(self):
        return self.arrows.buffer


class TrailPass(ArrowPass):
    stride = 28
    program = "trail"


def emit(series,geom,buffer):
    paths = Trails(buffer)
    if (len(buffer)>0 and getattr(getattr(series.chart,"_viewport",None),"field_passes",None) is not None):
        geom.items.append(TrailPlane(series._series_index,paths,geom.plot,series.chart.devicePixelRatioF()))
    else:
        paths.draw(geom)
