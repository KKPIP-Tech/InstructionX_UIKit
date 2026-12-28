# -*- coding: utf-8 -*-
"""共享数值分类的区间条。有序分道后只向设备提交可见条，命中保留源索引。"""

import numpy as np
from PySide6.QtCore import QRectF

from .axes import AxisModel
from .primitives import ink, paint_fill, rectangle
from .tile_rhi import Tiles, emit, native


class BarHits:
    def __init__(self,name,data,ids,lanes,geometry,plot):
        self.name,self.data,self.ids,self.lanes = name,data,ids,lanes
        self.geometry,self.plot = geometry,plot

    def __len__(self):
        return len(self.ids)

    def __getitem__(self,k):
        left,top,width,height,radius = (a[k] for a in self.geometry)
        shape = rectangle(QRectF(left,top,width,height),radius)
        i = int(self.ids[k])
        key,a,b = self.data[i]
        lo,hi = float(a),float(b)
        anchor = shape.boundingRect().intersected(self.plot).center()
        return shape,dict(series=self.name,dataIndex=i,index=i,value=(lo,hi),pos=anchor,
                          id=i,low=lo,high=hi,duration=hi-lo,category=key,
                          lane=int(self.lanes[k]),name=str(key))

    def at(self,pos):
        left,top,width,height,_ = self.geometry
        x,y = pos.toTuple()
        possible = (left<=x)&(left+width>=x)&(top<=y)&(top+height>=y)
        for i in np.flatnonzero(possible)[::-1]:
            shape,info = self[i]
            if shape.contains(pos):
                return info


def draw(layer,items,geom,horizontal):
    """非线性轴、渐变、单点和多系列保留原画法。"""
    c,p = layer._coord,geom.plot
    cat,axis = (c.y_axis,c.x_axis) if horizontal else (c.x_axis,c.y_axis)
    data = layer.opt.get("data")
    if (len(items)!=1 or items[0] is not layer or type(axis) is not AxisModel
            or axis.type!="value" or axis.vmax==axis.vmin or type(cat) is not AxisModel
            or cat.type!="category" or not isinstance(data,np.ndarray) or len(data)<64
            or data.ndim!=2 or data.shape[1]!=3 or data.dtype.kind not in "iuf"):
        return False
    style = layer.opt.get("itemStyle") or {}
    if "gradient" in style or style.get("radius",3)<0:
        return False
    if not np.isfinite(data).all() or (data[:,1]>=data[:,2]).any():
        return False
    # 分类次序取首现顺序，各道内按输入先后，不能直接用编号排序替代。
    _,indices,inverse,counts = np.unique(data[:,0],return_index=True,return_inverse=True,return_counts=True)
    first = np.argsort(indices)
    ids = np.argsort(indices[inverse],kind="stable")
    counts = counts[first]
    labels = data[indices[first],0]
    start,stop = (p.top(),p.bottom()) if horizontal else (p.left(),p.right())
    band = cat.band_width(start,stop) or (stop-start)/len(labels)
    centers = np.asarray([cat.map(k,start,stop) for k in labels])
    gap = max(0.,min(.95,float(layer.opt.get("groupGap",.2))))
    lanes = np.arange(len(ids))-np.repeat(np.cumsum(counts)-counts,counts)
    size = np.repeat(counts,counts)
    step = (1-gap)*band/size
    m = np.repeat(centers,counts)+(lanes-(size-1)*.5)*step
    start,stop = (p.left(),p.right()) if horizontal else (p.bottom(),p.top())
    bounds = start+(stop-start)*((data[ids,1:].astype(float,copy=False)-axis.vmin)/(axis.vmax-axis.vmin))
    if np.max(np.abs(bounds))>1.e5 or not np.isfinite(bounds).all():
        return False
    # 顺序由条形方向和数值轴方向共同决定。源数据的起止值保持不变。
    a,b = bounds.T if horizontal == (axis.vmax>axis.vmin) else bounds.T[::-1]
    span = b-a
    if (span<=0.).any():
        return False
    thick = step*.88
    left,top,w,h = (a,m-thick*.5,span,thick) if horizontal else (m-thick*.5,a,thick,span)
    show = (left<p.right())&(left+w>p.left())&(top<p.bottom())&(top+h>p.top())
    left,top,w,h = left[show],top[show],w[show],h[show]
    radius = np.minimum(style.get("radius",3),np.minimum(w,h)*.5)
    layer._hits = hits = BarHits(layer.name,data,ids[show],lanes[show],(left,top,w,h,radius),p)
    fill = paint_fill(style,layer.color())
    stroke = ink(style.get("borderColor"),layer.color())
    width = style.get("borderWidth",0)
    if native(layer,len(hits)):
        emit(layer,geom,Tiles(left+w*.5,top+h*.5,w*.5,h*.5,fill.getRgb(),stroke.getRgb(),width,radius))
    else:
        for shape,info in hits:
            geom.shape(shape,fill,stroke,width)
    return True
