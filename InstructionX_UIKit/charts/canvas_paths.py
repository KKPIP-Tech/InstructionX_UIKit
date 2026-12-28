# -*- coding: utf-8 -*-
"""Canvas 原生折线路径（GPU 渲染实施计划 Task 1）。

仅转换几何与断点，不创建位图；实际绘制由 QCanvasPainter / QRhi 完成。
"""

from PySide6.QtCanvasPainter import QCanvasPath
from PySide6.QtGui import QPainterPath

from .._draw import array_polygon

__all__ = ["line_path", "line_paths", "line_path_arrays", "path_from_qpainter",
           "dashed_paths", "array_painter_path"]


class _CanvasArrayPath(QPainterPath):
    def commandsSize(self):
        return self.elementCount()

    def commandsDataSize(self):
        return self.elementCount() * 2


def array_painter_path(xs, ys) -> QPainterPath:
    """由 Qt 原生数据流批量构造折线，不逐点调用 Python 路径接口。"""
    polygon = array_polygon(xs, ys)
    path = _CanvasArrayPath()
    path.addPolygon(polygon)
    return path


def line_path_arrays(xs, ys) -> QCanvasPath:
    """直接把已映射的数值坐标送入路径，避免重复构造 QPointF。"""
    path = QCanvasPath(len(xs))
    if len(xs):
        path.moveTo(float(xs[0]), float(ys[0]))
        for x, y in zip(xs[1:], ys[1:]):
            path.lineTo(float(x), float(y))
    return path


def line_path(points) -> QCanvasPath:
    """按原顺序构造一条路径，保留重复点、浮点坐标与逆序点。"""
    path = QCanvasPath(len(points))
    if not points:
        return path
    path.moveTo(points[0])
    for point in points[1:]:
        path.lineTo(point)
    return path


def line_paths(points) -> list[QCanvasPath]:
    """按 ``None`` 断点拆分路径，不补线，也不插入伪造数据点。"""
    paths = []
    segment = []
    for point in points:
        if point is None:
            if segment:
                paths.append(line_path(segment))
                segment = []
        else:
            segment.append(point)
    if segment:
        paths.append(line_path(segment))
    return paths


def path_from_qpainter(path: QPainterPath, close=False) -> QCanvasPath:
    """保留 ``QPainterPath`` 的直线与三次贝塞尔命令及点序。"""
    count = path.elementCount()
    result = QCanvasPath(count, count * 2)
    if type(path) in (QPainterPath,_CanvasArrayPath):
        result.addPath(path)
        if close:
            result.closePath()
        return result
    # 宿主派生类可覆盖元素访问。保持逐命令契约，三次曲线一次消费三个元素。
    index = 0
    while index < count:
        element = path.elementAt(index)
        kind = element.type
        if kind == QPainterPath.MoveToElement:
            result.moveTo(element)
        elif kind == QPainterPath.LineToElement:
            result.lineTo(element)
        elif kind == QPainterPath.CurveToElement:
            result.bezierCurveTo(element, path.elementAt(index + 1), path.elementAt(index + 2))
            index += 2
        index += 1
    if close:
        result.closePath()
    return result


def dashed_paths(path: QPainterPath, pattern, offset=0.0, segment_px=2.0):
    """按路径弧长生成可见虚线段，直接由 Canvas 描边。"""
    import math

    if len(pattern) != 2 or pattern[0] <= 0 or pattern[1] < 0:
        raise ValueError("虚线模式必须是 [线段长, 间隔长]")
    if segment_px <= 0:
        raise ValueError("虚线细分像素必须大于零")
    length = path.length()
    if length <= 0:
        return []
    result = []
    start = -float(offset)
    while start < length:
        end = start + pattern[0]
        if end > 0:
            first = max(0.0, start)
            last = min(length, end)
            if last > first:
                count = max(1, int(math.ceil((last - first) / segment_px)))
                points = [path.pointAtPercent((first + (last - first) * index / count) / length)
                          for index in range(count + 1)]
                result.append(line_path(points))
        start = end + pattern[1]
    return result
