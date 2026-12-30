# -*- coding: utf-8 -*-
"""三维测点的屏幕矩形查询。以投影中心为准，保留源行、源 ID 和版本。"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
import numpy as np

from ...theme import T
from .callouts import Visibility


def _point_cover(batch, screen, points, span):
    """按屏幕格分组查询遮挡，避免构造候选点数乘源点数的全量矩阵。"""
    blocked = np.zeros(len(points),dtype=bool)
    radius = np.broadcast_to(batch.width,(len(screen),))*.5
    solid = ((batch.colors[:,3]>=.9999) & (radius>0) &
             np.isfinite(screen).all(axis=1) & (abs(screen[:,2])<=span))
    if not solid.any():
        return blocked
    r = float(radius[solid].max())
    # 小量点直接测距；大量点按物理投影范围缩小候选集。
    n = min(64.,max(8.,r*2))
    if len(points)*len(screen)<=65536:
        starts = [np.arange(len(points))]
    else:
        bins = np.floor(points[:,:2]/n)
        order = np.lexsort(bins.T)
        cuts = np.flatnonzero(np.any(np.diff(bins[order],axis=0),axis=1))+1
        starts = np.split(order,cuts)
    x,y,z = screen.T
    by_x = np.flatnonzero(solid)
    by_x = by_x[x[by_x].argsort()]
    sorted_x = x[by_x]
    shape = batch.meta.get("symbol")
    # 深度误差随包围体缩放。半透明图元不屏蔽后方测点。
    epsilon = span*1.e-7
    for target in starts:
        lo = points[target].min(axis=0)
        hi = points[target].max(axis=0)
        first = np.searchsorted(sorted_x,lo[0]-r)
        last = np.searchsorted(sorted_x,hi[0]+r,side="right")
        idx = by_x[first:last]
        idx = idx[(z[idx]>lo[2]+epsilon) & (y[idx]>=lo[1]-r) & (y[idx]<=hi[1]+r)]
        if not len(idx):
            continue
        # 先测前排，深度重复或完全重合时保持临时存储有界。
        idx = idx[np.argsort(-z[idx])]
        for start in range(0,len(idx),512):
            rows = idx[start:start+512]
            keep = target[~blocked[target]]
            if not len(keep):
                break
            for b in range(0,len(keep),512):
                subset = keep[b:b+512]
                a = points[subset,None,:]
                closer = z[rows] > a[:,:,2]+epsilon
                if not closer.any():
                    continue
                dx = abs(a[:,:,0]-x[rows])
                dy = abs(a[:,:,1]-y[rows])
                if shape=="square":
                    inside = np.maximum(dx,dy)<=radius[rows]
                elif shape=="diamond":
                    inside = dx+dy<=radius[rows]
                else:
                    inside = dx*dx+dy*dy<=radius[rows]**2
                blocked[subset] |= (closer & inside).any(axis=1)
    return blocked


def points_in_rect(owner, rect, through, series):
    from ..frames import _index
    q = owner.projection()
    area = q.plot.intersected(QRectF(rect).normalized())
    if area.isEmpty():
        return []
    target = _index(owner,series) if series is not None else None
    visible = owner._visible()
    batches = [o for o in visible if o.kind=="scatter3D" and o.batches and
               (series is None or o.index==target)]
    if not batches:
        return []
    opaque = None if through else Visibility(owner,q,points=False)
    rays = [o.meta["rays"] for o in visible if "rays" in o.meta] if not through else []
    clouds = []
    if not through:
        for obj in visible:
            for b in obj.batches:
                if b.kind=="point" and b.meta.get("pickable",True) and len(b.vertices):
                    clouds.append((b,q.project(b.vertices[:,0])))
    hits = []
    for obj in batches:
        batch = obj.batches[0]
        screen = next((v for b,v in clouds if b is batch),None)
        if screen is None:
            screen = q.project(batch.vertices[:,0])
        x,y,d = screen.T
        selected = np.flatnonzero((x>=area.left()) & (x<=area.right()) &
                                  (y>=area.top()) & (y<=area.bottom()) &
                                  (abs(d)<=q.span) & (batch.width>0) & (batch.colors[:,3]>0))
        for layer,projected in clouds:
            if not len(selected):
                break
            selected = selected[~_point_cover(layer,projected,screen[selected],q.span)]
        if len(selected) and opaque and opaque.layers:
            selected = [i for i in selected if opaque.visible(screen[i])]
        index = obj.meta.get("sourceIndex",obj.index)
        version = owner._frames.version(index)
        for i in selected:
            if rays:
                pos = QPointF(x[i],y[i])
                if any((probe:=ray.pick(q,pos,d[i])) is not None and probe["opacity"]>=ray.stop
                       for ray in rays):
                    continue
            key = batch.ids[i]
            hits.append(dict(series=obj.name,seriesIndex=obj.index,dataIndex=int(batch.meta["rows"][i]),
                             id=key.item() if isinstance(key,np.generic) else key,
                             world=batch.vertices[i,0].tolist(),depth=float(d[i]),
                             value=None if batch.values is None else float(batch.values[i]),
                             primitive="point",revision=version,cameraRevision=owner.camera.revision,
                             sourceGeneration=owner._frames.source_generation(index),geometryRevision=owner._geometry_version))
    return hits


class Marquee:
    """框选仅产生一次结果，释放前不重复扫描原始点。"""

    def __init__(self, start, through):
        self.start = self.end = QPointF(start)
        self.through = through
        self.dragged = False

    def move(self, pos):
        self.end = QPointF(pos)
        self.dragged = self.dragged or (self.end-self.start).manhattanLength()>=4

    def rect(self):
        return QRectF(self.start,self.end).normalized()


def selection_overlay(owner, painter, q):
    drag = owner._marquee
    if not drag and not owner._brush_points:
        return
    painter.save()
    painter.setClipRect(q.plot)
    color = QColor(T("color.primary"))
    if drag:
        painter.setPen(QPen(color,1.,Qt.DashLine))
        color.setAlphaF(.12)
        painter.setBrush(color)
        painter.drawRect(drag.rect())
    else:
        painter.setPen(QPen(color,1.5))
        painter.setBrush(Qt.NoBrush)
        for pos in owner._brush_points:
            painter.drawEllipse(pos,7.,7.)
    painter.restore()
