# -*- coding: utf-8 -*-
"""状态泳道的源区间与显示区间共用时间投影，保留源顺序和遮挡关系。"""

from collections import defaultdict
from operator import itemgetter

import numpy as np
from PySide6.QtCore import QRectF

from .axes import AxisModel
from .primitives import rectangle


def merge(entries, enabled):
    # 字符串键相同的编号和标签按原来的稳定时间排序，合并仍检查原始行标识。
    lanes = defaultdict(list)
    for entry in entries:
        lanes[str(entry[1])].append(entry)
    result = []
    for key in sorted(lanes):
        records = lanes[key]
        records.sort(key=itemgetter(2))
        prev = None
        for _,row,start,end,state,_ in records:
            if (enabled and prev is not None and prev[0]==row and prev[1]==state and prev[3]==start):
                prev[3] = end
            else:
                prev = [row,state,start,end]
                result.append(prev)
    return result


class Projection:
    def __init__(self, layer):
        self.plot = p = layer._geometry.plot
        self.height = layer.height
        self.tops = {name:layer.point(name,layer._coord.x_axis.vmin).y()-layer.height*.5 for name in layer.names}
        axis = layer._coord.x_axis
        self.reverse = axis.type == "value" and axis.vmax < axis.vmin
        if type(axis) is AxisModel and axis.type=="value" and axis.vmax!=axis.vmin:
            def project(values):
                return p.left()+(p.right()-p.left())*((values-axis.vmin)/(axis.vmax-axis.vmin))
        else:
            def project(values):
                return np.asarray([axis.map(v,p.left(),p.right()) for v in values])
        self.project = project

    def rectangles(self,records,offset):
        def column(i):
            return np.fromiter(map(itemgetter(i),records),float,len(records))
        top = np.fromiter(map(self.tops.__getitem__,map(itemgetter(offset),records)),float,len(records))
        start = self.project(column(2))
        end = self.project(column(3))
        if self.reverse:
            left, right = np.minimum(start-1., end), start
        else:
            left, right = start, np.maximum(start+1., end)
        p = self.plot
        ids = np.flatnonzero((right>p.left())&(left<p.right())&
                             (top+self.height>p.top())&(top<p.bottom()))
        return ids,left[ids],right[ids],top[ids]


class Hits:
    """仅为实际访问的原始时段构造矩形和提示，不用合并条带替代源记录。"""

    def __init__(self, name, records, projection):
        self.name,self.records = name,records
        self.height,self.plot = projection.height,projection.plot
        self.ids,self.left,self.right,self.top = projection.rectangles(records,1)

    def __len__(self):
        return len(self.ids)

    def __getitem__(self,k):
        i,row,a,b,state,identity = self.records[self.ids[k]]
        rect = QRectF(self.left[k],self.top[k],self.right[k]-self.left[k],self.height)
        info = dict(series=self.name,dataIndex=i,index=i,value=state,pos=rect.intersected(self.plot).center(),
                    id=identity,lane=row,state=state,start=a,end=b,duration=b-a,x=a)
        return rectangle(rect),info

    def at(self,pos):
        x,y = pos.toTuple()
        mask = (self.left<=x)&(self.right>=x)&(self.top<=y)&(self.top+self.height>=y)
        for k in np.flatnonzero(mask)[::-1]:
            shape,info = self[k]
            if shape.contains(pos):
                return info

    def selected(self,rect):
        if rect.width()==0. or rect.height()==0.:
            return []
        area = rect.normalized()
        mask = ((self.left<area.right())&(self.right>area.left())&
                (self.top<area.bottom())&(self.top+self.height>area.top()))
        return [self[k][1] for k in np.flatnonzero(mask)]


def _striped(tiles, striped, left, right, top, height, hatch, plot):
    """把每条斜纹紧跟其底色插入实例序列，防止后画的交叠时段被盖住。"""
    from .tile_rhi import Tiles
    src = np.flatnonzero(striped)
    if not len(src):
        return
    a,b = np.maximum(plot.left(),left[src]),np.minimum(plot.right(),right[src])
    bottom = np.minimum(plot.bottom(),top[src]+height)
    h = bottom-np.maximum(top[src],plot.top())
    counts = np.ceil((b-a)/7.).astype(np.intp)
    origin = np.repeat(np.arange(len(src)),counts)
    x = a[origin]+(np.arange(len(origin))-np.repeat(np.cumsum(counts)-counts,counts))*7.
    r = .5*np.minimum(b[origin]-x,h[origin])
    lines = Tiles(x+r,bottom[origin]-r,r,r,hatch.getRgb(),0,0.,-2.)
    slots = np.ones(len(tiles.buffer),np.intp)
    slots[src] += counts
    pos = np.cumsum(slots)-slots
    result = np.empty((len(pos)+len(x),8),np.float32)
    result[pos] = tiles.buffer
    result[src[origin]+1+np.arange(len(x))] = lines.buffer
    tiles.buffer,tiles.ids = result,range(len(result))


def draw(layer,geom,regions,fills,border,hatch,style):
    from .tile_rhi import native, emit, Tiles
    ids,left,right,top = regions
    if not native(layer,len(ids)):
        return False
    radius,width = float(style.get("radius",2.)),float(style.get("borderWidth",1.))
    # 巨大坐标差会消耗设备端单精度的有效位，保持高倍缩放下的边界位置。
    if radius<0. or np.max(np.abs(left))>1.e5 or np.max(np.abs(right))>1.e5:
        return False
    table = {s:i for i,s in enumerate(fills)}
    index = np.fromiter((table[layer.merged[i][1]] for i in ids.tolist()),np.intp,len(ids))
    colors = np.asarray([c.getRgb() for c in fills.values()],np.uint8)[index]
    h = layer.height
    tiles = Tiles((right+left)*.5,top+h*.5,(right-left)*.5,h*.5,colors,border.getRgb(),width,radius)
    marks = layer.opt.get("hatchedStates",())
    if len(marks):
        striped = np.asarray([s in marks for s in fills])[index]
        _striped(tiles,striped,left,right,top,h,hatch,geom.plot)
    emit(layer,geom,tiles)
    return True
