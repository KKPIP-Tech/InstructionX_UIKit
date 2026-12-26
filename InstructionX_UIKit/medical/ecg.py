# -*- coding: utf-8 -*-
"""十二导联纸面和同步监看。导联顺序独立于输入文件列顺序。"""

from __future__ import annotations

from math import ceil, isfinite
from time import monotonic_ns

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPolygonF

from ._render.controls import box, triangle
from ._render.view import clipped, ink, label, pen
from ._signals import SECOND
from ._wave_scene import (
    AMBER, BAR, BRIGHT, CAPTION, CYAN, GRID, MINT, SCOPE,
    Lane, baseline, draw_gap, draw_trace, line, rate_label, ticks, time_label, vertical_grid,
)
from .wave import WaveformView

PAPER = "medical.paper"
ROSE = "medical.rose"
INK = "medical.ink"
MUTED = "medical.muted"
LEADS = ("I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6")
LAYOUTS = {"3x4": (3, 4), "6x2": (6, 2), "12x1": (12, 1)}


def _layout_name(layout):
    return layout.replace("x", " × ")


def _mv(channel):
    if channel.scale is None:
        return None
    return {"V": 1000., "mV": 1., "µV": .001, "μV": .001, "uV": .001}.get(channel.unit)


class EcgView(WaveformView):
    """历史连续分栏与实时同步导联。纸格只表示相对时基和增益。"""

    lead_selected = Signal(object)
    layout_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto", clock=monotonic_ns):
        super().__init__(parent, backend=backend, clock=clock)
        self._layout = "3x4"
        self._rhythm = "II"
        self._speed = 25.
        self._gain = 10.
        self._arrangement = "sequential"
        self._layout_revision = 0
        self._lead_keys = LEADS
        self._lead_labels = {}
        self._calibrations = []
        self._grid_mm = 0.
        self._last_lead = None
        self._speeds = self._paper_gains = ()
        self._pulse = None
        self._marks = ()
        self._alert = None
        self._vertical = self._max_vertical = 0.
        self._event_row = None
        self._paper_area = None

    @property
    def lead_layout(self):
        return self._layout

    @property
    def rhythm(self):
        return self._rhythm

    @property
    def arrangement(self):
        return self._arrangement

    @property
    def speed(self):
        return self._speed

    def _layout_changed(self):
        self._layout_revision += 1
        self._changed()
        self.layout_changed.emit(dict(layout=self._layout, arrangement=self._arrangement,
                                      rhythm=self._rhythm, revision=self._layout_revision))

    def set_layout(self, layout):
        """3x4、6x2、12x1。先按列再按行放置，不将缺失导联向前挤。"""
        if layout not in LAYOUTS:
            raise ValueError("ecg.layout")
        self._layout = layout
        self._vertical = 0.
        self._layout_changed()

    def set_arrangement(self, value):
        if value not in ("sequential", "synchronous"):
            raise ValueError("ecg.arrangement")
        if value == "sequential" and self._input.ring is not None and self._watch == "live":
            raise ValueError("ecg.live")
        self._arrangement = value
        self._layout_changed()

    def set_leads(self, keys=LEADS, *, labels=None):
        """允许指定十二个输入键。显示标签不参与取数。"""
        keys = tuple(keys)
        if len(set(keys)) != 12 or len(keys) != 12 or not all(isinstance(k, str) and k for k in keys):
            raise ValueError("ecg.leads")
        self._lead_keys = keys
        self._lead_labels = dict(labels or {})
        self._layout_changed()

    def set_rhythm(self, key="II"):
        """设置长节律条，传 None 关闭。"""
        if key is not None and (not isinstance(key, str) or not key):
            raise ValueError("ecg.rhythm")
        self._rhythm = key
        self._layout_changed()

    def set_paper_controls(self, *, speeds=(), gains=(), pulse=None):
        """配置可选相对标尺和参考脉冲 (mV, ms)。未传的选单及脉冲不展示。"""
        def numbers(values, high):
            if not isinstance(values, (tuple, list)) or len(values) > 128 or any(
                type(x) not in (float, int) or not 1 <= x <= high for x in values
            ):
                raise ValueError("ecg.options")
            return tuple(dict.fromkeys(map(float, values)))
        speeds = numbers(speeds, 200)
        gains = numbers(gains, 100)
        if pulse is not None:
            if not isinstance(pulse, (tuple, list)) or len(pulse) != 2 or any(
                type(x) not in (float, int) or not 0 < x <= 1e9 for x in pulse
            ):
                raise ValueError("ecg.pulse")
            pulse = tuple(map(float, pulse))
        self._speeds, self._paper_gains, self._pulse = speeds, gains, pulse
        self._layout_changed()

    def set_speed(self, mm_per_second):
        """调走速时同步调整可见时间，保持纸格与幅值的相对比例。"""
        if not isfinite(mm_per_second) or not 1 <= mm_per_second <= 200:
            raise ValueError("ecg.speed")
        seconds = self._requested_duration/SECOND * self._speed/mm_per_second
        if not .001 <= seconds <= 86400:
            raise ValueError("ecg.time")
        self._speed = float(mm_per_second)
        self.set_window(seconds)
        self._layout_changed()

    def set_gain(self, value, *, channel=None):
        """所有可标定导联共享 mm/mV，避免行间相对增益不一致。"""
        if channel is not None or not isfinite(value) or not 1 <= value <= 100:
            raise ValueError("ecg.gain")
        super().set_gain(value)
        self._layout_changed()

    def set_events(self, events):
        self._marks = tuple((int(stamp), str(note)) for stamp, note in events)
        self._refresh()

    def _reset(self):
        super()._reset()
        self._last_lead = None
        self._marks = ()
        self._event_row = None
        self._vertical = 0.

    def _position_event(self, event):
        if not event.channel or self._layer_tool is not None and self._layer_tool.visible:
            return super()._position_event(event)
        keys = [self._find(lead) for lead in self._lead_keys]
        if event.channel not in keys:
            return super()._position_event(event)
        rows, columns = LAYOUTS[self._layout]
        col, row = divmod(keys.index(event.channel), rows)
        if self._arrangement == "synchronous":
            col = 0
        # 连续分栏的每个导联仅占一段。允许边栏留空，绝不把标记画到其他导联。
        self._playing = None
        self._start = event.time_ns-round((col+.5)*self._duration/columns)
        self._event_row = row
        self._sync_timer()
        self._changed()

    def bind_source(self, token, **options):
        receive = super().bind_source(token, **options)
        self._arrangement = "synchronous"
        self._layout_changed()
        return receive

    def follow_latest(self):
        if self._input.ring is not None:
            self._arrangement = "synchronous"
        super().follow_latest()
        self._layout_changed()

    def _find(self, lead):
        if lead in self._series:
            return lead
        if lead in LEADS and lead.upper() in self._series:
            return lead.upper()
        return lead

    def _title(self, lead):
        return self._lead_labels.get(lead, lead)

    def _rate_text(self):
        rates = {s.rate for s in self._series.values()}
        if not rates:
            return self._text("waiting")
        return rate_label(next(iter(rates))) if len(rates) == 1 else self._text("multiRate")

    def _picked(self, lane, point):
        sample = self.sample_at(lane.name, lane.stamp(point.x()))
        self._last_lead = lane.name
        self._refresh()
        if self._window is not None:
            self.lead_selected.emit(dict(lead=lane.name, span=lane.span, sample=sample,
                                         revision=self._layout_revision, token=self._window.token,
                                         rhythm=lane.rhythm))
            super()._picked(lane, point)

    def _action(self, key):
        if key in LAYOUTS:
            self.set_layout(key)
        elif key == "layout":
            self._choice(key, [(k, _layout_name(k)) for k in LAYOUTS], self._layout, self.set_layout)
        elif key == "speed" and self._speeds:
            self._choice(key, [(v, f"{v:g} mm/s") for v in self._speeds], self._speed, self.set_speed)
        elif key == "gain" and self._paper_gains:
            self._choice(key, [(v, f"{v:g} mm/mV") for v in self._paper_gains], self._gain, self.set_gain)
        elif key == "rhythm":
            self._choice(key, [(None, self._text("noRhythm"))] +
                         [(k, self._text("rhythm", lead=self._title(k))) for k in self._lead_keys],
                         self._rhythm, self.set_rhythm)
        elif key == "arrangement":
            self.set_arrangement("synchronous" if self._arrangement == "sequential" else "sequential")
        elif key == "review":
            if self._watch == "live":
                self.freeze()
            else:
                self.follow_latest()
        else:
            super()._action(key)

    def _paint(self, p):
        self._begin()
        self._max_vertical = 0.
        self._paper_area = None
        self._calibrations.clear()
        self._alert = None
        if self._layer_tool is not None and self._layer_tool.visible:
            self._layer_tool._paint(p)
        elif self._input.ring is not None and self._arrangement == "synchronous":
            self._monitor(p)
        else:
            self._paper(p)

    def _paper_header(self, p):
        w = self.width()
        compact, narrow = w < 732, w < 580
        height = 88 if compact else 58
        pos = 12 if compact else max(206, w-620)
        y = 46 if compact else 13
        p.fillRect(QRectF(0, 0, w, height), ink("bg.base"))
        left = 12 if compact else 20
        title_w = label(p, QRectF(left, 0, 180, 42 if compact else height),
                        self._text("ecg"), INK, "title.md", align=Qt.AlignLeft, weight="bold")
        x = left + title_w + 16
        detail = self._source_label
        if self._window is not None and (compact or pos-x > 92 or not detail):
            detail = (detail+" / " if detail else "") + f"{self._duration/SECOND:g} s"
        label(p, QRectF(x, 0, (w-12 if compact else pos-8)-x, 42 if compact else height),
              detail, MUTED, "sm", align=Qt.AlignLeft)
        room = w-pos-left
        gap = 6 if narrow else 12
        group = (room-3*gap) * (.21 if narrow else .42)
        if narrow:
            self._button(p, QRectF(pos, y, group, 32), "layout", _layout_name(self._layout))
        else:
            box(p, QRectF(pos, y, group, 32), "bg.muted")
            for i, k in enumerate(LAYOUTS):
                self._button(p, QRectF(pos+i*group/3+2, y+2, group/3-4, 28),
                             k, _layout_name(k), self._layout == k, compact=True)
        pos += group + gap
        step = (room-group-3*gap)/3
        rhythm = self._text("rhythm", lead=self._title(self._rhythm)) if self._rhythm else self._text("noRhythm")
        for i, (key, value) in enumerate((("speed", f"{self._speed:g} mm/s"),
                                         ("gain", f"{self._gain:g} mm/mV"), ("rhythm", rhythm))):
            if (key == "speed" and not self._speeds) or (key == "gain" and not self._paper_gains):
                label(p, QRectF(pos+(step+gap)*i, y, step, 32), value, INK, "sm")
                continue
            self._button(p, QRectF(pos+(step+gap)*i, y, step, 32), key, value,
                         key == "rhythm" and self._rhythm is not None, solid=True)
        p.setPen(pen("border"))
        line(p, 0, height, w, height)
        return height

    def _paper(self, p):
        w, h = self.width(), self.height()
        p.fillRect(QRectF(self.rect()), ink("bg.canvas"))
        if w < 242 or h < 172:
            label(p, QRectF(self.rect()), self._text("ecg"), INK)
            return
        header = self._paper_header(p)
        footer = 46 if w >= 660 else 62
        margin = 18 if w >= 840 else 10
        area = QRectF(margin, header+margin, w-2*margin, max(36, h-header-footer-2*margin))
        rows, cols = LAYOUTS[self._layout]
        left = area.left()+max(30., min(w*.16, max(w*.055, w*.25/(self._duration/SECOND))))
        right = area.right()-margin
        a, b = self.visible_range
        duration = b-a
        per_column = duration/cols
        step = (right-left)/cols
        mm = (right-left)/(self._speed * duration/SECOND)
        count = rows+int(self._rhythm is not None)
        row = max((area.height()-14)/count, 40, mm*self._gain*1.65)
        if row > area.height()-14:
            row = max(28, area.height()-14)
        self._paper_area = area.adjusted(0, 0, 0, -16)
        self._max_vertical = max(0, row*count-area.height()+14)
        if self._event_row is not None:
            self._vertical = max(0., row*(self._event_row+.5)-self._paper_area.height()*.5)
            self._event_row = None
        self._vertical = min(self._vertical, self._max_vertical)
        self._grid_mm = mm
        p.fillRect(area, ink(PAPER))
        with clipped(p, self._paper_area):
            self._grid(p, area, left, area.y()+.69*row-self._vertical, mm)
            for r in range(rows+int(self._rhythm is not None)):
                strip = r == rows
                y = area.top()+r*row-self._vertical
                if y+row <= area.top() or y >= self._paper_area.bottom():
                    continue
                baseline = y + row*.69
                self._calibrate(p, area, left, baseline, mm, row)
                for col in range(1 if strip else cols):
                    lead = self._rhythm if strip else self._lead_keys[r+rows*col]
                    key = self._find(lead)
                    rect = QRectF(left+col*step, y, right-left if strip else step, row)
                    if strip:
                        span = a, b
                    else:
                        n = col if self._arrangement == "sequential" else 0
                        span = a+round(n*per_column), a+round((n+1)*per_column)
                    if col:
                        p.setPen(pen(ROSE, 1., True, .93))
                        line(p, rect.x(), y+4, rect.x(), y+row-4)
                    self._paper_trace(p, lead, key, rect, span, baseline, mm, strip)
            self._annotations(p)
        self._paper_ticks(p, area, left, right, a, b, cols)
        if self._max_vertical > .01:
            length = self._paper_area.height()
            size = max(12., length*length/(length+self._max_vertical))
            y = area.top()+(length-size)*self._vertical/self._max_vertical
            box(p, QRectF(area.right()-5, y, 4, size), MUTED, radius=2, alpha=.8)
        box(p, area, None, "border", 2)
        if self._window is None:
            rect = QRectF(0, 0, min(w-36, 320), 38)
            rect.moveCenter(area.center())
            box(p, rect, "bg.base", "border")
            label(p, rect.adjusted(8, 0, -8, 0), self._text("empty"), MUTED)
        self._paper_footer(p, footer, per_column/SECOND)

    def _grid(self, p, area, x, y, mm):
        if mm <= 0:
            return
        for major in (False, True):
            step = (5 if major else 1)*mm
            if step*self.devicePixelRatioF() < .9:
                continue
            p.setPen(pen(ROSE, .85 if major else .6, opacity=.59 if major else .32))
            start = x - int((x-area.left())/step)*step
            for i in range(ceil((area.right()-start)/step)):
                u = start + i*step
                line(p, u, area.y(), u, area.bottom())
            start = area.top() + (y-area.top()) % step
            for i in range(ceil((area.bottom()-start)/step)):
                v = start + i*step
                line(p, area.x(), v, area.right(), v)

    def _calibrate(self, p, area, left, baseline, mm, row):
        if self._pulse is None:
            return
        amplitude, duration_ms = self._pulse
        height = mm*self._gain*amplitude
        width = duration_ms/1000*mm*self._speed
        x = (area.left()+left-width)/2
        top = baseline-height
        # 不缩小标定脉冲冒充真实比例。窄行容不下完整脉冲时单独提示。
        if height > row*.69 or width > left-area.left()-2:
            self._alert = "trimmed"
            return
        self._calibrations.append((x, top, width, height))
        pad = min(7, max(0, x-area.x()-1))
        points = [(x-pad, baseline), (x, baseline), (x, top), (x+width, top),
                  (x+width, baseline), (x+width+pad, baseline)]
        p.setPen(pen(INK, 1.25))
        p.drawPolyline(QPolygonF([QPointF(*pt) for pt in points]))

    def _paper_trace(self, p, lead, key, rect, span, baseline, mm, strip):
        trace = self._series.get(key)
        ratio = _mv(trace.channel) if trace else None
        color = "primary" if key == self._last_lead else INK
        lane = Lane(key, rect, span, baseline, mm*self._gain*(ratio or 1.), color, strip)
        self._plots.append(lane)
        if trace is not None and ratio is not None:
            draw_trace(p, lane, trace, self.devicePixelRatioF(), width=1.25)
            for gap in trace.gaps(span):
                if gap[1] > self._window.start_ns and gap[0] < self._window.end_ns:
                    draw_gap(p, lane, gap, self._text("gap"), False)
        elif self._window is not None:
            text = self._text("noPair" if trace else "missing")
            label(p, rect, text, MUTED, "xs")
        if rect.height() >= 12:
            if rect.height() < 62:
                box(p, QRectF(rect.left()+3, rect.y()+2, 32, 20), PAPER, radius=2, alpha=.9)
            label(p, QRectF(rect.left()+6, rect.y()+1, rect.width()-10, min(26, rect.height())),
                  self._title(lead), color, "md" if rect.height() >= 60 else "sm",
                  weight="semibold", align=Qt.AlignLeft)

    def _paper_ticks(self, p, area, left, right, a, b, cols):
        for i in range(cols+1):
            x = left+(right-left)*i/cols
            dt = b-a
            if self._arrangement == "synchronous":
                dt = dt/cols if i == cols else 0
            else:
                dt = dt*i/cols
            origin = self._window.start_ns if self._window else 0
            stamp = (a+dt-origin)/SECOND
            text = f"{stamp:g}" + (" s" if i == cols else "")
            label(p, QRectF(x-30, area.bottom()-21, 60, 19), text, MUTED, "xs")
        if cols == 1:
            for i in range(1, 4):
                x = left+(right-left)*i/4
                value = (a+(b-a)*i/4-origin)/SECOND
                label(p, QRectF(x-30, area.bottom()-21, 60, 19), f"{value:g}", MUTED, "xs")

    def _annotations(self, p):
        if self._window is None:
            return
        self._event_marks(p, dark=False)
        for stamp, note in self._marks:
            for lane in reversed(self._plots):
                if lane.span[0] <= stamp < lane.span[1]:
                    x, y = lane.x(stamp), lane.rect.y()+16
                    p.setPen(pen("primary", 1, True))
                    line(p, x, y, x, lane.rect.bottom()-6)
                    triangle(p, x, y, 5, "primary")
                    rect = QRectF(min(x+10, self.width()-138), y-11, 110, 20)
                    box(p, rect, "primary.subtle")
                    label(p, rect, note, "primary", "xs")
                    break
        if self._cursor is not None:
            if (lane := self._lane_at(self._cursor)) is not None:
                p.setPen(pen("primary", 1, True))
                line(p, self._cursor.x(), lane.rect.top(), self._cursor.x(), lane.rect.bottom())

    def _paper_footer(self, p, height, seconds):
        w, h = self.width(), self.height()
        y = h-height
        p.fillRect(QRectF(0, y, w, height), ink("bg.base"))
        p.setPen(pen("border"))
        line(p, 0, y, w, y)
        compact = height > 50
        desc = self._text("sequential" if self._arrangement == "sequential" else "concurrent")
        rect = QRectF(12, y+(0 if compact else 8), 78, 30)
        self._buttons["arrangement"] = rect, desc
        label(p, rect, desc, "primary", "sm", weight="medium")
        text = self._text("colSec", seconds=f"{seconds:g}")+" / "+self._text("hz", rate=self._rate_text())
        if w > 550 and self._calibrations:
            text += " / " + self._text("pulse", mv=f"{self._pulse[0]:g}", ms=f"{self._pulse[1]:g}")
        label(p, QRectF(94, rect.y(), w-(108 if compact else 280), 30), text, MUTED, "sm", align=Qt.AlignLeft)
        if self._alert is not None and (w >= 840 or compact and w >= 400):
            label(p, QRectF(14, y+28 if compact else y+8, w-28 if compact else w-200, 30),
                  self._text(self._alert), "instrument.draft", "sm",
                  align=Qt.AlignLeft if compact else Qt.AlignRight)
        label(p, QRectF(w-191, y+28 if compact else y+8, 176, 30), self._text("paper"),
              MUTED, "sm", align=Qt.AlignRight)

    def _lane_at(self, point):
        if self._paper_area is not None and not self._paper_area.contains(point):
            return None
        return super()._lane_at(point)

    def _zoom_floor(self):
        # 纸面至少为每栏保留两个采样周期。显式窗口、真实断点及缺失导联不做补点。
        minimum = super()._zoom_floor()
        if self._paper_area is None or not self._series:
            return minimum
        columns = LAYOUTS[self._layout][1]
        rates = (self._series[k].rate for lead in self._lead_keys if (k := self._find(lead)) in self._series)
        slowest = min(rates, default=None)
        return max(minimum, ceil(2 * columns * SECOND / slowest)) if slowest else minimum

    def wheelEvent(self, event):
        if self._max_vertical > .01 and not event.modifiers() & Qt.ControlModifier:
            delta = event.pixelDelta().y() or event.angleDelta().y()*.5
            vertical = min(self._max_vertical, max(0., self._vertical-delta))
            if vertical == self._vertical:
                event.ignore()
                return
            self._vertical = vertical
            self._refresh()
            event.accept()
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        if self._max_vertical > .01 and event.key() in (Qt.Key_Up, Qt.Key_Down):
            delta = 40 if event.key() == Qt.Key_Down else -40
            self._vertical = min(self._max_vertical, max(0., self._vertical+delta))
            self._refresh()
            return
        super().keyPressEvent(event)

    def _monitor(self, p):
        w, h = self.width(), self.height()
        p.fillRect(QRectF(self.rect()), ink(SCOPE))
        if w < 240 or h < 140:
            label(p, QRectF(self.rect()), self._text(self._status), BRIGHT)
            return
        margin = 18 if w >= 790 else 10
        compact = w < 690
        top = 58 if not compact else 46
        bottom = h - (66 if h > 370 else 42)
        p.fillRect(QRectF(0, 0, w, top), ink(BAR))
        frozen = self._watch in ("frozen", "review")
        status = self._text("frozen" if frozen else self._status)
        tone = AMBER if self._status in ("offline", "silent", "delayed") else MINT
        box(p, QRectF(margin, (top-32)/2, 82, 32), tone, alpha=.13)
        label(p, QRectF(margin+2, 0, 78, top), status, tone, "sm", weight="bold")
        if w >= 550:
            label(p, QRectF(margin+94, 0, 138, top), self._text("ecgFull"), BRIGHT,
                  "title.md", align=Qt.AlignLeft, weight="bold")
        pos = w-margin-82
        for key, text in (("review", self._text("latest" if frozen else "review")),
                          ("freeze", self._text("resume" if frozen else "freeze")),
                          ("layout", _layout_name(self._layout))):
            if pos < 100:
                continue
            if key == "layout" and 550 <= w < 564:
                continue
            self._button(p, QRectF(pos, (top-32)/2, 82, 32), key, text, dark=True, active=key == "freeze" and frozen)
            pos -= 90
        if w > 740:
            label(p, QRectF(240, 0, 140, top), self._text("synced" if self._clock_map else "unknown"),
                  MINT if self._clock_map else CAPTION, "sm")
        if w >= 890:
            label(p, QRectF(380, 0, pos-306, top), self._text("clockMissing"), CAPTION, "sm")
        a, b = self.visible_range
        rows, cols = LAYOUTS[self._layout]
        report = []
        width = (w-2*margin-18*(cols-1))/cols
        gutter = min(54., width*.28)
        end = bottom-34
        start = top+42 if h >= 320 else top+8
        row = max(4, (end-start)/rows)
        period = ticks(a, b, max(2, int((width-gutter)/76)))
        if h >= 320:
            words = [self._text("perLead", rate=self._rate_text()),
                     self._text("window", seconds=f"{(b-a)/SECOND:g}"),
                     self._text("major", time=f"{period/1e6:g}")]
            label(p, QRectF(margin, top, w-margin*2-(140 if w > 640 else 0), 42),
                  "       ".join(words), CAPTION, "sm", align=Qt.AlignLeft)
            if w > 640:
                label(p, QRectF(w-margin-138, top, 138, 42), self._text("nonClinical"), CAPTION,
                      "sm", align=Qt.AlignRight)
        for col in range(cols):
            x = margin+col*(width+18)
            rect = QRectF(x+gutter, start, width-gutter, row*rows)
            color = MINT if not col else CYAN
            for major in (False, True):
                unit = period if major else period/5
                p.setPen(pen(GRID, .8, opacity=.89 if major else .43))
                positions = [rect.x()+i*unit/(b-a)*rect.width() for i in range(int((b-a)/unit)+1)]
                vertical_grid(p, positions, start, rect.bottom()+int(major)*4)
            for i in range(int((b-a)/period)+1):
                u = rect.x()+i*period/(b-a)*rect.width()
                value = (a+i*period)/SECOND
                label(p, QRectF(u-28, rect.bottom()+7, 56, 22),
                      f"{value:g}" if abs(value) < 3600 else time_label(a+i*period)[-6:],
                      CAPTION, "sm")
            triangle(p, rect.right(), start-4, 4, CAPTION)
            for r in range(rows):
                lead = self._lead_keys[col*rows+r]
                key = self._find(lead)
                data = self._series.get(key)
                y = start+r*row
                zero = y+row/2
                p.setPen(pen(GRID, .8))
                line(p, x, y+row, x+width, y+row)
                unit = row*.39*self._gain/10
                ratio = _mv(data.channel) if data else None
                lane = Lane(key, QRectF(rect.x(), y, rect.width(), row), (a, b), zero, unit*(ratio or 1.), color)
                self._plots.append(lane)
                direct = baseline(p, lane, data if ratio is not None else None, .6, 1.28)
                label(p, QRectF(x, y, gutter-9, row), self._title(lead), color,
                      "md" if row >= 37 else "xs", align=Qt.AlignLeft, weight="semibold")
                p.setPen(pen(CAPTION, 1))
                xx = rect.x()-10
                line(p, xx, zero-unit/2, xx, zero+unit/2)
                for sign in (-1, 1):
                    line(p, xx, zero+sign*unit/2, xx+4, zero+sign*unit/2)
                if ratio is None:
                    label(p, lane.rect, self._text("noPair" if data else "missing"), CAPTION, "xs")
                    continue
                if not direct:
                    draw_trace(p, lane, data, self.devicePixelRatioF(), width=1.28)
                for gap in data.gaps((a, b)):
                    if gap[1] <= self._window.start_ns:
                        continue
                    draw_gap(p, lane, gap, self._text("gap"))
                    report.append((lead, gap))
        self._monitor_footer(p, bottom, margin, report)

    def _monitor_footer(self, p, y, margin, report):
        w, h = self.width(), self.height()
        tall = h-y > 50
        p.fillRect(QRectF(0, y, w, h-y), ink(BAR))
        samples = [d.sample(j-1) for lane in self._plots if (d := self._series.get(lane.name))
                   and (j := d.range_indices(lane.span)[1]) and int(d.times[j-1]) >= lane.span[0]]
        value = max((s.time_ns for s in samples), default=None)
        if tall:
            label(p, QRectF(margin, y+5, 146, 21), self._text("lastSample"), CAPTION, "sm",
                  align=Qt.AlignLeft)
        label(p, QRectF(margin, y+(25 if tall else 4), 146, 32),
              time_label(value) if value is not None else "—", BRIGHT, "title.sm", weight="bold", align=Qt.AlignLeft)
        heads = self._input.ring.status()[1]
        if w >= 570:
            if tall:
                label(p, QRectF(180, y+5, 152, 21), self._text("localAge"), CAPTION, "sm", align=Qt.AlignLeft)
            elapsed = self._clock()-max((head[3] for head in heads.values()), default=self._clock())
            text = f"{max(0, elapsed)/1e6:.0f} ms" if heads else "—"
            label(p, QRectF(180, y+(25 if tall else 4), 152, 32), text, BRIGHT,
                  "title.sm", weight="bold", align=Qt.AlignLeft)
        x = 354 if w >= 570 else 146
        p.setPen(pen(GRID))
        line(p, x-14, y+10, x-14, h-10)
        if self._status != "live":
            text = self._text(self._status)
        elif report:
            lead, (a, b) = report[0]
            text = self._text("gapLead", lead=self._title(lead), ms=f"{(b-a)/1e6:g}")
        elif len(samples) != 12:
            text = self._text("missing")
        else:
            text = self._text("continuous")
        color = AMBER if report or self._status != "live" or len(samples) != 12 else MINT
        label(p, QRectF(x, y+4, w-x-margin, 32 if report and tall else h-y-8),
              text, color, "md", weight="semibold", align=Qt.AlignLeft)
        if report and tall:
            a, b = report[0][1]
            label(p, QRectF(x, y+31, w-x-margin, 22), time_label(a)+" – "+time_label(b),
                  CAPTION, "sm", align=Qt.AlignLeft)
