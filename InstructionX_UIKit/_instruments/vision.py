# -*- coding: utf-8 -*-
"""宿主已经投影到视口的二维视景。没有地理数据、相机解算或外部回调。"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPolygonF


def _color(value):
    if not isinstance(value, str) or not QColor.isValidColorName(value):
        raise ValueError("视景颜色需要有效的 Qt 颜色字符串")
    return value


def _point(pair):
    x, y = pair
    if (type(x) not in (int, float) or type(y) not in (int, float)
            or not -1.e7 <= x <= 1.e7 or not -1.e7 <= y <= 1.e7):
        raise ValueError("投影坐标必须是有限逻辑像素")
    return x, y


def _brush(fill):
    if isinstance(fill, str):
        return _color(fill)
    start, end, c0, c1 = fill
    a, b = _point(start), _point(end)
    if a == b:
        raise ValueError("渐变的两端不能重合")
    return a, b, _color(c0), _color(c1)


@dataclass(frozen=True, slots=True)
class ProjectedScene:
    """已投影的外部视景，按传入顺序绘制实色或线性渐变的简单多边形。

    size 使用逻辑像素，dpr 与请求一致。background 为不透明颜色字符串。
    polygons 各项为 (顶点序列, 填充, 不透明度)，顶点是以图面左上角为原点的 (x, y)。
    填充可用颜色字符串，或 (起点, 终点, 起始颜色, 结束颜色)。不透明度为 0 至 1。
    """

    size: tuple[int, int]
    dpr: float
    background: str
    polygons: tuple

    def __post_init__(self):
        size = tuple(self.size)
        if len(size) != 2 or not all(type(n) is int and n > 0 for n in size):
            raise ValueError("图面尺寸需要两个正整数")
        if type(self.dpr) not in (int, float) or self.dpr <= 0 or not isfinite(self.dpr):
            raise ValueError("设备像素比必须为正数")
        if QColor(_color(self.background)).alpha() != 255:
            raise ValueError("视景底色必须不透明")
        layers = []
        previous = None
        for points, fill, opacity in self.polygons:
            if type(opacity) not in (int, float) or not 0 <= opacity <= 1:
                raise ValueError("视景不透明度必须为零至一之间的数值")
            # 相邻填色可共用不可变轮廓。生成器复用的可变缓冲区仍需逐层冻结。
            if previous is None or points is not previous:
                coords = tuple(_point(pt) for pt in points)
                if len(coords) < 3:
                    raise ValueError("多边形至少需要三个顶点")
                previous = points if type(points) is tuple and all(type(pt) is tuple for pt in points) else None
            layers.append((coords, _brush(fill), opacity))
        if not layers:
            raise ValueError("未提供视景图形时应返回无图状态")
        object.__setattr__(self, "size", size)
        object.__setattr__(self, "polygons", tuple(layers))


def raster_scene(scene):
    """软件后端按同一顺序、原始设备分辨率和逻辑像素坐标生成图面。"""
    image = QImage(*(round(n*scene.dpr) for n in scene.size), QImage.Format_ARGB32_Premultiplied)
    if image.isNull():
        raise ValueError("无法分配视景图面")
    image.setDevicePixelRatio(scene.dpr)
    image.fill(QColor(scene.background))
    with QPainter(image) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for points, fill, opacity in scene.polygons:
            if isinstance(fill, str):
                brush = QColor(fill)
            else:
                start, end, c0, c1 = fill
                brush = QLinearGradient(QPointF(*start), QPointF(*end))
                brush.setColorAt(0, QColor(c0))
                brush.setColorAt(1, QColor(c1))
            p.setBrush(brush)
            p.setOpacity(opacity)
            p.drawPolygon(QPolygonF([QPointF(*pt) for pt in points]))
    return image
