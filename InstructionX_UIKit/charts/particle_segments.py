# -*- coding: utf-8 -*-
"""按原始数据的轨迹和分段顺序批量提交尾迹、箭头和端点。"""

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor

from ..theme import T
from .primitives import ink
from .trail_rhi import Segments, emit, project, records


class ParticleHits(Segments):
    def __init__(self,a,b,radius,source,identities,name,now,colors):
        self.colors = colors
        super().__init__(a,b,8.,radius)
        self.source,self.identities,self.name,self.now = source,identities,name,now

    def info(self,i):
        identity,head = self.identities[i]
        index,t,x,y,epoch,*_ = self.source[i]
        return dict(series=self.name,dataIndex=index,index=index,value=[x,y],pos=QPointF(*self.b[i]),
                    color=QColor(*self.colors[i].tolist()),particleId=identity,generation=epoch,time=t,age=self.now-t,head=head,
                    rawValue=[identity,t,x,y])


def draw(layer,geom):
    opt,now = layer.opt,layer.now
    palette = layer.chart.palette()
    style = opt.get("lineStyle") or {}
    width = style.get("width",2.)
    radius = opt.get("headSize",7.)*.5
    source,identities,starts,heads,groups,singles = [],[],[],[],[],[]
    colors,spans = [],[]
    for k,(identity,parts) in enumerate(layer.paths.items()):
        base = ink(style.get("color"),palette[k%len(palette)],style.get("opacity",1.))
        colors.append(base.getRgbF())
        spans.append(opt.get("lifetime",max(1.e-12,now-parts[0][0][1])))
        for part in parts:
            starts.append(len(source))
            if len(part)==1 and part is not parts[-1]:
                singles.append(len(source))
            source.extend(part)
            groups.extend([k]*len(part))
            identities.extend([(identity,False)]*len(part))
        heads.append(len(source)-1)
        identities[-1] = (identity,True)
    if not source:
        return
    data = np.array([entry[1:4] for entry in source],dtype=float)
    b = project(layer._coord,data[:,1:])
    a = np.roll(b,1,axis=0)
    a[starts] = b[starts]
    group = np.asarray(groups)
    base = np.asarray(colors)
    age = np.clip((now-data[:,0])/np.asarray(spans)[group],0.,1.)
    rgba = base[group]
    if opt.get("ageColor"):
        rgba += (np.asarray(ink(opt["ageColor"]).getRgbF())-rgba)*age[:,None]
    else:
        rgba[:,3] *= .12+.88*(1.-age)
    rgba = np.rint(rgba*255.).astype(np.uint8)
    line = records(a,b,rgba,width)
    valid = np.any(a!=b,axis=1)
    if singles:
        # 孤立且不在轨迹头部的点仍保留它自己的年龄颜色。
        line[singles,5] = radius*1.4
        valid[singles] = True
    head = np.asarray(heads)
    colors_at_hit = rgba.copy()
    colors_at_hit[head] = np.rint(base*255.).astype(np.uint8)
    layer._hits = ParticleHits(a,b,max(4.,radius),source,identities,layer.name,now,colors_at_hit)
    offsets = np.cumsum(valid)[head]
    centers = b[head]
    dots = records(centers,centers,np.rint(base*255.).astype(np.uint8),radius*2.)
    outline = records(centers,centers,ink(T("color.bg.elevated")).getRgb(),radius*2.+1.,
                      -max(0.,radius-.5))
    inserts = [dots,outline]
    visible = np.ones((len(head),2),bool)
    if opt.get("showDirection",True):
        arrows = line[head].copy()
        arrows[:,6] = opt.get("arrowSize",7.)
        inserts.insert(0,arrows)
        visible = np.column_stack((np.hypot(arrows[:,2],arrows[:,3])>=1.e-6,visible))
    places = np.repeat(offsets,len(inserts))[visible.ravel()]
    glyphs = np.stack(inserts,axis=1)[visible]
    emit(layer,geom,np.insert(line[valid],places,glyphs,axis=0))
