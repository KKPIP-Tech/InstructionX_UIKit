# -*- coding: utf-8 -*-
"""共享时间轴、分段曲线、原始采样点命中与回放缩略图。"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from math import ceil, floor, log10

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath

from .._draw import array_polygon
from ._render.controls import box, triangle
from ._render.view import clipped, ink, label, pen
from ._signals import SECOND

CAPTION = "medical.caption"
BRIGHT = "medical.bright"
GRID = "medical.grid"
SCOPE = "medical.scope"
BAR = "medical.bar"
MINT = "medical.mint"
CYAN = "medical.cyan"
AMBER = "medical.amber"
VIOLET = "medical.violet"


def line(p, x1, y1, x2, y2):
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def vertical_grid(p, positions, top, bottom):
    """同笔画网格按列一次描边，保留两端圆头和原来的亚像素坐标。"""
    if not positions:
        return
    if getattr(p, "_instrument_canvas", False):
        p.flush()
        ctx = p.ctx
        ctx.beginPath()
        for x in positions:
            ctx.moveTo(x, top)
            ctx.lineTo(x, bottom)
        p._stroke()
    else:
        for x in positions:
            line(p, x, top, x, bottom)


def baseline(p, lane, data, opacity, width):
    stroke = pen(GRID, .85, True, opacity)
    lines = getattr(p, "wave_lines", None)
    if lines is not None and data is not None and lines.trace(lane, data, width, stroke):
        return True
    p.setPen(stroke)
    line(p, lane.rect.left(), lane.zero, lane.rect.right(), lane.zero)
    return False


def ticks(start, end, count):
    want = (end-start)/max(count, 1)
    unit = 10**floor(log10(max(1, want)))
    return next(i * unit for i in (1, 2, 5, 10) if i * unit >= want)


def time_label(stamp):
    ms = round(stamp / 1_000_000)
    seconds, millis = divmod(abs(ms), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return ("−" if ms < 0 else "") + (f"{hours:02d}:" if hours else "") + f"{minutes:02d}:{seconds:02d}.{millis:03d}"


def rate_label(rate):
    return f"{float(rate)/1000:g} kHz" if rate >= 1000 else f"{float(rate):g} Hz"


@dataclass(slots=True)
class Lane:
    name: str
    rect: QRectF
    span: tuple
    zero: float
    scale: float
    role: str
    rhythm: bool = False

    def x(self, stamp):
        return self.rect.left() + (stamp-self.span[0])*self.rect.width()/(self.span[1]-self.span[0])

    def stamp(self, x):
        return self.span[0] + round((x-self.rect.left())*(self.span[1]-self.span[0])/self.rect.width())

    def y(self, value):
        return self.zero - self.scale * value


def draw_trace(p, lane, data, dpr, *, width=1.4, origin=None):
    if data is None:
        return
    a, b = lane.span
    pixels = ceil(lane.rect.width()*dpr)
    with clipped(p, lane.rect):
        p.setPen(pen(lane.role, width))
        for ids in data.spans((a, b), pixels):
            xs = lane.rect.x() + (data.times[ids] - a) * (lane.rect.width() / (b-a))
            ys = lane.zero - data.values[ids] * lane.scale
            if len(ids) == 1:
                p.drawPoint(QPointF(float(xs[0]), float(ys[0])))
                continue
            poly = array_polygon(xs, ys)
            if getattr(p, "_instrument_canvas", False):
                path = QPainterPath()
                path.addPolygon(poly)
                p.flush()
                p.ctx.beginPath()
                p.ctx.addPath(path)
                p._stroke()
            else:
                p.drawPolyline(poly)


def _overview_peaks(values, valid, size):
    count = min(size, len(values))
    length, extra = divmod(len(values), count)
    index = np.arange(count)
    starts = index*length + np.minimum(index, extra)
    return np.maximum.reduceat(np.where(valid, np.abs(values), 0), starts)


def draw_gap(p, lane, gap, text, dark=True):
    x1, x2 = map(lane.x, gap)
    role = AMBER if dark else "instrument.draft"
    y1, h = lane.rect.y()+2, max(1, lane.rect.height()-4)
    rect = QRectF(x1, y1, max(1, x2-x1), h)
    p.fillRect(rect, ink(role, .15))
    p.setPen(pen(role, 1, True, .82))
    line(p, x1, y1, x1, y1+h)
    line(p, x2, y1, x2, y1+h)
    if x2-x1 > 28 and h >= 18:
        duration = (gap[1]-gap[0])/1_000_000
        high = h > 35
        label(p, rect.translated(0, -8 if high else 0), text, role, "xs", weight="semibold")
        if high:
            label(p, rect.translated(0, 9), f"{duration:g} ms", role, "xs")


class WaveScene:
    """W01 回放、实时滚动和扫线。显式保留当前与上一扫之间的分界。"""

    def _begin(self):
        self._buttons.clear()
        self._plots.clear()
        self._plotted_range = self.visible_range
        self._event_hits.clear()
        self._overview = self._track = None

    def _paint(self, p):
        self._begin()
        if self._layer_tool is not None and self._layer_tool.visible:
            self._layer_tool._paint(p)
            return
        w, h = self.width(), self.height()
        p.fillRect(QRectF(self.rect()), ink(SCOPE))
        if w < 100 or h < 100:
            label(p, QRectF(self.rect()), self._text("wave"), BRIGHT, "sm")
            return
        header = self._wave_header(p)
        footer = 78 if h >= 340 else 46
        left, right = (134 if w >= 800 else 104 if w >= 500 else 68), w - (34 if w >= 640 else 16)
        area = QRectF(left, header+14, max(12, right-left), max(20, h-header-footer-50))
        if self._window is None:
            label(p, QRectF(0, header, w, max(24, h-header-footer)), self._text("empty"), CAPTION)
        else:
            self._wave_body(p, area)
        self._wave_footer(p, left, right, footer)

    def _wave_header(self, p):
        w = self.width()
        compact = w < 680
        margin = 12 if compact else 20
        height = 82 if compact else 54
        y = 40 if compact else 12
        p.fillRect(QRectF(0, 0, w, height), ink(BAR))
        space = min(420, w-margin*2)
        unit = max(20, (space-18)/6.25)
        pos = w-margin-space
        if compact:
            pos = margin
        for i, k in enumerate(("scroll", "sweep", "freeze")):
            frozen = self._watch in ("review", "frozen")
            value = self._text("resume" if k == "freeze" and frozen else k)
            self._button(p, QRectF(pos+i*unit, y, unit-1, 30), k, value,
                         frozen if i == 2 else not frozen and k == self._style, dark=True, compact=True)
        pos += 3*unit + 10
        for k, value in (("window", self._text("window", seconds=f"{self._duration/SECOND:g}")),
                         ("gain", f"{self._gain:.2f}".removesuffix("0") + " ×")):
            self._button(p, QRectF(pos, y, unit*1.625, 30), k, value, dark=True, arrow=unit >= 46)
            pos += unit*1.625+8
        y = 0
        height_title = 38 if compact else height
        warning = self._status in ("delayed", "silent", "offline")
        p.setPen(Qt.NoPen)
        p.setBrush(ink(AMBER if warning else MINT))
        p.drawEllipse(QRectF(margin, height_title/2-4, 8, 8))
        p.setBrush(Qt.NoBrush)
        last = w-margin if compact else w-margin-space-8
        title = self._text("monitor" if self._input.ring is not None else "wave")
        span = label(p, QRectF(margin+18, y, last-margin-18, height_title), title, BRIGHT,
                     "title.sm", align=Qt.AlignLeft, weight="bold")
        x = margin+span+40
        if warning:
            detail = self._text(self._status)
        elif self._watch in ("frozen", "review"):
            detail = self._text(self._watch)
        elif self._input.ring is not None:
            detail = self._text("synced" if self._clock_map else "unknown")
        else:
            detail = self._source_label
        if self._window is not None and last-x >= 214:
            a, b = self.visible_range
            detail = (detail + "   /   " if detail else "") + time_label(a) + " – " + time_label(b)
        label(p, QRectF(x, y, last-x, height_title), detail, AMBER if warning else CAPTION, "sm", align=Qt.AlignLeft)
        return height

    def _wave_body(self, p, area):
        names = self._selected or tuple(self._series)
        if not names:
            return
        row = area.height()/len(names)
        start, end = self.visible_range
        anchor = self._window.start_ns if self._input.ring is None else 0
        offset = (end - anchor) % self._duration if self._style == "sweep" else 0
        origin = start-offset
        step = ticks(start, end, area.width()/76)
        unit = area.width()*step/(end-start)
        for major in (False, True):
            stroke = pen(GRID, .8, False, .72 if major else .44)
            p.setPen(stroke)
            inc = step if major else step/5
            first = (-(origin-anchor) % inc) / inc
            factor = 1 if major else 5
            positions = [x for i in range(ceil(area.width()/unit * factor)+1)
                         if (x := area.x() + (first+i)*unit/factor) <= area.right()+.001]
            vertical_grid(p, positions, area.y(), area.bottom())
            if major:
                for i, x in enumerate(positions):
                    dt = round(origin - anchor + (first+i)*step)
                    if offset and dt < start-anchor:
                        dt += self._duration
                    value = f"{dt/SECOND:g}" if abs(dt) < 3600*SECOND else time_label(dt)[:-4]
                    if area.right()-x < 12:
                        value += " s"
                    label(p, QRectF(x-32, area.bottom()+4, 64, 22), value, CAPTION, "sm")
        label(p, QRectF(10, area.bottom()+4, area.x()-18, 22), self._text("relative"), CAPTION,
              "sm", align=Qt.AlignLeft)
        for i, name in enumerate(names):
            data = self._series.get(name)
            y = area.top()+i*row
            center = y + row*.57
            color = (MINT, MINT, CYAN, AMBER, VIOLET)[i % 5]
            gain = self._gain * self._gains.get(name, 1.)
            p.setPen(pen(GRID, .8, False, .68))
            line(p, 16, y+row, area.right()+10, y+row)
            rect = QRectF(area.x(), y, area.width(), row)
            scale = .39*row*gain/data.scale if data is not None else 1.
            direct = baseline(p, Lane(name, rect, (start, end), center, scale, color), data, .8, 1.4)
            x = 20 if area.x() >= 104 else 10
            title = data.channel.label or name if data else name
            label(p, QRectF(x, y - (10 if row > 42 else 0), area.x()-x-6, row), title, color,
                  "title.sm" if row >= 48 else "sm", weight="semibold", align=Qt.AlignLeft)
            if data is None:
                label(p, rect, self._text("missing"), CAPTION, "xs")
                continue
            if row > 42:
                value = f"{rate_label(data.rate)}  ·  ×{gain:g}"
                if self._states.get(name) in ("offline", "silent", "delayed"):
                    value = self._text(self._states[name])
                label(p, QRectF(x, y+12, area.x()-x-6, row), value, CAPTION, "sm", align=Qt.AlignLeft)
            ranges = [(rect, (start, end))]
            if offset:
                split = area.width()*offset/self._duration
                ranges = [(QRectF(rect.x(), y, split, row), (end-offset, end)),
                          (QRectF(rect.x()+split, y, rect.width()-split, row), (start, end-offset))]
            for part, span in ranges:
                if span[1] <= span[0]:
                    continue
                lane = Lane(name, part, span, center, scale, color)
                self._plots.append(lane)
                if not direct:
                    draw_trace(p, lane, data, self.devicePixelRatioF())
                for gap in data.gaps(span):
                    if gap[1] <= self._window.start_ns or gap[0] >= self._window.end_ns:
                        continue
                    draw_gap(p, lane, gap, self._text("gap"))
        if offset:
            x = area.x()+area.width()*offset/self._duration
            p.fillRect(QRectF(x, area.y(), 6, area.height()), ink(SCOPE))
            triangle(p, x, area.y()-6, 4, MINT)
        self._event_marks(p)
        if self._cursor is not None and area.contains(self._cursor):
            x, y = self._cursor.x(), self._cursor.y()
            triangle(p, x, area.y()-8, 5, BRIGHT)
            if (lines := getattr(p, "wave_lines", None)) is not None:
                lines.marker(x, area.y(), area.bottom(), BRIGHT, 1., dash=True, opacity=.82)
                lines.marker(x, y, y, BRIGHT, 6.)
                return
            p.setPen(pen(BRIGHT, 1., True, .82))
            line(p, x, area.y(), x, area.bottom())
            p.setPen(Qt.NoPen)
            p.setBrush(ink(BRIGHT))
            p.drawEllipse(QRectF(x-3, y-3, 6, 6))
            p.setBrush(Qt.NoBrush)

    def _event_marks(self, p, *, dark=True):
        """只在来源通道画出事件。全局事件只在覆盖该时刻的首个时间窗标一处。"""
        if not self._event_index or self._window is None:
            return
        used = set()
        role = AMBER if dark else "primary"
        for lane in self._plots:
            left, right = lane.span
            if lane.rect.width() < 2 or lane.rect.height() < 5:
                continue
            last = float("-inf")
            for name in (lane.name, ""):
                series = self._event_index.get(name)
                if not series:
                    continue
                i, end = bisect_left(series, (left,)), bisect_left(series, (right,))
                while i < end:
                    t, index = series[i]
                    x = lane.x(t)
                    # 同一逻辑列只画一次。完整事件列表及精确源时刻不受显示密度影响。
                    i = bisect_left(series, (max(t+1, lane.stamp(x+3)),), i+1, end)
                    if index in used:
                        continue
                    used.add(index)
                    event = self._window.annotations[index]
                    area = getattr(self, "_paper_area", None)
                    bounds = lane.rect.intersected(area) if area is not None else lane.rect
                    if bounds.height() < 5:
                        used.discard(index)
                        continue
                    y = bounds.y()+min(13, bounds.height()*.28)
                    with clipped(p, lane.rect):
                        if event.duration_ns:
                            width = lane.x(min(t+event.duration_ns, right))-x
                            p.fillRect(QRectF(x, lane.rect.top(), width, lane.rect.height()), ink(role,.09))
                        p.setPen(pen(role, 1., True, .82))
                        line(p, x, y, x, lane.rect.bottom()-2)
                        triangle(p, x, y, 4, role)
                        hit = QRectF(x-6, y-7, 12, 14)
                        if event.label and x-last >= 92 and lane.rect.height() >= 24 and lane.rect.width() >= 86:
                            text = QRectF(min(x+6, lane.rect.right()-80), y-9, 80, 18)
                            box(p, text, BAR if dark else "primary.subtle", radius=3)
                            label(p, text, event.label, role, "xs")
                            last = x
                            hit = hit.united(text)
                        self._event_hits.append((hit.intersected(bounds), index, lane.name))

    def _wave_footer(self, p, left, right, height):
        y = self.height()-height
        p.fillRect(QRectF(0, y, self.width(), height), ink(BAR))
        key = "latest" if self._input.ring is not None else "pause" if self._playing else "play"
        title = self._text(key)
        self._buttons["play"] = QRectF(8, y, left-12, height), title
        if self._playing:
            for x in (22, 29):
                p.fillRect(QRectF(x, y+18, 4, 14), ink(MINT))
        else:
            triangle(p, 29, y+25, 7, MINT, True)
        if left >= 104:
            label(p, QRectF(46, y+10, left-47, 30), title, BRIGHT, "sm", weight="semibold", align=Qt.AlignLeft)
        track = QRectF(left, y+12, right-left, 26)
        box(p, track, SCOPE)
        if self._window is None:
            return
        if height >= 60:
            a, b = self._window.start_ns, self._window.end_ns
            label(p, QRectF(20, y+44, left-28, 22), self._source_label or self._text(self._status),
                  CAPTION, "xs", align=Qt.AlignLeft)
            for x, text, align in ((left, time_label(a), Qt.AlignLeft), (right-106, time_label(b), Qt.AlignRight)):
                label(p, QRectF(x, y+44, 106, 22), text, CAPTION, "sm", align=align)
        self._draw_overview(p, track)

    def _draw_overview(self, p, track):
        self._track = track
        a, b = self._window.start_ns, self._window.end_ns
        data = next(iter(self._series.values()), None)
        if data is None:
            return
        def x(stamp):
            return track.x() + track.width() * (min(b, max(a, stamp))-a) / (b-a)
        size = max(2, int(track.width()/5))
        p.setPen(pen(CYAN, 1.5, opacity=.58))
        # 保持 array_split 的边界。原数据不足时只画非空桶，横坐标仍取全轨宽度。
        peaks = _overview_peaks(data.values, data.valid, size)
        lengths = 2 + (track.height()/2-4)*peaks/data.scale
        edges = track.x() + (np.arange(len(peaks))+.5)*track.width()/size
        center = track.center().y()
        bars = zip(edges.tolist(), (center-lengths).tolist(), (center+lengths).tolist())
        if getattr(p, "_instrument_canvas", False):
            p.flush()
            p.ctx.beginPath()
            for edge, top, bottom in bars:
                p.ctx.moveTo(edge, top)
                p.ctx.lineTo(edge, bottom)
            p._stroke()
        else:
            for edge, top, bottom in bars:
                line(p, edge, top, edge, bottom)
        left, right = map(x, self.visible_range)
        self._overview = QRectF(left, track.y(), max(3, right-left), track.height())
        box(p, self._overview, "medical.selected", CAPTION, 2, .5)
        for value in (left, right):
            p.fillRect(QRectF(value-2, track.top(), 4, track.height()), ink(CAPTION))

    def _lane_at(self, point):
        return next((lane for lane in self._plots if lane.rect.contains(point)), None)

    def _picked(self, lane, point):
        sample = self.sample_at(lane.name, lane.stamp(point.x()))
        if sample is not None:
            self.sample_selected.emit(dict(token=self._window.token, sample=sample, span=lane.span))

    def mousePressEvent(self, event):
        if self._layer_tool is not None and self._layer_tool.visible and self._layer_tool._press(event):
            return
        pt = event.position()
        if event.button() == Qt.LeftButton:
            for rect, index, _ in reversed(self._event_hits):
                if rect.contains(pt):
                    self._select_event(index)
                    return
            if self._track is not None and self._track.contains(pt) and self._window is not None:
                self._drag = "overview"
                self._drag_to(pt)
                return
            if (lane := self._lane_at(pt)) is not None:
                self._picked(lane, pt)
                self._drag = "plot", pt.x(), self._start, lane
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._layer_tool is not None and self._layer_tool.visible:
            self._layer_tool._dragging = False
        self._drag = None
        super().mouseReleaseEvent(event)

    def _drag_to(self, pt):
        if self._drag == "overview" and self._track is not None:
            a, b = self._window.start_ns, self._window.end_ns
            self.seek(a + round((pt.x()-self._track.left()) / self._track.width() * (b-a)) - self._duration//2)
        elif isinstance(self._drag, tuple):
            _, x, start, lane = self._drag
            self.seek(start + lane.stamp(x) - lane.stamp(pt.x()))

    def mouseMoveEvent(self, event):
        if self._layer_tool is not None and self._layer_tool.visible and self._layer_tool._move(event):
            return
        pt = event.position()
        if self._drag:
            self._drag_to(pt)
        else:
            point = pt if self._lane_at(pt) else None
            if self._cursor != point:
                self._cursor = point
                self._refresh()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._cursor is not None:
            self._cursor = None
            self._refresh()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if self._layer_tool is not None and self._layer_tool.visible and self._layer_tool._key(event):
            return
        if event.key() == Qt.Key_Space:
            self._action("freeze" if self._input.ring is not None else "play")
        elif event.key() == Qt.Key_End:
            self.follow_latest()
        elif event.key() == Qt.Key_Home and self._window is not None:
            self.seek(self._window.start_ns)
        elif event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.seek(self._start + self._duration//10 * (1 if event.key() == Qt.Key_Right else -1))
        elif event.key() in (Qt.Key_Plus, Qt.Key_Minus, Qt.Key_Equal):
            self._zoom(2. if event.key() == Qt.Key_Minus else .5)
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event):
        lane = self._lane_at(event.position())
        steps = event.angleDelta().y()/120 or event.pixelDelta().y()/100
        if self._window is None or lane is None or not steps:
            return super().wheelEvent(event)
        # 同一绘制帧可能收到多次滚动。按该帧分栏求出指针在整个时窗内的相对位置。
        a, b = self._plotted_range
        anchor = (lane.stamp(event.position().x()) - a) / (b-a)
        if self._zoom(.8 ** max(-96., min(96., steps)), max(0., min(1., anchor))):
            event.accept()
        else:
            event.ignore()
