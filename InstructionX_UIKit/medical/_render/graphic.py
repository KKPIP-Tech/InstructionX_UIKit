# -*- coding: utf-8 -*-
"""将图形的原始坐标轴逐点变换到屏幕，支持非方形像素与镜像。"""

from math import cos, pi, sin

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPolygonF


def path(kind, points, project):
    if kind == "CIRCLE" and len(points) == 2:
        center = QPointF(*points[0])
        dx = QPointF(*points[1])-center
        dy = QPointF(-dx.y(), dx.x())
    elif kind == "ELLIPSE" and len(points) == 4:
        a, b, c, d = (QPointF(*v) for v in points)
        center, dx, dy = (a+b)*.5, (b-a)*.5, (d-c)*.5
    else:
        return QPolygonF([project(*v) for v in points])
    return QPolygonF([project(*(center+dx*cos(i*pi/90)+dy*sin(i*pi/90)).toTuple())
                      for i in range(181)])
