# -*- coding: utf-8 -*-
"""在显示坐标中查找最近的笔画，仅返回绘制该笔画的原始端点。"""

from math import inf, isfinite

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPath


def _flatten(points, smooth, step, closed):
    """复用折线绘制的控制点。每一段保留两端样本，阶梯水平段归属其实际高度。"""
    from .series_cartesian import _curve_controls
    xs, ys, left, right = [], [], [], []

    def append(point, a, b):
        xs.append(point.x())
        ys.append(point.y())
        left.append(a)
        right.append(b)

    def run(start, stop):
        a = points[start]
        append(QPointF(float("nan"), float("nan")), start, start)
        append(a, start, start)
        for j in range(start + 1, stop):
            b = points[j]
            i = j - 1
            if step:
                mid = a.x() if step == "start" else b.x() if step == "end" else (a.x()+b.x())*.5
                append(QPointF(mid, a.y()), i, i)
                append(QPointF(mid, b.y()), i, j)
                append(b, j, j)
            elif smooth:
                path = QPainterPath(a)
                path.cubicTo(*_curve_controls(points, i, smooth, start, stop), b)
                polygons = path.toSubpathPolygons()
                if polygons:
                    for pt in list(polygons[0])[1:]:
                        append(pt, i, j)
                else:
                    append(b, i, j)
            else:
                append(b, i, j)
            a = b
        if closed and stop-start > 1:
            append(points[start], stop-1, start)

    first = 0
    for i, pt in enumerate(points):
        if pt is None or not (isfinite(pt.x()) and isfinite(pt.y())):
            if first < i:
                run(first, i)
            first = i+1
    if first < len(points):
        run(first, len(points))
    return np.asarray(xs), np.asarray(ys), np.asarray(left[1:],dtype=np.intp), np.asarray(right[1:],dtype=np.intp)


class Stroke:
    """一个系列只保留当前一帧的屏幕坐标，直接 Canvas 复用现有数组。"""

    def __init__(self, points, *, arrays=False, smooth=False, step=None, closed=False):
        self.source = points
        self.left = self.right = None
        if arrays:
            self.x, self.y = points
        else:
            self.x = np.fromiter((p.x() if p is not None else np.nan for p in points),float)
            self.y = np.fromiter((p.y() if p is not None else np.nan for p in points),float)
        if smooth or step or closed:
            k = .5 if smooth is True else min(1.,max(0.,float(smooth or 0)))
            self.px, self.py, self.left, self.right = _flatten(points, k, step, closed)
        else:
            self.px, self.py = self.x, self.y

    def nearest(self, pos, plot, radius, *, line=True, with_anchor=False):
        """计算点在线段上的投影。NaN 隔开各段，裁剪区外的预留样本不能冒充命中。"""
        x, y = pos.x(), pos.y()
        if not len(self.x) or plot is not None and not plot.contains(pos):
            return None
        distances = (self.x-x)**2 + (self.y-y)**2
        visible = np.isfinite(distances)
        if plot is not None:
            visible &= ((self.x >= plot.left()) & (self.x <= plot.right())
                        & (self.y >= plot.top()) & (self.y <= plot.bottom()))
        distances[~visible] = inf
        best = len(distances)-1-int(distances[::-1].argmin())
        d = distances[best]
        anchor = None
        if line and d > 0 and len(self.px)>1:
            reach = min(radius, float(d)**.5)
            ax, ay = self.px[:-1], self.py[:-1]
            bx, by = self.px[1:], self.py[1:]
            # 先按包围盒筛去离指针较远的笔画，避免逐点进入 Python。
            valid = ((np.minimum(ax,bx) <= x+reach) & (np.maximum(ax,bx) >= x-reach)
                     & (np.minimum(ay,by) <= y+reach) & (np.maximum(ay,by) >= y-reach))
            ids = np.flatnonzero(valid)
            if len(ids):
                dx, dy = bx[ids]-ax[ids], by[ids]-ay[ids]
                vx, vy = x-ax[ids], y-ay[ids]
                size = dx*dx+dy*dy
                t = np.clip(np.divide(vx*dx+vy*dy, size, out=np.zeros_like(dx), where=size>0), 0., 1.)
                delta = (vx-t*dx)**2+(vy-t*dy)**2
                if self.left is None:
                    a, b = ids, ids+1
                else:
                    a, b = self.left[ids], self.right[ids]
                ends = np.where(distances[a] <= distances[b], a, b)
                # 仅接受可见投影。两端都在窗口外也可能有一段穿过视口，
                # 此时保留原始行，提示锚点落在可见笔画上，不构造插值样本。
                if plot is not None:
                    sx, sy = ax[ids]+t*dx, ay[ids]+t*dy
                    delta[(sx < plot.left()) | (sx > plot.right())
                          | (sy < plot.top()) | (sy > plot.bottom())] = inf
                k = int(delta.argmin())
                if delta[k]<d:
                    d, best = delta[k], int(ends[k])
                    if plot is not None and not visible[best]:
                        first, last = int(a[k]), int(b[k])
                        def gap(i):
                            return (self.x[i]-x)**2 + (self.y[i]-y)**2
                        best = first if gap(first) <= gap(last) else last
                        anchor = QPointF(float(sx[k]), float(sy[k]))
        if isfinite(d) and d <= radius**2:
            if with_anchor:
                return float(d), best, anchor
            return float(d), best
        return None
