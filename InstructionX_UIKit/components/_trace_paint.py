# -*- coding: utf-8 -*-
"""调用瀑布图的可视行、时间标尺、聚合条和跟随提示。"""

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from ..i18n import resolve, tr
from .._shadow import PathShadow
from ..icons import get_pixmap
from ..theme import T
from ..tokens import TokenState
from ._motion import blend, unit
from ._trace_model import TraceSpan


def color(role):
    return QColor(T("color." + role))


def group_color(index):
    """从当前主题语义色派生区分色，保留红色表达故障。"""
    if index < 0:
        return color("text.secondary")
    first = color(("primary", "primary", "warning", "success", "primary", "success")[index % 6])
    if index % 6 == 1:
        return blend(first, color("danger"), 0.48)
    if index % 6 == 4:
        return blend(first, color("success"), 0.55)
    if index % 6 == 5:
        return blend(first, color("warning"), 0.55)
    return first


def _seconds(context, value):
    if 0 < value < 1:
        return tr(context, "trace.milliseconds", ms=value * 1000)
    if value < 60:
        return tr(context, "trace.seconds", seconds=value)
    return tr(context, "trace.min_sec", minutes=int(value // 60), seconds=int(value % 60))


def _tokens(context, value):
    return str(value) if value < 1000 else tr(context, "trace.thousands", value=value / 1000)


def _cost(context, value, unit_text):
    amount = f"{value:.3f}" if 0 < value < 0.01 else f"{value:.2f}"
    return tr(context, "trace.amount", unit=unit_text, amount=amount)


def _text(p, box, label, ink, alignment=Qt.AlignLeft):
    if box.width() <= 0:
        return
    p.setPen(ink)
    p.drawText(box, alignment | Qt.AlignVCenter,
               p.fontMetrics().elidedText(label, Qt.ElideRight, int(box.width())))


def _round(p, box, ink, r=4):
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawRoundedRect(box, min(r, box.width() / 2), min(r, box.height() / 2))


def _line(p, ink, x1, y1, x2, y2):
    p.setPen(QPen(ink, 1))
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _ticks(limit, width, context=None):
    """按可用宽度选择主刻度，避免实时拉伸挤在一起。"""
    goal = limit / max(1, min(8, int(width // 78)))
    steps = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1,
             2, 5, 10, 15, 20, 30, 60, 120, 300, 600, 900, 1800, 3600)
    step = next((s for s in steps if s >= goal), None)
    if step is None:
        step = math.ceil(goal / 3600) * 3600
    for i in range(1 + int(limit / step)):
        t = i * step
        yield t, tr(context, "trace.tick", seconds=t) if t < 60 else _seconds(context, t)


@dataclass(slots=True)
class VisibleRow:
    span: TraceSpan
    y: float
    amount: float
    height: float
    arrow: QRectF
    bar: QRectF


class TracePaint:
    """仅绘制进入视口的行，共用一套绘制和命中几何。"""

    def _init_paint(self):
        self._icons = {}
        self._shadow = PathShadow("sm")
        self._tip_box = QRectF()
        self._close_box = QRectF()

    def _icon(self, p, name, x, y, ink, size=16):
        key = name, ink.rgba(), size
        if key not in self._icons:
            if len(self._icons) >= 96:
                self._icons.clear()
            try:
                self._icons[key] = get_pixmap(name, size, ink)
            except ValueError:
                self._icons[key] = get_pixmap("page", size, ink)
        p.drawPixmap(QPointF(x, y - size / 2), self._icons[key])

    def _ink(self, span):
        return group_color(self.group_indexes.get(span.group, -1))

    def _bar_color(self, span):
        if span.status == "failed" and self.position >= span.end:
            return color("danger")
        return self._ink(span)

    def _paint_stats(self, p):
        stats = self.stats
        values = (_seconds(self, self.position), _cost(self, stats.cost, self.cost_unit), _tokens(self, stats.tokens),
                  str(stats.model_calls), str(stats.tool_calls), str(stats.errors))
        labels = (tr(self, "trace.duration"), tr(self, "trace.cost"), tr(self, "trace.tokens"),
                  tr(self, "trace.models"), tr(self, "trace.tools"), tr(self, "trace.errors"))
        pad = T("layout.inset.pad_x")
        ts = TokenState.instance()
        w = self.width() / self._cols
        height = self._stats_h / (6 // self._cols)
        for i, (name, value) in enumerate(zip(labels, values)):
            x, y = (i % self._cols) * w, (i // self._cols) * height
            if x:
                _line(p, color("border.subtle"), x, y, x, y + height)
            if i == self._cols:
                _line(p, color("border.subtle"), 0, y, self.width(), y)
            p.setFont(ts.font("sm"))
            _text(p, QRectF(x + pad, y + 4, w - pad * 2, 18), name, color("text.secondary"))
            p.setFont(ts.font("title.sm", "semibold"))
            box = QRectF(x + pad, y + 22, w - pad * 2, height - 26)
            p.save()
            zoom = self._pops[i].value
            p.translate(box.left(), box.center().y())
            p.scale(zoom, zoom)
            box.moveTopLeft(QPointF(0, -box.height() / 2))
            ink = color("danger" if i == 5 and stats.errors else "text.primary")
            _text(p, box, value, ink)
            p.restore()

    def _paint_ruler(self, p):
        top, base, w = self._stats_h, self._body_top, self.width()
        p.fillRect(QRectF(0, top, w, base - top), color("bg.subtle"))
        for y in (0.5, top + 0.5, base - 0.5):
            _line(p, color("border"), 0, y, w, y)
        x0 = self._track.left()
        ink = color("text.secondary")
        p.setFont(TokenState.instance().font("sm", "medium"))
        self._icon(p, "git-branch", T("space.2"), (top + base) / 2, ink)
        _text(p, QRectF(T("space.7"), top, x0 - T("space.8"), base - top),
              tr(self, "trace.steps", shown=len(self._shown), total=len(self.model.spans)), ink)
        for t, label in _ticks(self._domain(), self._track.width(), self):
            x = self._x(t)
            _line(p, color("border.subtle" if t else "border"), x, top, x, self.height())
            if x + 4 + p.fontMetrics().horizontalAdvance(label) < self._track.right():
                _text(p, QRectF(x + 4, top, self._track.right() - x - 4, base - top),
                      label, ink)

    def _row_opacity(self, key):
        motion = self._rows[key]
        return unit(motion.amount.value) * unit(motion.emphasis.value)

    def _paint_connectors(self, p):
        p.save()
        for key, end in self._branches.items():
            center = self._centers.get(key)
            if center is None or end < self._body_top or center > self.height():
                continue
            x = self._arrow_x(key) + self._arrow_w / 2
            height = self._row_h * unit(self._rows[key].amount.value)
            alpha = self._row_opacity(key)
            p.setOpacity(alpha)
            _line(p, color("border.strong"), x, center + height * 0.4, x, end)
            # 父行中的斜纹段表示等待该子树，交接线连接到对应子行。
            span = self.model.by_id[key]
            root = self._centers.get(span.parent_id)
            if root is None or center < self._body_top:
                continue
            # 连接父行的等待段与子行，任一端被弱化，直线和转角一起淡出。
            p.setOpacity(min(alpha, self._row_opacity(span.parent_id)))
            x = self._x(span.start)
            bend = min(6, (center - root) / 2)
            path = QPainterPath(QPointF(x, root))
            path.lineTo(x, center - bend)
            path.quadTo(x, center, x + bend, center)
            p.setPen(QPen(blend(self._ink(span), color("bg.base"), 0.35), 1.25))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.restore()

    def _paint_label(self, p, row):
        span = row.span
        has_children = bool(self.model.children[span.span_id])
        ink = self._ink(span)
        x = row.arrow.right() + 2
        if has_children:
            p.save()
            p.translate(row.arrow.center())
            p.rotate(90 * self._fold[span.span_id].value)
            p.setPen(QPen(color("text.secondary"), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(-2, -4), QPointF(2, 0), QPointF(-2, 4)])
            p.restore()
        name = span.icon or {"agent": "network", "model": "cpu",
                             "tool": "wrench", "step": "page"}[span.kind]
        _round(p, QRectF(x, row.y - 10, 20, 20), blend(color("bg.base"), ink, 0.11))
        self._icon(p, name, x + 3, row.y, ink, 14)
        x += 20 + T("layout.icon.gap")
        room = self._track.left() - x - T("layout.inline.gap")
        p.setFont(TokenState.instance().font("md", "semibold" if has_children else "regular"))
        _text(p, QRectF(x, row.y - 12, room, 24), span.name, color("text.primary"))
        delta = p.fontMetrics().horizontalAdvance(span.name) + T("layout.inline.gap")
        if span.subtitle and room > delta + 20:
            p.setFont(TokenState.instance().font("sm"))
            _text(p, QRectF(x + delta, row.y - 12, room - delta, 24), span.subtitle,
                  color("text.secondary"))

    def _paint_bars(self, p, row):
        span, rect = row.span, row.bar
        children = self.model.children[span.span_id]
        if children:
            for child in children:
                if child.start > self.position:
                    continue
                segment = self._bar(child, row.y)
                segment.setWidth(max(2, segment.width() - 1))
                if self.model.children[child.span_id]:
                    _round(p, segment, color("bg.muted"))
                    p.save()
                    path = QPainterPath()
                    path.addRoundedRect(segment, 3, 3)
                    p.setClipPath(path, Qt.IntersectClip)
                    ink = color("text.tertiary")
                    for x in range(int(segment.left()) - 16, int(segment.right()) + 1, 5):
                        _line(p, ink, x, segment.bottom(), x + 16, segment.top())
                    p.restore()
                else:
                    _round(p, segment, self._bar_color(child))
        else:
            ink = self._bar_color(span)
            _round(p, rect, ink)
            if span.start <= self.position < span.end and not self._reduced_motion:
                gleam = blend(ink, color("bg.base"), 0.42)
                cap = min(rect.width(), 4.0)
                _round(p, QRectF(rect.right() - cap, rect.top(), cap, rect.height()), gleam)
            if rect.width() >= 18 and (span.status == "retry" or
                                      (span.status == "failed" and self.position >= span.end)):
                self._icon(p, "restart" if span.status == "retry" else "xmark",
                           rect.center().x() - 6, row.y, color("on.primary"), 12)

        # 标签优先放在条形右侧，空间不足时换侧或只保留最慢标记。
        tag = _seconds(self, min(span.end, self.position) - span.start)
        p.setFont(TokenState.instance().font("sm"))
        cost = self._costs.get(span.span_id, 0)
        badge = unit(self._badge.value) if span.span_id == self.stats.slowest_id else 0
        gap = T("layout.icon.gap")
        badge_text = tr(self, "trace.slowest") if badge else ""
        badge_width = p.fontMetrics().horizontalAdvance(badge_text) + gap * 2 if badge_text else 0
        sides = (self._track.right() - rect.right() - gap, rect.left() - self._track.left() - gap)
        options = [tag, ""]
        if cost and self._track.width() > 300:
            options.insert(0, tr(self, "trace.tag_cost", tag=tag, cost=_cost(self, cost, self.cost_unit)))
        for label in options:
            tw = p.fontMetrics().horizontalAdvance(label)
            length = tw + badge_width + (gap if badge and tw else 0)
            if length <= 0 or length > max(sides):
                continue
            x = rect.right() + gap if length <= sides[0] else rect.left() - gap - length
            if x <= self._x(self.position) <= x + length:
                active = span.span_id in (self._hover, self._pinned, self._current)
                _round(p, QRectF(x - 2, row.y - 10, length + 4, 20),
                       color("bg.muted" if active else "bg.base"))
            _text(p, QRectF(x, row.y - 10, tw + 1, 20), label, color("text.secondary"))
            if badge:
                p.save()
                p.setOpacity(p.opacity() * badge)
                p.translate(x + tw + (gap if tw else 0) + badge_width / 2, row.y)
                p.scale(0.6 + 0.4 * badge, 0.6 + 0.4 * badge)
                box = QRectF(-badge_width / 2, -10, badge_width, 20)
                _round(p, box, color("warning.subtle"), T("radius.sm"))
                _text(p, box, badge_text, color("warning.hover"), Qt.AlignCenter)
                p.restore()
            break

    def _paint_rows(self, p):
        p.save()
        p.setClipRect(QRectF(0, self._body_top, self._track.right(), self._track.height()))
        self._paint_connectors(p)
        for row in self._visible:
            key = row.span.span_id
            p.save()
            if key in (self._hover, self._pinned, self._current):
                ink = color("primary.subtle" if key == self._current else "bg.muted")
                ink.setAlphaF(0.76)
                p.fillRect(QRectF(0, row.y - row.height / 2, self.width(), row.height), ink)
            p.setOpacity(self._row_opacity(key))
            p.translate((row.amount - 1) * T("space.3"), 0)
            p.setClipRect(QRectF(0, row.y - row.height / 2, self.width(), row.height),
                          Qt.IntersectClip)
            self._paint_label(p, row)
            self._paint_bars(p, row)
            p.restore()
        p.restore()

    def _paint_tip(self, p):
        self._tip_box = self._close_box = QRectF()
        row = self._layout.get(self._tip_id)
        if row is None or self._tip_alpha.value <= 0.01:
            return
        span = row.span
        run = self.position < span.end
        failed = not run and span.status == "failed"
        state_key = ("trace.running" if run else "trace.failed" if failed else
                     "trace.retry" if span.status == "retry" else "trace.done")
        state = tr(self, state_key)
        tone = "primary" if run else "danger" if failed else "success"
        fields = [(tr(self, "trace.duration"), _seconds(self, min(self.position, span.end) - span.start)),
                  (tr(self, "trace.start"), "+" + _seconds(self, span.start)),
                  (tr(self, "trace.cost"), _cost(self, self._costs.get(span.span_id, 0), self.cost_unit))]
        if span.kind == "model" or span.tokens_in or span.tokens_out:
            fields.extend(((tr(self, "trace.tokens_in"), _tokens(self, span.tokens_in)),
                           (tr(self, "trace.tokens_out"), _tokens(self, span.tokens_out))))
        details = [(tr(self, k), v.replace("\n", " ")) for k, v in
                   (("trace.input", span.input_text), ("trace.output", "" if run else span.output_text),
                    ("trace.note", span.note)) if v]
        pad = T("layout.card.pad_x")
        width = min(self.width() - 2 * pad, 320)
        height = 48 + 40 * math.ceil(len(fields) / 3) + 22 * len(details)
        x = min(self.width() - width - pad, max(pad, row.bar.center().x() - width / 2))
        gap = self._row_h / 2 + 1
        above = row.y - gap - height
        y = above if above >= pad else row.y + gap
        y = min(y, self.height() - height - pad)
        if width <= 0 or y < 0:
            return
        if self._snap_tip or self._reduced_motion:
            self._tip_x.snap(x)
            self._tip_y.snap(y)
            self._snap_tip = False
        elif (x, y) != (self._tip_x.target, self._tip_y.target):
            # 静止后调整窗口或直接拖动滚动条时，提示也要跟随目标行。
            self._tip_x.target, self._tip_y.target = x, y
            self._wake()
        x = min(self.width() - width - pad, max(pad, self._tip_x.value))
        y = min(self.height() - height - pad, max(pad, self._tip_y.value))
        self._tip_box = QRectF(x, y, width, height)
        self._close_box = (QRectF(x + width - self._arrow_w, y, self._arrow_w, self._arrow_w)
                           if self._touch else QRectF(x + width - 32, y + 6, 26, 26))
        p.save()
        p.setOpacity(unit(self._tip_alpha.value))
        p.translate(x + width / 2, y + height / 2)
        side = 0.96 + 0.04 * self._tip_alpha.value
        p.scale(side, side)
        p.translate(-width / 2, -height / 2)
        box = QRectF(0, 0, width, height)
        radius = T("radius.lg")
        self._shadow.draw_panel(p, box, radius)
        p.setBrush(color("bg.elevated"))
        p.setPen(QPen(color("border"), 1))
        p.drawRoundedRect(box, radius, radius)
        p.setFont(TokenState.instance().font("sm"))
        tag_w = min(max(58, p.fontMetrics().horizontalAdvance(state) + pad), width * 0.42)
        tag = QRectF(width - 36 - tag_w, 8, tag_w, 22)
        p.setFont(TokenState.instance().font("md", "semibold"))
        _text(p, QRectF(pad, 0, tag.left() - pad - 4, 38), span.name, color("text.primary"))
        p.setFont(TokenState.instance().font("sm"))
        _round(p, tag, color(tone + ".subtle"))
        _text(p, tag, state, color(tone), Qt.AlignCenter)
        self._icon(p, "xmark", width - 26, 19, color("text.secondary"), 14)
        _line(p, color("border"), 0, 38, width, 38)
        cell = (width - pad * 2) / 3
        for i, (k, v) in enumerate(fields):
            bx = pad + i % 3 * cell
            by = 42 + i // 3 * 40
            _text(p, QRectF(bx, by, cell - 4, 18), k, color("text.secondary"))
            _text(p, QRectF(bx, by + 18, cell - 4, 18), v, color("text.primary"))
        key_w = max((p.fontMetrics().horizontalAdvance(k) for k, _ in details), default=0)
        key_w = min(max(36, key_w + 2), width * 0.36)
        for i, (k, v) in enumerate(details):
            by = height - 22 * (len(details) - i) - 4
            _text(p, QRectF(pad, by, key_w, 20), k, color("text.secondary"))
            _text(p, QRectF(pad + key_w + 2, by, width - 2 * pad - key_w - 2, 20), v, color("text.primary"))
        p.restore()

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), color("bg.base"))
            if not self.model.spans:
                p.setFont(TokenState.instance().font("md"))
                _text(p, QRectF(self.rect()), resolve(self, self.empty_text), color("text.secondary"), Qt.AlignCenter)
                return
            if self._stats_h:
                self._paint_stats(p)
            self._paint_ruler(p)
            x = self._x(self.position)
            top = self._stats_h + 5
            if self.position or self.playing:
                _line(p, color("primary"), x, top, x, self.height())
                p.setBrush(color("primary"))
                p.setPen(QPen(color("bg.base"), 1))
                radius = 4 * self._head.value
                p.drawEllipse(QPointF(x, top), radius, radius)
            self._paint_rows(p)
            if self.hasFocus():
                p.setPen(QPen(color("focus"), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 4, 4)
            self._paint_tip(p)
