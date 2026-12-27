# -*- coding: utf-8 -*-
"""媒体概览、时间标尺和轨道共享的一次绘制及命中。"""

from fractions import Fraction
from math import ceil, floor, log10, ulp

from PySide6.QtCanvasPainter import QCanvasPath
from PySide6.QtCore import QEvent, QRectF, Qt

from ..i18n import tr
from ..theme import T
from ._surface import Surface, ink
from ._targets import hit_size, edge_radius
from .timing import MediaWindow, rational


def _steps(duration, width, rate, min_pixels):
    fraction = duration * min_pixels * rate / max(1, width)
    power = max(0, floor(log10(float(fraction)))) if fraction > 1 else 0
    major = next(n*10**power for n in (1, 2, 5, 10) if n*10**power >= fraction)
    minor = next(n for n in (10, 5, 2, 1)
                 if major % n == 0 and major*width >= n*4*rate*duration)
    return Fraction(major, rate), minor


class Ruler(Surface):
    """导航、循环和拖动定位互斥，轨道可追加命中层。"""

    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.drag = self.skim = self.preview = None
        self.lanes = None
        self.overview = True
        self._peaks_key = self._peaks_path = None
        self.setMinimumHeight(212)

    def left(self):
        return self.lanes.gutter() if self.lanes else T("layout.gutter")

    def span(self):
        return max(1, self.width()-self.left()-T("layout.gutter"))

    def band(self):
        return 108 if self.overview else 8

    def top(self):
        return self.band()+64

    def x(self, seconds, window=None):
        window = window or self.owner._window
        return self.left()+float(window.x(seconds, self.span()))

    def at(self, x, window=None):
        window = window or self.owner._window
        return window.at(x-self.left(), self.span())

    def frame_at(self, x, *, endpoint=False):
        v = self.owner
        t = self.at(x)*v._clock.rate
        frame = floor(t)
        # 仅校正由屏幕浮点坐标往返产生的舍入误差，切点左侧仍命中上一帧。
        if isinstance(x, float) and t != frame:
            distance = (frame+1-t)*self.span()/(v._window.duration*v._clock.rate)
            if distance < 8*ulp(float(self.width())):
                frame += 1
        return v._clamp(frame, endpoint=endpoint)

    @staticmethod
    def _bars(samples, x, width):
        n = len(samples)
        step = max(1, ceil(n/max(1, width/2)))
        for i in range(0, n, step):
            height = max(samples[i:i+step])*18
            if height > 0:
                px = x+(i+.5)*width/n
                yield px, 50-height, px, 50+height

    def _peaks(self, p, samples, x, width):
        if not samples:
            return
        if not p.gpu:
            p.lines(self._bars(samples, x, width), "text.secondary")
            return
        key = samples, x, width
        if self._peaks_key != key:
            path = QCanvasPath(min(len(samples)*2, width+2))
            for a, b, c, d in self._bars(samples, x, width):
                path.moveTo(a, b)
                path.lineTo(c, d)
            self._peaks_key, self._peaks_path = key, path
        p.path(self._peaks_path, border="text.secondary")

    def _static_key(self):
        lanes, v = self.lanes, self.owner
        if lanes is None or lanes.review or lanes.curves:
            return None
        tools = lanes.tools
        return (v._window, v._bounds, v._unit, v._sample_rate, v._clock, v._origin, v._loop, self.preview,
                self.overview, tools.selected, tools.track, tools.links, lanes.offset, hit_size(self),
                frozenset(tools.collapsed), frozenset(lanes.expanded))

    def _draw_static(self, p):
        v = self.owner
        w, bounds, clock = v._window, v._bounds, v._clock
        x, width, y = self.left(), self.span(), self.band()
        h = self.height()
        if self.overview:
            p.text(QRectF(x, 0, width/2, 24), tr(v, "media.overview"), "text.secondary")
            p.text(QRectF(x+width/2, 0, width/2, 24),
                   v._format(bounds.end) if bounds else tr(v, "media.live"), align="right")
            nav = QRectF(x, 28, width, 44)
            p.box(nav, "bg.muted", T("radius.sm"))
            if bounds:
                self._peaks(p, v._overview, x, width)
                a, b = self.x(w.start, bounds), self.x(w.end, bounds)
                p.box(QRectF(a, 28, b-a, 44), ink("primary.subtle", .76),
                      T("radius.sm"), border="primary")
                for edge in (a, b):
                    p.box(QRectF(edge-3, 28, 6, 44), "primary", 2)
            p.text(QRectF(x, 78, width*.32, 24), tr(v, "media.workRange"), "text.secondary")
            p.text(QRectF(x+width*.32, 78, width*.68, 24),
                   v._format(w.start)+"  –  "+v._format(w.end), align="right")
        p.box(QRectF(x, y, width, 64), "bg.subtle", T("radius.sm"))
        loop = self.preview if self.preview is not None else v._loop
        with p.clip(QRectF(x-1, y-1, width+2, 66)):
            if loop:
                a, b = (self.x(Fraction(i, clock.rate)) for i in loop)
                if a <= x+width and b >= x:
                    p.box(QRectF(max(a, x), y, min(b, x+width)-max(a, x), 64), "primary.subtle")
                for edge in (a, b):
                    if x <= edge <= x+width:
                        p.line(edge, y, edge, y+24, "primary", 2)
                        p.line(edge, y+48, edge, y+64, "primary", 2)
                if b-a > 60:
                    p.text(QRectF(a+6, y, 42, 24), tr(v, "media.inPoint"), "primary")
                    p.text(QRectF(b-48, y, 42, 24), tr(v, "media.outPoint"), "primary", "right")
            self._ticks(p, x, width, y)
        p.line(x, y+64, x+width, y+64, "border.strong")
        if self.lanes:
            self.lanes.draw(p, self, self.top(), h)

    def _draw(self, p):
        p.static_layer()
        v, h = self.owner, self.height()
        x, width, y = self.left(), self.span(), self.band()
        if self.overview and v._bounds:
            now = self.x(v._pts, v._bounds)
            if x <= now <= x+width:
                p.line(now, 28, now, 72, "primary", 2)
        if self.lanes:
            self.lanes.draw_feedback(p, h)
        px = self.x(v._pts)
        visible = x <= px < x+width
        if visible:
            p.polygon(((px-6, y+2), (px+6, y+2), (px+6, y+10),
                       (px, y+16), (px-6, y+10)), "primary")
            p.line(px, y+16, px, y+24, "primary", 2)
            p.line(px, y+48, px, h if self.lanes else h-26, "primary", 2)
        if not self.lanes:
            label = v._format(v._pts)
            if not visible:
                label = "← " + label if px < x else label + " →"
            size = min(148, width)
            center = min(x+width-size, max(x, px-size/2))
            p.text(QRectF(center, h-26, size, 26), label, "primary", "center", "md", True)
        target = v._queue.pending.get("position")
        frame = self.skim if self.skim is not None else (target.value if target else None)
        if frame is not None:
            px = self.x(Fraction(frame, v._clock.rate))
            if x <= px <= x+width:
                p.lines(((px, i, px, i+4) for i in range(y, h, 8)), "warning", 1.5)
        if self.hasFocus():
            p.box(QRectF(self.rect()).adjusted(1, 1, -1, -1), None, T("radius.sm"), border="focus")

    def _ticks(self, p, x, width, y):
        v = self.owner
        w, rate = v._window, v._clock.rate
        label_width = max(86, self.fontMetrics().horizontalAdvance(v._format(w.end))+12)
        major, count = _steps(w.duration, width, rate, label_width)
        if v._unit == "tc" and w.duration*label_width >= width:
            major, count = _steps(w.duration, width, Fraction(1), label_width)
            count = next(n for n in (10, 5, 2, 1) if major*width >= n*5*w.duration)
        if width < 320:
            count = 1
        gap = major / count
        lines = []
        last_label = -1e6
        first = ceil(w.start/gap)
        origin = x+float((first*gap-w.start)*width/w.duration)
        step = float(gap*width/w.duration)
        for k in range(first, floor(w.end/gap)+1):
            tx = origin+(k-first)*step
            big = k % count == 0
            lines.append((tx, y+(52 if big else 58), tx, y+64))
            if big:
                lw = min(label_width, width)
                pos = max(x, min(tx-lw*.5, x+width-lw))
                if pos >= last_label+lw or not k:
                    last_label = pos
                    p.text(QRectF(pos, y+24, lw, 24), v._format(k*gap), "text.secondary",
                           "left" if pos == x else "right" if pos == x+width-lw else "center")
        p.lines(lines, "border.strong")

    def mousePressEvent(self, event):
        v = self.owner
        if event.button() not in (Qt.LeftButton, Qt.MiddleButton):
            if self.lanes and self.lanes.press(event):
                return
            super().mousePressEvent(event)
            return
        self.setFocus(Qt.MouseFocusReason)
        x, y = event.position().toTuple()
        if event.button() == Qt.MiddleButton:
            kind = "pan"
        elif self.overview and 24 <= y <= 76 and v._bounds:
            a, b = self.x(v._window.start, v._bounds), self.x(v._window.end, v._bounds)
            if min(abs(a-x), abs(b-x)) <= edge_radius(self, 8):
                kind = "left" if abs(a-x) < abs(b-x) else "right"
            else:
                if not a <= x < b:
                    v._center(self.at(x, v._bounds))
                kind = "nav"
        elif self.band() <= y < self.band()+24 and v._bounds:
            kind = "range"
            if v._loop:
                a, b = (self.x(Fraction(f, v._clock.rate)) for f in v._loop)
                if min(abs(a-x), abs(b-x)) <= edge_radius(self, 8):
                    kind = "in" if abs(a-x) < abs(b-x) else "out"
                elif a < x < b:
                    kind = "move"
        elif self.lanes and y >= self.top() and self.lanes.press(event):
            self.drag = ("lane",)
            return
        elif y >= self.band() and x >= self.left() and v._bounds:
            kind = "seek"
        else:
            return
        self.drag = kind, x, v._window, v._loop
        self._move(x)
        event.accept()

    def _move(self, x):
        v = self.owner
        kind, start, w, loop = self.drag
        if kind in ("nav", "pan", "left", "right"):
            bounds = w if kind == "pan" else v._bounds
            delta = rational(x-start)*bounds.duration/self.span()
            tick = 1/v._clock.rate
            if kind == "left":
                new = MediaWindow(max(bounds.start, min(w.start+delta, w.end-tick)), w.end)
            elif kind == "right":
                new = MediaWindow(w.start, min(bounds.end, max(w.end+delta, w.start+tick)))
            else:
                new = w.moved(-delta if kind == "pan" else delta)
            v._window_to(new, kind, self.at(x, w))
        elif kind == "seek":
            self.skim = self.frame_at(x)
            v.scrubbed.emit(self.skim)
            v._refresh()
        else:
            a, b = self.frame_at(start, endpoint=True), self.frame_at(x, endpoint=True)
            if kind == "move":
                length = loop[1]-loop[0]
                a = min(v._end_frame()-length, max(v._start_frame(), loop[0]+b-a))
                b = a + length
            elif kind == "in":
                a = loop[1]
            elif kind == "out":
                a = loop[0]
            self.preview = tuple(sorted((a, b)))
            v._refresh()

    def mouseMoveEvent(self, event):
        if self.drag and self.drag[0] == "lane":
            self.lanes.move(event)
        elif self.drag:
            self._move(event.position().x())
        elif self.lanes:
            self.lanes.hover(event)

    def mouseReleaseEvent(self, event):
        if not self.drag:
            super().mouseReleaseEvent(event)
            return
        kind = self.drag[0]
        if kind == "lane":
            self.drag = None
            self.lanes.release(event)
            return
        self._move(event.position().x())
        frame, loop = self.skim, self.preview
        self.drag = self.skim = self.preview = None
        if kind == "seek":
            self.owner.request_seek(frame)
        elif loop:
            self.owner.request_loop(loop)
        else:
            self.owner._refresh()

    def cancel(self):
        if self.lanes:
            self.lanes.cancel()
        self.drag = self.skim = self.preview = None
        self.owner._refresh()

    def wheelEvent(self, event):
        if not self.drag:
            if self.lanes and self.lanes.wheel(event):
                return
            dy = event.angleDelta().y() or event.pixelDelta().y()
            if dy:
                self.owner.zoom(Fraction(5, 4) if dy > 0 else Fraction(4, 5),
                                event.position().x()-self.left(), self.span())
                event.accept()
                return
        event.ignore()

    def event(self, event):
        if event.type() in (QEvent.FocusOut, QEvent.Hide, QEvent.WindowDeactivate):
            if getattr(self, "drag", None):
                self.cancel()
            if hasattr(self, "_canvas"):
                self.redraw()
        elif event.type() == QEvent.FocusIn:
            self.redraw()
        return super().event(event)
