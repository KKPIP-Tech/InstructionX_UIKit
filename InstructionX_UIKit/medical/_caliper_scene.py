# -*- coding: utf-8 -*-
"""卡尺工具条、跨通道定位、局部样本放大和冻结异常提示。"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF

from ._render.controls import box, triangle
from ._render.view import label, pen, ink, clipped
from ._wave_scene import (
    AMBER, BAR, BRIGHT, CAPTION, CYAN, GRID, MINT, SCOPE,
    Lane, draw_gap, draw_trace, line, rate_label, time_label,
)

MUTED, INK = "medical.muted", "medical.ink"


def _value(value, precision=3, *, signed=False):
    return "—" if value is None else f"{value:{'+' if signed else ''}.{precision}f}".replace("-", "−")


def _duration(ns):
    return "—" if ns is None else f"{ns/1e6:g} ms"


def _dot(p, x, y, role, radius, fill):
    p.setPen(pen(role, 1))
    p.setBrush(ink(fill))
    p.drawEllipse(QRectF(x-radius, y-radius, 2*radius, 2*radius))
    p.setBrush(Qt.NoBrush)


class CaliperScene:
    def _action(self, key):
        if key in ("single", "dual", "interval"):
            self.set_mode(key)
        elif key == "align":
            self.set_aligned(not self._aligned)
        elif key == "snap":
            self.set_snap(not self._snap)
        elif key == "reset":
            self.reset()
        elif key == "latest":
            self.set_visible(False)
            self.parent().follow_latest()
        else:
            return False
        return True

    def _press(self, event):
        v = self.parent()
        if event.button() != Qt.LeftButton:
            return False
        pos = event.position()
        if v._hit(pos):
            return False
        lane = v._lane_at(pos)
        if lane is None or v._readonly or lane.name not in v._series:
            return False
        if v.viewing_mode == "live" or v._playing:
            v.freeze()
            self._ensure()
        distance = {k: abs(pos.x()-lane.x(v._series[name].sample(i).time_ns))
                    for k, (name, i) in self._points.items() if k == "A" or self._mode != "single"}
        self._active = min(distance, key=distance.get) if distance else "A"
        self._dragging = True
        self._history.append(dict(self._points))
        return self._move(event)

    def _move(self, event):
        if not self._dragging:
            return False
        v = self.parent()
        lane = v._lane_at(event.position())
        if lane is not None:
            stamp = lane.stamp(event.position().x())
            if not self._snap:
                self._pending[self._active] = stamp
            self._place(lane.name, v._series[lane.name].index_at(stamp), save=False)
        return True

    def _key(self, event):
        v = self.parent()
        key = event.key()
        if key in (Qt.Key_A, Qt.Key_B):
            self._active = "A" if key == Qt.Key_A or self._mode == "single" else "B"
            v._refresh()
            return True
        if key == Qt.Key_Escape:
            self.set_visible(False)
            return True
        if key == Qt.Key_Z and event.modifiers() & Qt.ControlModifier:
            return self.undo() if not v._readonly else True
        if key not in (Qt.Key_Left, Qt.Key_Right) or self._active not in self._points:
            return False
        if v._readonly:
            return True
        if v.viewing_mode == "live" or v._playing:
            v.freeze()
        name, i = self._points[self._active]
        step = 10 if event.modifiers() & Qt.ShiftModifier else 1
        index = i + (step if key == Qt.Key_Right else -step)
        self._pending.pop(self._active, None)
        self._place(name, max(0, min(len(v._series[name].times)-1, index)))
        return True

    def _paint(self, p):
        v = self.parent()
        w, h = v.width(), v.height()
        dark = v._input.ring is not None
        self._ensure()
        result = self.interval()
        self._dark = dark
        self._bg, self._fg = (BAR, BRIGHT) if dark else ("bg.base", INK)
        self._grid, self._muted = (GRID, CAPTION) if dark else ("border.strong", MUTED)
        self._roles = (CYAN, MINT) if dark else ("primary", "medical.teal")
        p.fillRect(QRectF(v.rect()), ink(SCOPE if dark else "bg.canvas"))
        if w < 260 or h < 172:
            label(p, QRectF(v.rect()), v._text("caliper"), self._fg)
            return
        top = self._header(p, dark)
        if not self._points:
            label(p, QRectF(0, top, w, h-top), v._text("empty"), self._muted)
            return
        margin = 18 if w >= 860 else 10
        bottom = h-(margin if dark else 46+margin)
        if w >= 600:
            panel = min(290, max(210, w*.29))
            chart = QRectF(margin, top+margin, w-3*margin-panel, bottom-top-margin)
            side = QRectF(chart.right()+margin, chart.y(), panel, chart.height())
        else:
            chart = QRectF(margin, top+margin, w-2*margin, max(82, bottom-top-margin-84))
            side = QRectF(chart.x(), chart.bottom()+8, chart.width(), 76)
        if dark and chart.height() >= 300:
            track = QRectF(chart.x(), chart.bottom()-96, chart.width(), 96)
            box(p, track, BAR)
            label(p, track.adjusted(14, 4, -12, -64), v._text("reviewRange"), BRIGHT, "md", align=Qt.AlignLeft)
            v._draw_overview(p, track.adjusted(18, 44, -18, -36))
            a, b = v.visible_range
            label(p, track.adjusted(96, 4, -12, -64), time_label(a)+" – "+time_label(b), CAPTION, "sm")
            chart.adjust(0, 0, 0, -112)
        self._chart(p, chart, result)
        self._side(p, side, result)
        if not dark:
            self._footer(p, result)

    def _header(self, p, dark):
        v = self.parent()
        w = v.width()
        compact = w < 810
        height = 58 if not compact or dark else 82
        p.fillRect(QRectF(0, 0, w, height), ink(self._bg))
        if dark:
            v._button(p, QRectF(16, 13, 106, 32), "latest", v._text("latest"), dark=True, active=True)
            a, b = v.visible_range
            frozen = v.viewing_mode in ("frozen", "review")
            label(p, QRectF(138, 0, w-152, height), (v._text("frozen" if frozen else "live") +
                  "   /   " + v._text("fixedWindow") + "  " + time_label(a)+" – "+time_label(b)),
                  CAPTION, "sm", align=Qt.AlignLeft)
            if w >= 780:
                label(p, QRectF(w-178, 0, 160, height), v._text("nonClinical"), CAPTION, "sm", align=Qt.AlignRight)
            return height
        label(p, QRectF(18, 0, 140, 38 if compact else height), v._text("caliper"),
              INK, "title.md", weight="bold", align=Qt.AlignLeft)
        if w > 390:
            label(p, QRectF(112, 0, w-130, 38 if compact else height), v._source_label + " / " + v._text("rawSample"),
                  MUTED, "sm", align=Qt.AlignLeft)
        x = 12 if compact else w-596
        y = 40 if compact else 13
        span = min(200., (w-x-26)*.38)
        box(p, QRectF(x, y, span, 32), "bg.muted")
        for i, k in enumerate(("single", "dual", "interval")):
            v._button(p, QRectF(x+2+i*span/3, y+2, span/3-4, 28), k, v._text(k), self._mode == k, compact=True)
        x += span+10
        step = (w-x-16)/2.7
        for k, enabled in (("align", self._aligned), ("snap", self._snap)):
            rect = QRectF(x, y, step-6, 32)
            v._buttons[k] = rect, v._text(k)
            box(p, QRectF(x+4, y+9, 14, 14), "primary" if enabled else "bg.base", "border.strong", 2)
            if enabled:
                p.setPen(pen("bg.base", 1.7))
                p.drawPolyline(QPolygonF([QPointF(x+7, y+16), QPointF(x+10, y+19), QPointF(x+15, y+13)]))
            label(p, rect.adjusted(24, 0, 0, 0), v._text(k), INK, "sm", align=Qt.AlignLeft)
            x += step
        v._button(p, QRectF(x, y, w-x-16, 32), "reset", v._text("reset"))
        return height

    def _chart(self, p, rect, result):
        v = self.parent()
        names = self._names()
        if not self._dark:
            box(p, rect, self._bg, "border", 6)
        plot = rect.adjusted(50, min(42, rect.height()*.23), -24, -min(40, rect.height()*.16))
        if plot.width() < 10 or plot.height() < 4:
            return
        a, b = v.visible_range
        row = plot.height()/len(names)
        step = (b-a)/1e6
        divisions = 5 if self._dark else 6
        n = 10*divisions
        for i in range(n+1):
            x = plot.x()+i*plot.width()/n
            p.setPen(pen(self._grid, .8 if i%5 == 0 else .5, opacity=.84 if i%5 == 0 else .46))
            line(p, x, plot.y(), x, plot.bottom())
            if i%10 == 0 and plot.width() >= 320 or i%20 == 0 and plot.width() < 320:
                text = f"{(a+(b-a)*i/n)/1e9:.1f}" if self._dark else f"{step*i/n:g}"
                label(p, QRectF(x-32, plot.bottom()+6, 64, 20), text, self._muted, "xs")
        if not self._dark:
            label(p, QRectF(rect.x(), plot.bottom()+6, 44, 20), "ms", MUTED, "sm")
            for i in range(50):
                y = plot.y()+i*plot.height()/49
                p.setPen(pen(self._grid, .8 if i%5 == 0 else .5, opacity=.8 if i%5 == 0 else .5))
                line(p, plot.x(), y, plot.right(), y)
        active = self._points.get(self._active, self._points["A"])[0]
        marks = []
        for i, s in enumerate((result["a"], result["b"])):
            if s is None:
                continue
            key = "AB"[i]
            stamp = self._pending.get(key, s.time_ns)
            x = plot.x()+(stamp-a)*plot.width()/(b-a)
            marks.append((x, s, self._roles[i], key))
        if len(marks) == 2:
            lo, hi = sorted(m[0] for m in marks)
            selection = QRectF(lo, plot.y(), hi-lo, plot.height()).intersected(plot)
            if not selection.isEmpty():
                p.fillRect(selection, ink(self._roles[1], .14 if self._mode == "interval" else .09))
            if hi-lo >= 74 and plot.left() <= lo and hi <= plot.right():
                label(p, QRectF(lo+12, plot.y()-34, hi-lo-24, 28), _duration(result["delta_ns"]),
                      self._fg, "sm", weight="semibold")
        lines = getattr(p, "wave_lines", None) if len(names) <= 32 else None
        for i, name in enumerate(names):
            y = plot.top()+i*row
            data = v._series[name]
            rect_row = QRectF(plot.left(), y, plot.width(), row)
            is_active = name == active
            role = self._roles[0] if is_active else MINT if self._dark else INK
            label(p, QRectF(rect.left()+5, y, 40, row), name,
                  role if is_active else self._muted, "md", weight="semibold")
            if is_active:
                box(p, QRectF(rect.left()+6, y+4, 3, max(2, row-8)), role, radius=1)
            if self._dark:
                p.setPen(pen(GRID, .75))
                line(p, plot.left(), y+row, plot.right(), y+row)
            lane = Lane(name, rect_row, (a, b), y+.55*row, .43*row/data.scale, role)
            v._plots.append(lane)
            width = 1.6 if is_active else 1.25
            direct = lines is not None and lines.trace(lane, data, width)
            if not direct:
                draw_trace(p, lane, data, v.devicePixelRatioF(), width=width)
            for gap in data.gaps((a, b)):
                draw_gap(p, lane, gap, v._text("gap"), self._dark)
            for x, point, tone, key in marks:
                if not self._aligned and point.channel.key != name or not plot.left() <= x <= plot.right():
                    continue
                sample = data.sample_at(point.time_ns)
                dot = None
                if sample is not None and not sample.quality:
                    dot = (lane.y(data.values[data.index_at(point.time_ns)]), 4., self._bg)
                if direct:
                    lines.marker(x, y, y+row, tone, 1.3, dot=dot)
                else:
                    p.setPen(pen(tone, 1.3))
                    line(p, x, y, x, y+row)
                    if dot is not None:
                        _dot(p, x, dot[0], self._bg, 4., tone)
        v._event_marks(p, dark=self._dark)
        for x, _, tone, key in marks:
            if plot.left() <= x <= plot.right():
                badge = QRectF(x-12, plot.top()-32, 24, 24)
                box(p, badge, tone)
                label(p, badge, key, SCOPE if self._dark else "bg.base", "sm", weight="semibold")
                triangle(p, x, plot.bottom(), -5, tone)

    def _side(self, p, rect, result):
        v = self.parent()
        reason = result["reason"]
        if self._dark and rect.height() >= 340:
            self._stream(p, QRectF(rect.left(), rect.top(), rect.width(), 154))
            rect = rect.adjusted(0, 166, 0, 0)
        box(p, rect, self._bg, self._grid, 6)
        x, y, width = rect.x()+16, rect.y()+8, rect.width()-32
        a, b = result["a"], result["b"]
        point = b if b and self._active == "B" else a
        tall = rect.height() >= 170
        if tall:
            label(p, QRectF(x, y, width-46, 27), v._text("leads", lead=point.channel.key),
                  self._fg, "title.sm", align=Qt.AlignLeft, weight="bold")
            label(p, QRectF(x+width-64, y, 64, 27), "B − A" if b else "A", self._muted,
                  "sm", align=Qt.AlignRight)
            y += 38
        amp = _value(result["delta_value"], signed=True)
        if result["unit"]:
            amp += " " + result["unit"]
        for i, (key, text) in enumerate((("timeDiff", _duration(result["delta_ns"])), ("ampDiff", amp))):
            left = x+width*i*.46
            room = width*(.54 if i else .45)
            label(p, QRectF(left, y, room, 22), v._text(key), self._muted, "sm", align=Qt.AlignLeft)
            label(p, QRectF(left, y+20, room, 32), text, self._fg,
                  "title.md" if width >= 220 else "md", weight="bold", align=Qt.AlignLeft)
        if not tall:
            return
        y += 62
        p.setPen(pen(self._grid))
        line(p, x, y, x+width, y)
        y += 6
        if rect.height() >= 268:
            for dx, key in ((0, "cursor"), (.24, "at"), (.66, "amp")):
                label(p, QRectF(x+dx*width, y, width*.32, 24), v._text(key), self._muted,
                      "xs", align=Qt.AlignLeft)
            y += 24
        for i, s in enumerate((a, b)):
            if s is None:
                continue
            badge = QRectF(x, y+3, 26, 24)
            box(p, badge, self._roles[i])
            label(p, badge, "AB"[i], SCOPE if self._dark else "bg.base", "sm")
            dt = s.time_ns-v.visible_range[0]
            label(p, QRectF(x+32, y, width*.45, 30), _duration(dt), self._fg, "sm")
            value = (_value(s.value)+" "+s.channel.unit if s.value is not None else
                     v._text("gap") if s.quality else str(s.raw))
            label(p, QRectF(x+width*.54, y, width*.46, 30), value, self._fg, "sm", align=Qt.AlignRight)
            y += 32
        remaining = rect.bottom()-y-12
        if reason and reason != "choose" and remaining > 24:
            alert = QRectF(x-4, y+4, width+8, min(60, remaining))
            role = AMBER if self._dark else "instrument.draft"
            box(p, alert, role, alpha=.14)
            label(p, alert.adjusted(8, 0, -8, -max(0, alert.height()-28)),
                  v._text("invalidMeasure") if result["gap_ns"] else v._text(reason),
                  role, "sm", weight="bold", align=Qt.AlignLeft)
            if result["gap_ns"] and remaining > 44:
                label(p, alert.adjusted(8, 26, -8, 0), v._text("missingMs", time=f"{result['gap_ns']/1e6:g}"),
                      self._fg, "xs", align=Qt.AlignLeft)
        elif remaining >= 112:
            self._zoom(p, QRectF(x, y+12, width, remaining-12), point)

    def _zoom(self, p, rect, point):
        v = self.parent()
        data = v._series[point.channel.key]
        stamp = point.time_ns
        dt = 10_000_000
        left, right = stamp-dt, stamp+dt
        panel = rect.adjusted(0, 38, 0, -30)
        if panel.height() < 28:
            return
        p.setPen(pen(self._grid))
        line(p, rect.left(), rect.top(), rect.right(), rect.top())
        label(p, rect.adjusted(0, 4, -76, -rect.height()+34), v._text("zoomSample"), self._fg,
              "sm", weight="bold", align=Qt.AlignLeft)
        label(p, QRectF(rect.right()-84, rect.top()+4, 84, 30), self._active+" ± 10 ms",
              self._muted, "sm", align=Qt.AlignRight)
        box(p, panel, SCOPE if self._dark else "bg.subtle")
        i, j = data.range_indices((left, right+1))
        values = data.values[i:j][data.valid[i:j]]
        if not len(values):
            return
        lo, hi = float(values.min()), float(values.max())
        area = panel.adjusted(10, 8, -10, -8)
        tone = self._roles[0 if self._active == "A" else 1]
        p.setPen(pen(tone, 1., True))
        line(p, area.center().x(), panel.y()+4, area.center().x(), panel.bottom()-4)
        for a, b in data.runs:
            pts = QPolygonF()
            for n in range(max(a, i), min(b, j)):
                x = area.x() + (int(data.times[n])-left)*area.width()/(right-left)
                y = area.center().y() if hi == lo else area.bottom()-(data.values[n]-lo)/(hi-lo)*area.height()
                pts.append(QPointF(x, y))
            if len(pts) < 1:
                continue
            if len(pts) >= 2:
                p.setPen(pen(tone, 1.))
                p.drawPolyline(pts)
            for pt in pts:
                center = abs(pt.x()-area.center().x()) < .1
                _dot(p, pt.x(), pt.y(), tone, 4 if center else 2.5, tone if center else self._bg)
        for i, t in enumerate((left, stamp, right)):
            x = area.x()+i*area.width()/2
            text = f"{(t-v.visible_range[0])/1e6:g}"
            label(p, QRectF(x-26, panel.bottom()+6, 52, 22), text, self._muted, "xs")

    def _stream(self, p, rect):
        v = self.parent()
        ok = v.input_state == "live"
        tone = MINT if ok else AMBER
        box(p, rect, tone, tone, 6, .12)
        x, y, w = rect.x()+16, rect.y()+10, rect.width()-32
        label(p, QRectF(x, y, w, 28), v._text(v.input_state), tone, "title.sm", weight="bold", align=Qt.AlignLeft)
        heads = v._input.ring.status()[1]
        last = max((head[-1] for head in heads.values()), default=None)
        local = v._clock_map.local(last) if last is not None and v._clock_map else None
        now = v._clock()
        source = time_label(last) if last is not None else "—"
        age = f"{(now-local)/1e9:.2f} s" if local is not None else v._text("unknown")
        for i, (key, text) in enumerate((("lastTime", source), ("elapsed", age))):
            label(p, QRectF(x, y+32+i*26, w, 26), v._text(key), self._muted, "sm", align=Qt.AlignLeft)
            label(p, QRectF(x+68, y+32+i*26, w-68, 26), text,
                  tone if i else self._fg, "sm", align=Qt.AlignRight)
        v._button(p, QRectF(x, y+100, w, 32), "latest", v._text("latest"), dark=True, active=True)

    def _footer(self, p, result):
        v = self.parent()
        width, y = v.width(), v.height()-46
        p.fillRect(QRectF(0, y, width, 46), ink(self._bg))
        data = v._series[result["a"].channel.key]
        step = v._text("step", ms=f"{1000/float(data.rate):g}")
        label(p, QRectF(18, y, width-212, 46), rate_label(data.rate)+"   /   "+step,
              self._muted, "sm", align=Qt.AlignLeft)
        label(p, QRectF(width-192, y, 174, 46), v._text(result["reason"] or "sameRun"),
              "instrument.draft" if result["reason"] else MUTED, "sm", align=Qt.AlignRight)
