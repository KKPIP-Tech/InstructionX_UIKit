# -*- coding: utf-8 -*-
"""在屏幕空间为节点和等高线标注排版，避免把背面的文字画到可见曲面上。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF

from .picking import _weights


class Visibility:
    """单次重绘内共享投影。候选点才计算重心，透明部分不遮蔽后方标注。"""

    def __init__(self, owner, projection, *, points=True):
        self.q = projection
        self.layers = []
        for obj in owner._visible():
            for batch in obj.batches:
                if not points and batch.kind=="point":
                    continue
                if not batch.meta.get("pickable", True) or not len(batch.vertices):
                    continue
                if not np.any(batch.colors[...,3] >= .9999):
                    continue
                screen = projection.project(batch.vertices)
                half = 0. if batch.kind == "triangle" else np.asarray(batch.width)*.5
                lo = screen.min(axis=1)
                hi = screen.max(axis=1)
                self.layers.append((batch, screen, lo[:,0]-half, hi[:,0]+half,
                                    lo[:,1]-half, hi[:,1]+half, hi[:,2]))

    def visible(self, point):
        x,y,d = point
        q = self.q
        if not np.isfinite(point).all() or not q.plot.contains(QPointF(x,y)) or abs(d)>q.span:
            return False
        # 仅消除同面的计算噪声，不以固定世界单位截断小量程标量场。
        threshold = d + q.span*1.e-7
        for batch, screen, x0, x1, y0, y1, near in self.layers:
            candidates = np.flatnonzero((near>threshold) & (x>=x0) & (x<=x1) & (y>=y0) & (y<=y1))
            if not len(candidates):
                continue
            idx, weights = _weights(batch, screen[candidates], (x,y), 0., subset=candidates)
            if not len(idx):
                continue
            rows = candidates[idx]
            depths = screen[rows,:,2]
            if weights is None:
                weights = np.ones_like(depths)
            elif q.p:
                weights /= 1.-q.p*depths
                weights /= weights.sum(axis=1,keepdims=True)
            depth = np.sum(depths*weights,axis=1)
            rgba = batch.colors[rows]
            alpha = rgba[:,3] if rgba.ndim==2 else np.sum(rgba[:,:,3]*weights,axis=1)
            solid = (depth>threshold) & (depth<=q.span) & (alpha>=.9999)
            if not solid.any():
                continue
            section = batch.meta.get("slice")
            if section is None:
                return False
            for z in depth[solid]:
                probe = section.volume.probe(q.unproject(x,y,z),section.method)
                if probe is not None and section.scale.color(probe["value"]).alpha()==255:
                    return False
        return True


def callouts(owner, q, metrics, axis_labels):
    """先安排选中圈，再从前向后排布标注。轴刻度、导航器和节点本身均留空。"""
    visible = owner._visible()
    if not owner._selected and not any(o.meta.get("labels") for o in visible):
        return None, []
    test = Visibility(owner,q)
    marked = [r.adjusted(-2,-2,2,2) for _,_,_,r in axis_labels]
    if not owner.navigator.isHidden():
        marked.append(QRectF(owner.navigator.geometry()).adjusted(-2,-2,2,2))
    selected = None
    if owner._selected:
        point = q.project(owner._selected["world"])
        if test.visible(point):
            selected = QPointF(*point[:2])
            marked.append(QRectF(selected.x()-10,selected.y()-10,20,20))
    candidates = []
    for obj in visible:
        labels = obj.meta.get("labels")
        if not labels:
            continue
        points, text = zip(*labels)
        projected = q.project(points)
        radii = obj.meta.get("labelRadii")
        for i, (x,y,d) in enumerate(projected):
            if not text[i] or not q.plot.contains(QPointF(x,y)):
                continue
            radius = radii[i] if radii is not None else None
            if radius is not None and radius<=0:
                continue
            candidates.append((d,x,y,str(text[i]),radius))
    height = metrics.height()+4.
    notes = []
    for d,x,y,text,radius in sorted(candidates,key=lambda row:-row[0]):
        width = metrics.horizontalAdvance(text)+8.
        if width>q.plot.width():
            continue
        if radius is not None:
            gap = radius+4.
            offsets = ((0.,-gap-height*.5), (0.,gap+height*.5),
                       (gap+width*.5,0.), (-gap-width*.5,0.))
        else:
            offsets = ((0.,0.),)
        for dx,dy in offsets:
            rect = QRectF(x+dx-width*.5,y+dy-height*.5,width,height)
            if not q.plot.contains(rect) or any(r.intersects(rect) for r in marked):
                continue
            if not test.visible((x,y,d)):
                break
            marked.append(rect.adjusted(-2,-2,2,2))
            notes.append((rect,text))
            break
    return selected, notes
