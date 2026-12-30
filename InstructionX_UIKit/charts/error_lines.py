# -*- coding: utf-8 -*-
"""批绘同笔型的数值误差棒。每个源行的竖线、两个端帽与中心依次合成。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from .axes import AxisModel, GridCoord
from .primitives import ink, rectangle
from .trail_rhi import emit, records


def draw(layer,geom,style,cap,size,symbol):
    c,p = layer._coord,geom.plot
    x,y = c.x_axis,c.y_axis
    data = layer.opt.get("data")
    width = float(style.get("width",1.5))
    if (not isinstance(data,np.ndarray) or data.ndim!=2 or data.shape[1]!=4
            or data.dtype.kind not in "iuf" or len(data)<64
            or style.get("cap","round")!="round" or style.get("type","solid")!="solid"
            or width<=0 or symbol not in ("circle","none")
            or type(c).map_point is not GridCoord.map_point or type(x) is not AxisModel
            or type(y) is not AxisModel or y.type!="value" or y.vmax==y.vmin
            or getattr(getattr(layer.chart,"_viewport",None),"field_passes",None) is None):
        return False
    a = data.astype(float,copy=False)
    if not np.isfinite(a).all() or (a[:,2]==a[:,3]).any():
        return False
    if x.type=="category" and x._band_count()>0:
        px = p.left()+(p.right()-p.left())/x._band_count()*(np.trunc(a[:,0])-x.window_offset()+.5)
    elif x.type=="value" and x.vmax!=x.vmin:
        px = p.left()+(p.right()-p.left())*((a[:,0]-x.vmin)/(x.vmax-x.vmin))
    else:
        return False
    pos,lo,hi = (p.bottom()+(p.top()-p.bottom())*((a[:,1:]-y.vmin)/(y.vmax-y.vmin))).T
    if np.max(np.abs((px,pos,lo,hi)))>1.e5:
        return False
    color = ink((layer.opt.get("itemStyle") or {}).get("color"),layer.color())
    stroke = ink(style.get("color"),color,style.get("opacity",1.)).getRgb()
    ends = np.column_stack((px,hi)),np.column_stack((px,lo))
    blocks = [records(*ends,stroke,width)]
    if cap:
        delta = np.array([cap,0.])
        for q in ends:
            blocks.append(records(q-delta,q+delta,stroke,width))
    if size and symbol=="circle":
        center = np.column_stack((px,pos))
        blocks.append(records(center,center,color.getRgb(),size*2.))
    emit(layer,geom,np.stack(blocks,axis=1).reshape(-1,7))
    pad = max(size+2,cap)
    desc,count = layer.opt.get("definition",""),layer.opt.get("sampleCount")
    for i,(u,v,h,l) in enumerate(zip(px.tolist(),pos.tolist(),hi.tolist(),lo.tolist())):
        t,mid,lower,upper = data[i]
        box = QRectF(u-pad,h-size-2,pad*2,l-h+2*size+4)
        layer.hit(rectangle(box),i,mid,QPointF(u,v),low=lower,high=upper,center=mid,color=color,x=t,
                  id=i,definition=desc,sampleCount=count)
        layer._points[i] = layer._hits[-1][1]
    return True
