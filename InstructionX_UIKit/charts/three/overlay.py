# -*- coding: utf-8 -*-
"""三维数据的轴标、色标和选中态。软件参考独立绘制，不能计作 GPU 成绩。"""

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...theme import T
from ..axes import chart_font
from ..intensity import image_of


def reference(painter, projection, batches):
    """按图元中心排序的兼容参考，用于无图形设备和离屏文档。"""
    groups = []
    sections = []
    for _, batch in batches:
        if "slice" in batch.meta:
            sections.append(batch.meta["slice"])
            continue
        projected = projection.project(batch.vertices)
        width = np.broadcast_to(batch.width, (len(projected),))
        colors = batch.colors
        if colors.ndim == 3:
            colors = colors.mean(axis=1)
        for row, color, w in zip(projected, colors, width):
            if np.isfinite(row).all() and w > 0 and color[-1] > 0:
                groups.append((float(row[:, 2].mean()), row, color, w))
    painter.save()
    painter.setClipRect(projection.plot)
    for _, row, rgba, width in sorted(groups, key=lambda entry: entry[0]):
        color = QColor.fromRgbF(*np.clip(rgba, 0, 1))
        points = [QPointF(x, y) for x, y, _ in row]
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        if len(points) == 1:
            painter.drawEllipse(points[0], width*.5, width*.5)
        elif len(points) == 2:
            painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(*points)
        else:
            painter.drawPolygon(QPolygonF(points))
    if sections:
        from .slices import draw_sections
        draw_sections(painter, projection, sections)
    painter.restore()


def annotations(p, owner):
    option = owner._option
    grid = option.get("grid3D", {})
    q = owner.projection()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(chart_font(T("font.xs")))
    p.setPen(QColor(T("color.text.primary")))
    if grid.get("show", True) and owner._grid is not None:
        low, high = owner._bounds
        for axis, label in enumerate(grid.get("labels", ("X", "Y", "Z"))[:3]):
            corner = low.copy()
            corner[axis] = high[axis]
            xy = q.project(corner)
            if not np.isfinite(xy).all():
                continue
            offset = xy[:2] - q.center
            xy[:2] += offset * (14 / max(1., np.linalg.norm(offset)))
            x = max(15, min(owner.width()-15, xy[0]))
            y = max(12, min(owner.height()-12, xy[1]))
            p.drawText(QRectF(x-40, y-11, 80, 22), Qt.AlignCenter, str(label))
    title = option.get("title", {})
    text = title.get("text") if isinstance(title, dict) else title
    if text:
        p.setFont(chart_font(T("font.sm")))
        p.drawText(QRectF(12, 4, max(0, q.plot.width()-12), 28),
                   Qt.AlignLeft | Qt.AlignVCenter, str(text))
        p.setFont(chart_font(T("font.xs")))
    if owner._has_scale():
        obj = next(o for o in owner._visible() if o.scale is not None)
        scale = obj.scale
        y = owner._legend_top()
        r = QRectF(owner.width()-80, y+24, 14, max(8., owner.height()-y-60.))
        p.drawImage(r, image_of(scale.lut[::-1, None, :]))
        p.drawText(QRectF(r.left()-12, y, 88, 22), Qt.AlignCenter, str(scale.unit))
        for f in (0., .5, 1.):
            lo, hi = scale.domain
            value = lo + f*(hi-lo)
            if scale.mode == "log":
                value = lo * (hi/lo)**f
            p.drawText(QRectF(r.right()+6, r.bottom()-r.height()*f-10, 58, 20),
                       Qt.AlignLeft | Qt.AlignVCenter, f"{value:.4g}")
    marked = []
    for obj in owner._visible():
        for xyz, label in obj.meta.get("labels", ()):
            x, y, _ = q.project(xyz)
            rect = QRectF(x-27, y-10, 54, 20)
            if not q.plot.contains(rect) or any(r.intersects(rect) for r in marked):
                continue
            marked.append(rect)
            p.fillRect(rect, QColor(T("color.bg.elevated")))
            p.drawText(rect, Qt.AlignCenter, str(label))
    lines = [str(grid.get("unit", ""))]
    for obj in owner._visible():
        if obj.meta.get("legend"):
            lines.append(str(obj.meta["legend"]))
    if owner._selected is not None:
        hit = owner._selected
        x, y, _ = q.project(hit["world"])
        if np.isfinite([x, y]).all():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T("color.primary")), 2))
            p.drawEllipse(QPointF(x, y), 8, 8)
            coords = ", ".join(f"{v:.5g}" for v in hit["world"])
            lines.append(f"{hit['series']}  ({coords})")
    p.setPen(QColor(T("color.text.secondary")))
    p.drawText(QRectF(12, owner.height()-30, owner.width()-24, 22), Qt.AlignVCenter | Qt.AlignLeft,
               "   ".join(s for s in lines if s))
    p.restore()


class Overlay(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            annotations(painter, self.parentWidget())
        finally:
            painter.end()
