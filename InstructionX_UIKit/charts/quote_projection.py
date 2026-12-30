# -*- coding: utf-8 -*-
"""量价线性投影。复用同一批次的颜色和笔宽，按原顺序保留每一根线。"""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath

from ..theme import T
from .primitives import Shape, ink


class Projector:
    """普通数值轴的屏幕变换。非线性轴、开收短线仍使用通用画法。"""

    def __init__(self, opt, axis, plot, quantity):
        self.quantity = quantity
        self.top = plot.top()
        self.bottom = plot.bottom()
        self.extent = self.top-self.bottom
        self.start,self.span = axis.vmin,axis.vmax-axis.vmin
        self.zero = axis.map(0,self.bottom,self.top)
        style = opt.get("itemStyle") or {}
        hollow = opt.get("hollow",False)
        wick = opt.get("wickWidth",1.2)
        self.wicks = opt.get("upperWickWidth",wick), opt.get("lowerWickWidth",wick)
        self.stroke = style.get("borderWidth",1.)
        self.pens = {}
        for up,label,token in ((True,"colorUp","color.danger"),(False,"colorDown","color.success")):
            color = ink(opt.get(label),T(token),.72 if quantity else style.get("opacity",1.))
            border = ink(style.get("borderColor"),color)
            empty = hollow=="both" or up and hollow in (True,"up") or not up and hollow=="down"
            self.pens[up] = (None if empty and not quantity else color,border)

    def build(self,batch):
        items,starts,hits = batch.geometry.items,batch.starts,batch.hits
        top,bottom,origin,span,extent = self.top,self.bottom,self.start,self.span,self.extent
        upper,lower = self.wicks
        stroke = self.stroke
        for row in batch.rows:
            starts.append(len(items))
            x,value = row["cx"],row["value"]
            fill,border = self.pens[row["up"]]
            if self.quantity:
                y = bottom+extent*((float(value)-origin)/span)
                width = row["band"]*.65
                box = QRectF(x-width*.5,y,width,max(self.zero-y,1.))
                hits.append(box)
                if value>0. and top-1<box.bottom() and y<bottom+1:
                    path = QPainterPath()
                    path.addRect(box)
                    items.append(Shape(path,fill,None,1.,"round","round"))
                continue
            a,b,low,high = value
            yo = bottom+extent*((float(a)-origin)/span)
            yc = bottom+extent*((float(b)-origin)/span)
            yl = bottom+extent*((float(low)-origin)/span)
            yh = bottom+extent*((float(high)-origin)/span)
            w = row["w"]*.5
            hits.append(QRectF(x-max(.5,w),yh-2,max(1.,2.*w),yl-yh+4.))
            y0,y1 = (yo,yc) if yo<=yc else (yc,yo)
            if upper>0 and y0>yh and y0>top-1 and yh<bottom+1:
                path = QPainterPath()
                path.moveTo(x,yh)
                path.lineTo(x,y0)
                items.append(Shape(path,None,border,float(upper),"round","round"))
            if lower>0 and yl>y1 and yl>top-1 and y1<bottom+1:
                path = QPainterPath()
                path.moveTo(x,y1)
                path.lineTo(x,yl)
                items.append(Shape(path,None,border,float(lower),"round","round"))
            if y1-y0<1.:
                if top-1<y0<bottom+1:
                    path = QPainterPath()
                    path.moveTo(x-w,y0)
                    path.lineTo(x+w,y0)
                    items.append(Shape(path,None,border,max(1.,stroke),"round","round"))
            elif y1>top-1 and y0<bottom+1:
                path = QPainterPath()
                path.addRect(x-w,y0,w*2.,y1-y0)
                items.append(Shape(path,fill,border,float(stroke),"round","round"))
