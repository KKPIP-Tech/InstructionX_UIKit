# -*- coding: utf-8 -*-
"""源像素路径和蒙版。支持精确分段、相对切线和逐层覆盖率合成。"""

from dataclasses import dataclass, field, replace
from math import isfinite
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPainterPathStroker, QTransform

from .edits import identity


def _pair(v):
    a, b = v
    if not all(isfinite(x) for x in (a, b)):
        raise ValueError("路径坐标必须是有限数")
    return a, b


def _add(p, d):
    return p[0]+d[0], p[1]+d[1]


def _sub(a, b):
    return a[0]-b[0], a[1]-b[1]


def _lerp(a, b, t):
    return a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t


@dataclass(frozen=True, slots=True)
class MaskNode:
    """位置和相对切线均以源像素为单位。"""

    point: tuple
    incoming: tuple = (0, 0)
    outgoing: tuple = (0, 0)
    linked: bool = False
    id: str = field(default_factory=identity)

    def __post_init__(self):
        for key in ("point", "incoming", "outgoing"):
            object.__setattr__(self, key, _pair(getattr(self, key)))
        if not self.id:
            raise ValueError("节点须有标识")

    def tangent(self, name, offset):
        if name not in ("incoming", "outgoing"):
            raise ValueError("无效的切线")
        changes = {name: offset}
        if self.linked:
            other = "incoming" if name == "outgoing" else "outgoing"
            changes[other] = -offset[0], -offset[1]
        return replace(self, **changes)


@dataclass(frozen=True, slots=True)
class MediaMask:
    """一条按顺序合并的贝塞尔路径。形状始终与预览尺寸独立。"""

    nodes: tuple
    id: str = field(default_factory=identity)
    closed: bool = True
    feather_px: float = 0
    expand_px: float = 0
    opacity: float = 1
    inverted: bool = False
    combine: str = "add"
    locked: bool = False
    label: str = ""

    def __post_init__(self):
        nodes = tuple(x if isinstance(x, MaskNode) else MaskNode(x) for x in self.nodes)
        if self.closed and len({n.point for n in nodes}) < 3:
            raise ValueError("闭合路径至少需要三个不同顶点")
        if not self.id or len({n.id for n in nodes}) != len(nodes):
            raise ValueError("节点标识必须唯一")
        if (self.combine not in ("add", "subtract", "intersect") or self.feather_px < 0
                or not 0 <= self.opacity <= 1 or not isfinite(self.expand_px)
                or not isfinite(self.feather_px)):
            raise ValueError("无效的蒙版参数")
        object.__setattr__(self, "nodes", nodes)

    @classmethod
    def shape(cls, kind, start, end, **options):
        """以源坐标构建矩形或四段三次曲线椭圆。"""
        x, y = start
        a, b = end
        if x == a or y == b:
            raise ValueError("形状无面积")
        if kind == "rectangle":
            return cls(((x, y), (a, y), (a, b), (x, b)), **options)
        if kind != "ellipse":
            raise ValueError("未知形状")
        u, v = (x+a)/2, (y+b)/2
        dx, dy = (a-x)*0.2761423749154, (b-y)*0.2761423749154
        return cls((MaskNode((u, y), (-dx, 0), (dx, 0), True),
                    MaskNode((a, v), (0, -dy), (0, dy), True),
                    MaskNode((u, b), (dx, 0), (-dx, 0), True),
                    MaskNode((x, v), (0, dy), (0, -dy), True)), **options)

    def with_node(self, index, node):
        nodes = list(self.nodes)
        nodes[index] = node
        return replace(self, nodes=tuple(nodes))

    def segment(self, i):
        if not (0 <= i < len(self.nodes)-int(not self.closed)):
            raise IndexError(i)
        a, b = self.nodes[i], self.nodes[(i+1) % len(self.nodes)]
        return a.point, _add(a.point, a.outgoing), _add(b.point, b.incoming), b.point

    def insert(self, index, t):
        """用 de Casteljau 细分，形状保持不变，原节点 ID 保留。"""
        if not 0 < t < 1:
            raise ValueError("插入点必须在线段内部")
        p, q, r, s = self.segment(index)
        a, b, c = _lerp(p, q, t), _lerp(q, r, t), _lerp(r, s, t)
        d, e = _lerp(a, b, t), _lerp(b, c, t)
        point = _lerp(d, e, t)
        nodes = list(self.nodes)
        right = (index+1) % len(nodes)
        nodes[index] = replace(nodes[index], outgoing=_sub(a, p))
        nodes[right] = replace(nodes[right], incoming=_sub(c, s))
        nodes.insert(index+1, MaskNode(point, _sub(d, point), _sub(e, point)))
        return replace(self, nodes=tuple(nodes))

    def path(self):
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        if self.nodes:
            path.moveTo(*self.nodes[0].point)
            for i in range(len(self.nodes)-int(not self.closed)):
                _, q, r, s = self.segment(i)
                path.cubicTo(QPointF(*q), QPointF(*r), QPointF(*s))
            if self.closed:
                path.closeSubpath()
        return path


def mask_combine(a, b, mode):
    if mode == "subtract":
        return a*(1-b)
    if mode == "intersect":
        return a*b
    if mode == "add":
        return a+b-a*b
    raise ValueError("未知合成方式")


def _blur(data, radius, axis):
    """可分离盒滤波。按源像素换算输出半径，零填充。"""
    import numpy as np
    if radius <= 0:
        return data
    n = data.shape[axis]
    r = min(n, radius)
    pads = [(0, 0), (0, 0)]
    pads[axis] = (r+1, r)
    total = np.cumsum(np.pad(data, pads), axis=axis, dtype=np.float32)
    return (np.take(total, range(2*r+1, 2*r+1+n), axis=axis)
            - np.take(total, range(n), axis=axis))/(2*radius+1)


def mask_coverage(masks, size, transform=None):
    """计算指定像素网格的覆盖率，供宿主校对。不会修改视频数据。"""
    import numpy as np
    w, h = size
    if w <= 0 or h <= 0:
        raise ValueError("无效的画布尺寸")
    transform = QTransform() if transform is None else transform
    result = None
    for mask in masks:
        if not mask.closed:
            continue
        plane = QImage(w, h, QImage.Format_Grayscale8)
        plane.fill(0)
        path = mask.path()
        if mask.expand_px:
            stroke = QPainterPathStroker()
            stroke.setWidth(abs(mask.expand_px)*2)
            edge = stroke.createStroke(path)
            path = path.united(edge) if mask.expand_px > 0 else path.subtracted(edge)
        p = QPainter(plane)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(transform.map(path), QColor.fromRgbF(1, 1, 1))
        p.end()
        array = np.frombuffer(plane.constBits(), np.uint8).reshape(h, plane.bytesPerLine())[:, :w]
        b = array.astype(np.float32)/255
        if mask.feather_px:
            for axis, step in enumerate(((0, 1), (1, 0))):
                a = transform.map(QPointF(*step))-transform.map(QPointF())
                scale = (a.x()**2+a.y()**2)**0.5
                b = _blur(b, round(mask.feather_px*scale), axis)
        if mask.inverted:
            b = 1-b
        b *= mask.opacity
        result = b if result is None else mask_combine(result, b, mask.combine)
    return np.zeros((h, w), np.float32) if result is None else np.clip(result, 0, 1)
