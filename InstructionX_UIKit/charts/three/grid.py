# -*- coding: utf-8 -*-
"""三维参考网格。按真实相机选择背面，正对坐标平面时不画重合的侧面。"""

import numpy as np
from PySide6.QtGui import QColor

from ...theme import T
from .geometry import Batch


def _plane(bounds, axis, side, count):
    low,high = np.asarray(bounds,float)
    a,b = (i for i in range(3) if i!=axis)
    if low[a]>=high[a] or low[b]>=high[b]:
        return None
    # 同一平面内的两组线必须各自贯穿另一个维度，法向坐标全程不变。
    n = count+1
    vertices = np.tile(low,(2*n,2,1))
    vertices[:,:,axis] = bounds[side,axis]
    for i,(along,across) in enumerate(((a,b),(b,a))):
        part = vertices[i*n:(i+1)*n]
        part[:,:,across] = np.linspace(low[across],high[across],n)[:,None]
        part[:,1,along] = high[along]
    soft = np.array(QColor(T("color.border")).getRgbF())
    ink = np.array(QColor(T("color.text.secondary")).getRgbF())
    colors = np.tile(.91*soft+.09*ink,(2*n,1))
    boundary = [0,n-1,n,2*n-1]
    colors[boundary] = .69*soft+.31*ink
    widths = np.ones(2*n)
    widths[boundary] = 1.2
    return Batch("line",vertices,colors,np.arange(2*n),widths,
                 meta=dict(plane=(axis,side), pickable=False))


class BoxGrid:
    """六面各自驻留。相机过轴时只切换投绘批次，无需重建网格或数据系列。"""

    def __init__(self, bounds, count=6):
        self.bounds = np.array(bounds,dtype=float)
        self.planes = {}
        for axis in range(3):
            for side in range(1 if bounds[0,axis]==bounds[1,axis] else 2):
                batch = _plane(self.bounds,axis,side,count)
                if batch:
                    self.planes[(axis,side)] = batch

    def active(self, projection):
        q = projection
        direction = q.basis[2]
        eye = q.pivot + direction / (q.p*q.scale) if q.p else None
        for axis,d in enumerate(direction):
            lo, hi = self.bounds[:,axis]
            if eye is None:
                if abs(d)<1.e-8:
                    continue
                side = int(d<0)
            elif eye[axis]>hi:
                side = 0
            elif eye[axis]<lo:
                side = 1
            else:
                # 视点在两边界之间时，任一侧板都会把视线挡在数据前方。
                continue
            key = axis,0 if lo==hi else side
            if key in self.planes:
                yield key

    def batches(self, projection, all_faces=False):
        for key in self.planes if all_faces else self.active(projection):
            yield (-1,2*key[0]+key[1]),self.planes[key]


def _corners(axis):
    """每条轴有四个候选边，以投影后的包围盒外轮廓确定标注位置。"""
    from itertools import product
    others = [i for i in range(3) if i!=axis]
    for sides in product((0,1), repeat=2):
        fixed = dict(zip(others,sides))
        yield tuple(fixed.get(i,0) for i in range(3))


def _edges(q, active):
    indices = np.arange(3)
    center = q.project(q.origin)[:2]
    from itertools import product
    corners = q.project(np.array(list(product(*q.bounds.T))))[:,:2]
    for axis in range(3):
        if not any(axis!=face for face,_ in active) or np.linalg.norm(q.basis[:2,axis])<1e-8:
            continue
        choices = []
        for corner in _corners(axis):
            start = q.bounds[corner,indices]
            end = start.copy()
            end[axis] = q.bounds[1,axis]
            a,b = q.project([start,end])[:,:2]
            length = np.linalg.norm(b-a)
            if not np.isfinite(length) or length < 12.:
                continue
            direction = (b-a)/length
            normal = np.array([-direction[1],direction[0]])
            middle = (a+b)*.5
            if normal @ (middle-center)<0:
                normal *= -1
            if np.max((corners-middle) @ normal)>1.e-5:
                continue
            # Z 总在可见竖边，水平轴优先下侧，纵轴优先左侧。翻面只换轴所依附的边。
            merit = -normal[0] if axis==2 else normal[1]-normal[0]*.45
            choices.append((merit,(axis,start,end,a,b,normal,length)))
        if choices:
            yield max(choices,key=lambda x:x[0])[1]


