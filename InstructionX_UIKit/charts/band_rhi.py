# -*- coding: utf-8 -*-
"""密集区间带。以相同采样行连接两条边，设备端实例不跨断点。"""

import numpy as np
from PySide6.QtGui import QColor,QRhiVertexInputAttribute as Attr

from .primitives import Geometry,ink
from .vector_rhi import ArrowPlane,ArrowPass


class BandPlane(ArrowPlane):
    def instances(self):
        return self.arrows.buffer


class BandPass(ArrowPass):
    stride = 32
    program = fragment = "band"
    extra_format = Attr.Format.Float


class Band:
    head = False
    width = 0.

    def __init__(self,strips,buffer,fill,styles):
        self.strips,self.buffer,self.fill,self.styles = strips,buffer,fill,styles
        self.ids = range(len(buffer))

    def draw(self,g):
        from .canvas_paths import array_painter_path
        for x,top,low in self.strips:
            area = array_painter_path(np.concatenate((x,x[::-1])),np.concatenate((top,low[::-1])))
            area.closeSubpath()
            g.shape(area,self.fill)
            for ys,(color,width) in zip((top,low),self.styles):
                if width:
                    g.shape(array_painter_path(x,ys),stroke=color,width=width)


def _plane(layer,plot,fill,line):
    data = layer._rows
    if (not isinstance(fill,QColor) or len(data)<1024 or len(data.runs)>64
            or not hasattr(getattr(layer.chart,"_viewport",None),"field_passes")):
        return
    styles = []
    for name in ("upperLineStyle","lowerLineStyle"):
        style = {**line,**(layer.opt.get(name) or {})}
        width = max(0.,float(style.get("width",1.5))) if style.get("show",True) else 0.
        color = ink(style.get("color"),layer.color(),style.get("opacity",1.))
        if width and (style.get("type","solid")!="solid" or style.get("join","round")!="round"
                      or style.get("cap","round")!="round" or color.alpha()!=255):
            return
        styles.append((color,width))
    margin = max(w for _,w in styles)+2.
    strips = []
    count = 0
    y_axis = layer._coord.y_axis
    reverse_y = y_axis.vmax < y_axis.vmin
    for run in data.runs:
        if len(run)<2:
            return
        key = slice(run[0],run[-1]+1) if run[-1]-run[0]+1==len(run) else np.asarray(run,np.intp)
        x = data.px[key]
        # 设备裁剪使用递增的屏幕横坐标。不能按降序数组二分或跳过跨窗区间。
        reverse_x = x[-1] < x[0]
        if reverse_x:
            x = x[::-1]
        if x[-1]<plot.left()-margin or x[0]>plot.right()+margin:
            continue
        first,last = x.searchsorted([plot.left()-margin,plot.right()+margin])
        visible = slice(max(0,first-1),last+1)
        top, low = data.top[key], data.bottom[key]
        if reverse_x:
            top, low = top[::-1], low[::-1]
        x, top, low = x[visible], top[visible], low[visible]
        if (len(x)<2 or (x[1:]<=x[:-1]).any() or ((top<low) if reverse_y else (low<top)).any()
                or not all(np.max(np.abs(col))<1.e5 for col in (x,top,low))):
            return
        strips.append((x,top,low))
        count += len(x)-1
    if count<512 or count>262144:
        return
    buffer = np.zeros((count*(1+sum(width>0 for _,width in styles)),8),np.float32)
    offset = 0
    for x,top,low in strips:
        n = len(x)-1
        # 只按屏幕顺序排列填充，边线样式始终跟随数值上下界。
        first, last = (low, top) if reverse_y else (top, low)
        for i,(y,color,width) in enumerate(((first,fill,0.),(top,*styles[0]),(low,*styles[1]))):
            if i and not width:
                continue
            block = buffer[offset:offset+n]
            block[:,0],block[:,1] = x[:-1],y[:-1]
            block[:,2],block[:,3] = x[1:],y[1:]
            block.view(np.uint8)[:,16:20] = color.getRgb()
            if width:
                block[:,7] = width
            else:
                block[:,5],block[:,6] = last[:-1],last[1:]
            offset += n
    return BandPlane(layer._series_index,Band(strips,buffer,fill,styles),plot,layer.chart.devicePixelRatioF())


class DeviceBand(Geometry):
    """快照和导出按原始投影及样式重建，避免引入光栅缩放或双层绘制。"""

    def __init__(self,plot,plane):
        super().__init__(plot)
        self.items.append(plane)

    def reference(self,painter):
        g = Geometry(self.plot)
        self.items[0].arrows.draw(g)
        g.reference(painter)


def apply(layer,geom,fill,line):
    plane = _plane(layer,geom.plot,fill,line)
    if plane is None:
        return False
    layer._geometry = DeviceBand(geom.plot,plane)
    return True
