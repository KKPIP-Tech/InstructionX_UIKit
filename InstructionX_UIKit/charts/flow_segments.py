# -*- coding: utf-8 -*-
"""流线分段投影。线、方向和种子按路径顺序合并到同一批。"""

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor

from ..theme import T
from .primitives import ink
from .trail_rhi import Segments, emit, project, records


class FlowHits(Segments):
    def __init__(self,a,b,width,source,paths,name,unit,colors):
        self.colors = colors
        super().__init__(a,b,max(8.,width))
        self.source,self.paths,self.name,self.unit = source,paths,name,unit

    def info(self,i):
        k,j = self.source[i]
        index,identity,seed,xy,speed = self.paths[int(k)]
        return dict(series=self.name,dataIndex=index,index=index,value=float(speed[j]),color=QColor(*self.colors[i].tolist()),
                    pos=QPointF(*((self.a[i]+self.b[i])*.5)),segment=int(j),id=identity,seed=seed,
                    point=xy[j].tolist(),unit=self.unit)


def _ticks(a,b,lengths,distance,plot,spacing):
    """大倍率缩放时仅枚举落在图内的箭头，间隔相位仍从原始路径起点累计。"""
    initial = min(spacing*.5,distance[-1]*.55)
    step = max(2.,spacing)
    if distance[-1]<step*8192:
        return np.arange(initial,np.nextafter(distance[-1],np.inf),step)
    low = np.zeros(len(a))
    high = np.ones(len(a))
    for x,y,left,right in ((a[:,0],b[:,0],plot.left(),plot.right()),
                           (a[:,1],b[:,1],plot.top(),plot.bottom())):
        moving = x!=y
        lo = (left-x)/np.where(moving,y-x,1.)
        hi = (right-x)/np.where(moving,y-x,1.)
        low = np.maximum(low,np.where(moving,np.minimum(lo,hi),0.))
        high = np.minimum(high,np.where(moving,np.maximum(lo,hi),1.))
        high[~moving & ((x<left)|(x>right))] = -1.
    ranges = []
    for i in np.flatnonzero(low<=high):
        base = distance[i]-lengths[i]-initial
        u = max(0.,np.floor((base+low[i]*lengths[i])/step))
        v = np.ceil((base+high[i]*lengths[i])/step)
        if v>=u:
            ranges.append(np.arange(u,v+1.))
    return initial+np.unique(np.concatenate(ranges))*step if ranges else np.array([])


def draw(layer,geom,scale):
    opt,paths = layer.opt,layer.paths
    style = opt.get("lineStyle") or {}
    width = float(style.get("width",1.75))
    size,spacing = opt.get("arrowSize",5.),opt.get("arrowInterval",96.)
    opacity = min(1.,max(0.,float(style.get("opacity",1.))))
    fixed = QColor(style["color"]) if style.get("color") is not None else QColor()
    plot = geom.plot
    blocks,starts,ends,sources,colors = [],[],[],[],[]
    for k,(_,_,seed,xy,speed) in enumerate(paths):
        valid = np.isfinite(xy).all(axis=1) & np.isfinite(speed)
        steps = np.flatnonzero(np.diff(valid,prepend=False,append=False))
        for start,stop in steps.reshape(-1,2):
            if stop-start<2:
                continue
            points = project(layer._coord,xy[start:stop].astype(float,copy=False))
            delta = np.diff(points,axis=0)
            length = np.hypot(*delta.T)
            keep = np.flatnonzero(length>1.e-9)
            if not len(keep):
                continue
            a,b = points[keep],points[keep+1]
            indices = keep+start
            starts.append(a)
            ends.append(b)
            sources.append(np.column_stack((np.full(len(a),k),indices)))
            rgba = scale.rgba((speed[indices]+speed[indices+1])*.5,True)
            if fixed.isValid():
                rgba[:] = fixed.getRgb()
            if opacity!=1.:
                rgba[:,3] = np.rint(rgba[:,3]*opacity)
            colors.append(rgba)
            run = records(a,b,rgba,width)
            if opt.get("showDirection",True):
                lengths = length[keep]
                distance = np.cumsum(lengths)
                ticks = _ticks(a,b,lengths,distance,plot,spacing)
                ticks = ticks[ticks<=distance[-1]]
                which = np.searchsorted(distance,ticks,side="left")
                unit = delta[keep[which]]/lengths[which,None]
                mid = b[which]+unit*(ticks-distance[which])[:,None]
                valid_xy = ((mid[:,0]>=plot.left()) & (mid[:,0]<=plot.right()) &
                            (mid[:,1]>=plot.top()) & (mid[:,1]<=plot.bottom()))
                at,mid,d = which[valid_xy],mid[valid_xy],unit[valid_xy]*size
                if len(at):
                    layer.directions.extend((QPointF(*p),QPointF(*q)) for p,q in zip(mid.tolist(),d.tolist()))
                    heads = records(mid-1.2*d,mid+d,rgba[at],width,size)
                    run = np.insert(run,at+1,heads,axis=0)
            blocks.append(run)
        if seed is not None and opt.get("showSeed",True):
            center = np.asarray([layer._coord.map_point(*seed).toTuple()])
            blocks.append(records(center,center,ink(layer.color()).getRgb(),6.))
            blocks.append(records(center,center,ink(T("color.bg.elevated")).getRgb(),7.,-2.5))
    if sources:
        layer._hits = FlowHits(np.concatenate(starts),np.concatenate(ends),width,
                               np.concatenate(sources),paths,layer.name,opt.get("unit",""),np.concatenate(colors))
    if blocks:
        emit(layer,geom,np.concatenate(blocks))
