# -*- coding: utf-8 -*-
"""高密度量价列。原始分箱用于读数，设备实例保持影线、十字线和实体的顺序。"""

from operator import itemgetter

import numpy as np
from PySide6.QtCore import QRectF

from .quote_projection import Projector
from .tile_rhi import Tiles,emit


class Boxes:
    """与兼容布局严格相同的逻辑命中范围。"""

    def __init__(self,x,y,w,h):
        self.x,self.y,self.w,self.h = x,y,w,h

    def __len__(self):
        return len(self.x)

    def __getitem__(self,i):
        return QRectF(self.x[i],self.y[i],self.w[i],self.h[i])


def _price(pens,x,values,up,width):
    border = np.asarray([pens.pens[u][1].getRgb() for u in (False,True)],np.uint8)[up]
    fill = np.asarray([pens.pens[u][0].getRgb() if pens.pens[u][0] is not None else (0,0,0,0)
                       for u in (False,True)],np.uint8)[up]
    yo,yc,yl,yh = values.T
    y0,y1 = np.minimum(yo,yc),np.maximum(yo,yc)
    upper,lower = pens.wicks
    top,bottom = pens.top-1.,pens.bottom+1.
    show_top = (upper>0)&(y0>yh)&(y0>top)&(yh<bottom)
    show_bottom = (lower>0)&(yl>y1)&(yl>top)&(y1<bottom)
    upper_line = Tiles(x,(y0+yh)*.5,0.,(y0-yh)*.5,0,border,upper,-3.)
    lower_line = Tiles(x,(y1+yl)*.5,0.,(yl-y1)*.5,0,border,lower,-3.)
    line = y1-y0<1.
    show_body = (y0<bottom)&np.where(line,y0>top,y1>top)
    body = Tiles(x,np.where(line,y0,(y1+y0)*.5),width*.5,np.where(line,0.,(y1-y0)*.5),
                 fill,border,np.where(line,max(1.,pens.stroke),pens.stroke),np.where(line,-3.,0.))
    visible = np.column_stack((show_top,show_bottom,show_body))
    body.buffer = np.stack([upper_line.buffer,lower_line.buffer,body.buffer],axis=1)[visible]
    body.ids = range(len(body.buffer))
    return body,Boxes(x-np.maximum(.5,width*.5),yh-2.,np.maximum(1.,width),yl-yh+4.)


def assemble(layer,geom,quantity):
    from .quote_batches import _HitRows
    groups = layer._quote_groups
    if (len(groups)<512 or not hasattr(getattr(layer.chart,"_viewport",None),"field_passes")):
        return False
    n = len(groups)
    def column(name,kind=float):
        return np.fromiter(map(itemgetter(name),groups),kind,n)

    pens = Projector(layer.opt,layer._coord.y_axis,geom.plot,quantity)
    x,up = column("cx"),column("up",bool).astype(np.intp)
    values = (column("value") if quantity
              else np.asarray(list(map(itemgetter("value"),groups)),dtype=float))
    y = pens.bottom+pens.extent*((values-pens.start)/pens.span)
    if not np.isfinite(y).all() or np.max(np.abs(y))>1.e5:
        return False
    if quantity:
        w,h = column("band")*.65,np.maximum(pens.zero-y,1.)
        boxes = Boxes(x-w*.5,y,w,h)
        mask = (values>0.)&(y+h>pens.top-1.)&(y<pens.bottom+1.)
        colors = np.asarray([pens.pens[u][0].getRgb() for u in (False,True)],np.uint8)
        tiles = Tiles(x[mask],(y+h*.5)[mask],w[mask]*.5,h[mask]*.5,colors[up[mask]],0,0.,0.)
    else:
        tiles,boxes = _price(pens,x,y,up,column("w"))
    layer._quote_batches = None
    layer._hits = _HitRows(layer,boxes)
    if len(tiles.buffer):
        emit(layer,geom,tiles)
    return True
