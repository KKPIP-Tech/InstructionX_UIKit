# -*- coding: utf-8 -*-
"""固定翼机形与状态表。图形和行使用同一批次内的通道标识。"""

from collections.abc import Mapping

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ..theme import T
from .channels import finite, sequence
from .drawing import ink, label, pen
from .indexed import RecordRows


def origin(view, field, index=None):
    """优先使用单测点来源，其次列来源和整帧来源。"""
    reading = view._channels.readings[field]
    values = sequence(reading.value)
    if index is not None and index < len(values):
        source = getattr(values[index], "source", "")
        if source:
            return source
    frame = view._channels.packet
    return reading.source or (frame.meta.source if frame is not None else "") or view._text("unknown")


class AirframeOverview(RecordRows):
    """左侧为只读示意图，右侧为逐通道指令与反馈。紧凑模式只保留表格。"""

    _record_key = ""
    _head_height = 38
    _foot_height = 56
    _row_height = 42
    _compact_width = 0
    _preferred = (660, 306)
    _minimum = (254, 238)
    _segments = {}
    _columns = ()

    def _validate_config(self, options):
        positions = options["positions"]
        if (not isinstance(positions, Mapping) or
                not all(isinstance(k, str) and k and isinstance(v, tuple) and len(v) == 4 and
                        all(finite(n) and -1 <= n <= 1 for n in v) for k, v in positions.items())):
            raise ValueError("位置按通道编号提供，线段两端使用 -1 到 1 的归一化坐标")

    def _plane(self):
        gap = T("layout.inline.gap")
        w = min(self.width()*.47, self.height()*1.2) if self.width() >= 544 and self.height() >= 188 else 0
        return QRectF(gap, gap, max(0., w-2*gap), self.height()-2*gap)

    def _ordered(self):
        return tuple(self._index) if not self._plane().isEmpty() else tuple(sorted(self._index))

    def _boxes(self):
        left = self._plane().width()
        return {k: v.adjusted(left, 0, 0, 0) for k, v in super()._boxes().items()}

    def _deflection(self, key):
        return 0.

    def _lines(self):
        box = self._plane()
        if box.isEmpty():
            return {}
        c, r = box.center(), min(box.width(), box.height())*.46
        lines = {}
        for key in self._index:
            custom = self._config["positions"].get(key)
            edges = (custom,) if custom else self._segments.get(key.upper(), ())
            if edges:
                d = self._deflection(key)
                lines[key] = tuple(QLineF(c+QPointF(x*r, (y+d)*r), c+QPointF(a*r, (b+d)*r))
                                   for x, y, a, b in edges)
        return lines

    def _airframe(self, p):
        box = self._plane()
        c, r = box.center(), min(box.width(), box.height())*.46
        half = ((0, -1), (.09, -.76), (.09, -.28), (.98, .13), (.98, .28),
                (.08, .12), (.052, .69), (.35, .90), (.35, 1), (0, .92))
        p.setPen(pen("border.strong"))
        p.setBrush(ink("bg.muted"))
        p.drawPolygon(QPolygonF([c+QPointF(x*r, y*r) for x, y in (
            *half, *((-x, y) for x, y in reversed(half[1:-1])))]))
        p.setPen(pen("text.secondary", 1, dashed=True))
        p.drawLine(c-QPointF(0, r*.8), c+QPointF(0, r*.66))
        for sign in (-1, 1):
            p.setBrush(ink("bg.elevated"))
            p.setPen(pen("border.strong"))
            p.drawRoundedRect(QRectF(c.x()+(sign*.45-.07)*r, c.y()-.3*r, .14*r, .33*r), r*.06, r*.06)
        lines_by_key = self._lines()
        if self._selected in lines_by_key and r > 88:
            line = lines_by_key[self._selected][0]
            point = line.center()
            side = -1 if point.x() < c.x() else 1
            end = QPointF(c.x()+side*r*.66, c.y()+r*(.68 if point.y() >= c.y()+r*.15 else -.56))
            p.setPen(pen("instrument.actual"))
            p.drawLine(point, end)
            label(p, QRectF(end.x()-44, end.y()+(-22 if end.y() < c.y() else 0), 88, 22),
                  self._selected, "instrument.actual", "sm", weight="semibold")
        for key, lines in lines_by_key.items():
            role, dashed = self._style(key)
            for line in lines:
                if key == self._selected:
                    p.setPen(pen("focus", 10, opacity=.27))
                    p.drawLine(line)
                p.setPen(pen(role, 5 if key == self._selected else 3, dashed=dashed))
                p.drawLine(line)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._plane().contains(event.position()):
            nearest, best = None, self._hit_size()/2
            for key, lines in self._lines().items():
                for line in lines:
                    v, point = line.p2()-line.p1(), event.position()-line.p1()
                    t = QPointF.dotProduct(point, v)/max(.01, QPointF.dotProduct(v, v))
                    d = QLineF(event.position(), line.pointAt(max(0., min(1., t)))).length()
                    if d <= best:
                        nearest, best = key, d
            if nearest is not None:
                self.set_selected_id(nearest)
            return
        if (event.button() == Qt.LeftButton and len(self._boxes()) < len(self._index) and
                0 <= event.position().y()-self.height()+self._foot_height <= 20):
            self._step(-1 if event.position().x() < (self.width()+self._plane().width())/2 else 1)
            return
        super().mousePressEvent(event)

    def _cells(self, p, row, key=None):
        chosen = key is not None and key == self._selected
        if chosen:
            p.fillRect(row, ink("primary.subtle"))
            p.setBrush(Qt.NoBrush)
            p.setPen(pen("focus"))
            p.drawRect(row.adjusted(1, 1, -1, -1))
        w = row.width()
        for i, (start, end) in enumerate(((0, .37), (.37, .67), (.67, 1))):
            box = QRectF(row.x()+start*w+2, row.y(), (end-start)*w-4, row.height())
            if key is None:
                label(p, box, self._name(self._columns[i]), "text.secondary", "sm", weight="medium")
            else:
                text, role = self._readout(key, i)
                label(p, box, text, role, "title.sm" if w > 308 else "md",
                      weight="semibold" if chosen else "medium")

    def _draw(self, p, area):
        boxes = self._boxes()
        plane = self._plane()
        if not plane.isEmpty():
            self._airframe(p)
        gap = T("layout.inline.gap")
        tab = area.adjusted(plane.width()+gap, 0, -gap, 0)
        self._cells(p, QRectF(tab.x(), 0, tab.width(), self._head_height))
        if not boxes:
            label(p, tab, self._text("empty" if self.quality(self._id_column) == "valid"
                                     else self.quality(self._id_column)), "text.secondary")
        for key, row in boxes.items():
            self._cells(p, row, key)
        if len(boxes) < len(self._index):
            pos = self._ordered().index(self._selected)+1
            label(p, QRectF(tab.x(), area.bottom()-self._foot_height, tab.width(), 18),
                  f"‹  {pos} / {len(self._index)}  ›", "text.secondary", "sm")
        self._draw_footer(p, QRectF(tab.x(), area.bottom()-38, tab.width(), 34))