def guide_edges(owner,q):
    """仅在透视投影缺少外框的方向上补齐与刻度共线的参照边。"""
    if (not q.p or not owner._grid or not owner._option.get("grid3D",{}).get("show",True)):
        return
    active = tuple(owner._grid.active(q))
    if len(active)>=3:
        return
    if len(active)==1:
        # 正对一面时，近框比远框大。用真实深度边连接两者，避免刻度悬空。
        from itertools import product
        axis,side = active[0]
        across = [i for i in range(3) if i!=axis]
        for i,j in product((0,1),repeat=2):
            point = q.bounds[side].copy()
            point[across] = q.bounds[(i,j),across]
            other = point.copy()
            other[axis] = q.bounds[1-side,axis]
            far,near = q.project([point,other])[:,:2]
            yield far,near
            for dim in across:
                if point[dim]!=q.bounds[0,dim]:
                    continue
                end = other.copy()
                end[dim] = q.bounds[1,dim]
                yield near,q.project(end)[:2]
        return
    for axis,start,end,a,b,out,length in _edges(q,active):
        if not any(start[i]==q.bounds[side,i] and axis!=i for i,side in active):
            yield a,b


def _calibration(owner):
    """同一轴上的所有可见对象共享显示倍率时，刻度换回原始物理量。"""
    transforms = [o.meta.get("axisTransform", {}) for o in owner._visible() if o.batches]
    result = {}
    if transforms:
        for axis, pair in transforms[0].items():
            if all(t.get(axis)==pair for t in transforms):
                result[axis] = pair
    return result


def axis_layout(owner,q,metrics):
    """只返回当前姿态下实际可放置的文字位置。轴名优先，刻度按投影后间隔避让。"""
    from PySide6.QtCore import QRectF
    grid = owner._option.get("grid3D",{})
    if not grid.get("show",True) or not owner._grid:
        return [],[]
    active = tuple(owner._grid.active(q))
    names = grid.get("labels",("X","Y","Z"))
    ticks = grid.get("showTicks", True) and min(q.plot.width(),q.plot.height()) >= 156
    left = 4
    top = 30 if owner._option.get("title") else 2
    bottom = owner.height()-2
    if grid.get("unit") or owner._selected is not None or any(o.meta.get("legend") for o in owner._visible()):
        bottom -= 28
    limit = QRectF(left,top,q.plot.right()-left+6,max(0,bottom-top))
    reserved = [] if owner.navigator.isHidden() else [QRectF(owner.navigator.geometry()).adjusted(-2,-2,2,2)]
    labels,marks = [],[]
    edges = list(_edges(q,active))
    height = metrics.height()+2.

    def place(axis, text, pos, out, gap, name):
        if not text or not np.isfinite(pos).all():
            return False
        w = metrics.horizontalAdvance(text)+4.
        padding = (abs(out[0])*w+abs(out[1])*height)*.5
        center = pos+out*(padding+gap)
        r = QRectF(center[0]-w*.5,center[1]-height*.5,w,height)
        if (not limit.contains(r) or any(b.intersects(r) for b in reserved)):
            return False
        labels.append((axis, name, text, r))
        reserved.append(r.adjusted(-3,-1,3,1))
        return True

    for axis,start,end,a,b,out,length in edges:
        if axis >= len(names) or not names[axis]:
            continue
        name = str(names[axis])
        for t in ((.5,.32,.68,.16,.84) if axis!=2 else (1.,.88,.74,.5,.25)):
            anchor = (1-t)*a+t*b
            if place(axis,name,anchor,out,6.,True):
                break
    if not ticks:
        return labels, marks
    transforms = _calibration(owner)
    for axis,start,end,a,b,out,length in edges:
        if length<62:
            continue
        for k in (0,6,2,4,1,5,3):
            if length<220 and k in (1,3,5):
                continue
            point = start+(end-start)*(k/6)
            base, factor = transforms.get(axis,(0.,1.))
            value = base + (point[axis]-base)/factor
            span = (end[axis]-start[axis])/factor
            text = "0" if abs(value)<span*1e-12 else f"{value:.3g}"
            if abs(value)>span*10.:
                text = np.format_float_positional(value,precision=max(0,1-int(np.floor(np.log10(span)))),trim="-")
            pos = q.project(point)[:2]
            if place(axis,text,pos,out,6.,False):
                marks.append((pos,pos+out*4.))
    return labels,marks
