# -*- coding: utf-8 -*-
"""独立电平监视器。只接收已经汇总的数据，不订阅系统音频。"""

from math import ceil, floor, isfinite
from time import monotonic

from PySide6.QtCanvasPainter import QCanvasPath
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent, QTransform
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .._viewport_activity import ViewportActivity
from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media.levels import ChannelLayout, LevelMonitor
from ..theme import T, set_font
from .button import Button
from .segmented import SegmentedControl


def _fmt(value):
    return f"{value:.1f}" if isfinite(value) else "−∞"


class _Bars(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.offset = self.maximum = 0
        self.hits = []
        self._segments = self._geometry_key = None
        self._columns = []
        self.setMinimumHeight(T("layout.control.h.md")*8)

    def _paint_bars(self, p, spans, bottom, top, half, warn, hot):
        # 所有分段的几何相同。原生 Canvas 在同一条矢量路径上截取连续的亮灭区间。
        n = len(range(bottom-2, top-1, -4))
        warm = max(0, min(n, ceil((bottom-2-warn)/4)))
        red = max(0, min(n, ceil((bottom-2-hot)/4)))
        buckets = {k: [] for k in ("success", "warning", "danger", "border.strong")}
        if p.gpu:
            geometry = bottom, top, half
            if self._geometry_key != geometry:
                path = QCanvasPath(2*n)
                for pos in range(bottom-2, top-1, -4):
                    path.moveTo(-half, pos)
                    path.lineTo(half, pos)
                self._segments, self._geometry_key = path, geometry
        for x, body in spans:
            active = max(0, min(n, floor((bottom-2-body)/4)+1))
            # pos <= 阈值的首段属于较热的一档。
            a, b = min(warm, active), min(red, active)
            for group, begin, end in (("success", 0, a), ("warning", a, b),
                                      ("danger", b, active), ("border.strong", active, n)):
                if end > begin:
                    buckets[group].append((x, begin, end))
        for key, runs in buckets.items():
            if not runs:
                continue
            if p.gpu:
                ctx = p.p
                ctx.beginPath()
                for x, first, end in runs:
                    ctx.addPath(self._segments, first*2, (end-first)*2, QTransform.fromTranslate(x, 0))
                ctx.setStrokeStyle(ink(key))
                ctx.setLineWidth(2)
                ctx.stroke()
            else:
                p.lines(((x-half, bottom-2-j*4, x+half, bottom-2-j*4)
                         for x, first, end in runs for j in range(first, end)), key, 2)

    def _static_key(self):
        v = self.owner
        layout = v._monitor.layout
        if not layout.channels:
            return None
        return layout, v._scale[:2], self.offset, v._selected

    def _draw_static(self, p):
        # 只缓存可见声道的网格、名称和选择背景。数值、峰值和过载仍按每个采样块更新。
        v = self.owner
        channels = v._monitor.layout.channels
        low, high = v._scale[:2]
        panel = QRectF(self.rect())
        p.box(panel, "bg.subtle", T("radius.md"))
        self._columns = []
        if not channels:
            self.offset = self.maximum = 0
            p.text(panel, tr(v, "media.waiting"), "text.secondary", "center")
            return
        p.text(QRectF(0, 0, 56, 26), "dBFS", "text.secondary", "right", "xs")
        top, bottom = 38, self.height()-58
        available = max(1, self.width()-76)
        step = max(44, min(92, available/len(channels)))
        self.maximum = max(0, len(channels)*step-available)
        self.offset = min(self.maximum, self.offset)
        x0 = 66+max(0, (available-len(channels)*step)*.5)-self.offset
        n = max(2, min(10, int((bottom-top)/20)))
        for i in range(n+1):
            value = high-(high-low)*i/n
            h = top+(bottom-top)*i/n
            p.line(62, h, self.width()-8, h, "border")
            p.text(QRectF(0, h-10, 56, 20), f"{value:.3g}", "text.secondary", "right", "xs")
        index = max(0, int(self.offset/step))
        end = min(len(channels), index+ceil(available/step)+1)
        with p.clip(QRectF(62, 0, self.width()-62, self.height())):
            for i in range(index, end):
                c = channels[i]
                x = x0+(i+.5)*step
                r = QRectF(x-step/2, 0, step, self.height())
                self._columns.append((c, x, r))
                if v._selected == c.id:
                    p.box(r.adjusted(1, 2, -1, -6), ink("primary.subtle", .75), T("radius.sm"))
                p.text(QRectF(r.x()+1, bottom+4, step-2, 22), c.name, "text.primary", "center", bold=True)
        if self.maximum:
            length = available*available/(available+self.maximum)
            p.box(QRectF(66+self.offset*(available-length)/self.maximum, self.height()-5, length, 4),
                  "border.strong", 2)

    def _draw(self, p):
        v = self.owner
        m = v._monitor
        self.hits = []
        p.static_layer()
        if not self._columns:
            return
        low, high, warn, hot = v._scale
        top, bottom = 38, self.height()-58
        scale = (bottom-top)/(high-low)
        def y(db):
            return bottom-(min(high, max(low, db))-low)*scale
        spans = []
        step = self._columns[0][2].width()
        half = min(14, step*.27)
        rms = v._mode.current()
        with p.clip(QRectF(62, 0, self.width()-62, self.height())):
            for c, x, r in self._columns:
                reading = v._readings.get(c.id)
                level = -float("inf") if reading is None else (reading.rms_db if rms else reading.peak_db)
                spans.append((x, y(level)))
                clipped = bool(reading and reading.last_clip is not None)
                fg = "danger" if clipped else "text.primary"
                if reading:
                    peak = y(reading.held_db)
                    self.hits.append((r, c.id, peak))
                    if isfinite(reading.held_db):
                        p.box(QRectF(x-half-2, peak-2, 2*half+4, 4), fg, 1)
                    if clipped or c.id in m.pending:
                        key = "pending" if c.id in m.pending else "clipping"
                        p.text(QRectF(r.x(), 4, step, 24), tr(v, "media."+key), fg, "center", "xs", True)
                else:
                    self.hits.append((r, c.id, -100))
                value = _fmt(reading.held_db) if reading else "—"
                p.text(QRectF(r.x(), bottom+26, step, 22), value, fg, "center")
            self._paint_bars(p, spans, bottom, top, half, y(warn), y(hot))
            for rect, key, peak in self.hits:
                reading = v._readings.get(key)
                if reading and isfinite(reading.held_db):
                    p.box(QRectF(rect.center().x()-half-2, peak-1.5, 2*half+4, 3),
                          "danger" if reading.last_clip is not None else "text.primary", 1)

    def mouseMoveEvent(self, event):
        for rect, key, _ in self.hits:
            if rect.contains(event.position()):
                self.setToolTip(self.owner.details(key))
                return
        self.setToolTip("")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for rect, key, peak in self.hits:
                if rect.contains(event.position()):
                    if abs(event.position().y()-peak) <= 8 or event.position().y() < 28:
                        self.owner.request_reset((key,))
                    else:
                        self.owner.select_channel(key)
                    return

    def wheelEvent(self, event):
        after = min(self.maximum, max(0, self.offset-(event.pixelDelta().y() or event.angleDelta().y())))
        if after != self.offset:
            self.offset = after
            self.redraw()
            event.accept()
        else:
            event.ignore()


class AudioLevelMeter(QWidget):
    """以实际单调时间计算保持和衰减。音频块在工作线程与界面之间双缓冲交换。"""

    channel_clicked = Signal(object, int)
    peak_reset_requested = Signal(object)
    stream_state_changed = Signal(str, object)
    overload_changed = Signal(object, int)

    def __init__(self, parent=None, *, backend="auto", clock=monotonic):
        super().__init__(parent)
        self._clock = clock
        self._monitor = LevelMonitor(ChannelLayout(0, ()), clock())
        self._scale = (-60., 0., -12., -3.)
        self._state = "waiting"
        self._selected = None
        self._readings, self._over = {}, ()
        self._auto_refresh = True
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.refresh)
        self._activity = ViewportActivity(self)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T("layout.inline.gap"))
        row = ToolRow(self)
        self._title, self._source = QLabel(self), QLabel(self)
        set_font(self._title, "title.sm", "semibold")
        set_font(self._source, "sm")
        bind_text(self._title, "media.meter")
        self._source.setTextFormat(Qt.PlainText)
        self._mode = SegmentedControl(parent=self)
        bind_text(self._mode, "media.monitor", "accessibleName")
        self._reset = Button(parent=self)
        bind_text(self._reset, "media.resetPeaks")
        self._reset.clicked.connect(self._all)
        row.addWidget(self._title)
        row.addWidget(self._source)
        row.addStretch(1)
        row.addWidget(self._mode)
        row.addWidget(self._reset)
        col.addWidget(row)
        self._view = _Bars(self, backend)
        self._mode.currentChanged.connect(self._view.redraw)
        bind_text(self._view, "media.meter", "accessibleName")
        col.addWidget(self._view, 1)
        self._status = QLabel(self)
        self._status.setWordWrap(True)
        self._status.setTextFormat(Qt.PlainText)
        set_font(self._status, "sm")
        col.addWidget(self._status)
        watch(self)
        self._retranslate()

    def set_channels(self, layout, *, running=False, hold=1.5, decay=20., timeout=.25):
        """布局版本严格递增。新布局不继承相同列次序的旧峰值。"""
        if self._monitor.layout.channels and layout.version <= self._monitor.layout.version:
            return False
        self._monitor = LevelMonitor(layout, self._clock(), hold=hold, decay=decay,
                                     timeout=timeout, running=running)
        self._selected = None
        self._view.offset = 0
        self._readings, self._over = {}, ()
        self._source.setText(layout.name+(f"  /  {layout.sample_rate/1000:g} kHz" if layout.sample_rate else ""))
        self.refresh()
        self._view.redraw()
        self._restore()
        return True

    def set_scale(self, low=-60, high=0, *, warn_db=-12, hot_db=-3):
        if (not all(map(isfinite, (low, high, warn_db, hot_db))) or
                not low < high or warn_db > hot_db):
            raise ValueError("电平范围或警示阈值无效")
        self._scale = low, high, warn_db, hot_db
        self._view.redraw()

    def set_mode(self, mode):
        self._mode.set_current(("peak", "rms").index(mode), animate=False)

    def viewport(self):
        return self._view

    def set_paused(self, paused):
        self._monitor.set_paused(bool(paused), self._clock())
        self.refresh()
        self._restore()

    def inbox(self):
        """工作线程可在布局改变前持有当前输入口，不保留任何 GUI 对象。"""
        return self._monitor.inbox

    def push_levels(self, block, *, timestamp=None):
        return self._monitor.inbox.push(block, self._clock() if timestamp is None else timestamp)

    def stream_state(self):
        return self._state

    def reading(self, channel):
        return self._readings.get(channel)

    def set_auto_refresh(self, enabled):
        """默认自动刷新。关闭后，宿主在 GUI 线程按媒体时钟调用 refresh()。"""
        if self._auto_refresh != bool(enabled):
            self._auto_refresh = bool(enabled)
            self._restore()

    def auto_refresh(self):
        return self._auto_refresh

    def refresh(self):
        m, now = self._monitor, self._clock()
        state = m.refresh(now)
        changed = state != self._state
        self._state = state
        readings = {c.id: row for c in m.layout.channels if (row := m.reading(c.id, now))}
        new = readings != self._readings
        self._readings = readings
        over = tuple(c.id for c in m.layout.channels if c.id in readings and readings[c.id].last_clip is not None)
        if over != self._over:
            self._over = over
            self.overload_changed.emit(over, m.layout.version)
            if over and self.isVisible() and QAccessible.isActive():
                QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, self._warning()))
        if changed:
            self.stream_state_changed.emit(state, m.last)
        if changed or new:
            self._view.redraw()
        self._summary()

    def _warning(self):
        names = [c.name for c in self._monitor.layout.channels if c.id in self._over]
        return tr(self, "media.overChannels", channels=", ".join(names))

    def _summary(self):
        m = self._monitor
        label = tr(self, "media.meterSummary", name=m.layout.name or tr(self, "media.meter"),
                   count=len(m.layout.channels), state=tr(self, "media."+m.state))
        notes = [label, tr(self, "media.held", seconds=f"{m.hold:g}")]
        if m.state == "stalled" and m.last is not None:
            notes.append(tr(self, "media.lastInput", time=f"{m.last:.3f}"))
        if self._over:
            notes.append(self._warning())
        self._reset.setEnabled(bool(self._readings) and not m.pending)
        self._reset.setToolTip(tr(self, "media.clearAll", bus=m.layout.name, count=len(m.layout.channels)))
        self._status.setText("  ·  ".join(notes))

    def select_channel(self, key):
        if key not in self._monitor.layout.ids:
            return False
        self._selected = key
        self._view.setAccessibleDescription(self.details(key))
        self.channel_clicked.emit(key, self._monitor.layout.version)
        self._view.redraw()
        return True

    def details(self, key):
        c = next(c for c in self._monitor.layout.channels if c.id == key)
        r = self.reading(key)
        return tr(self, "media.peakInfo", name=c.name, id=key,
                  peak=_fmt(r.peak_db) if r else "—", rms=_fmt(r.rms_db) if r else "—")

    def request_reset(self, ids=None):
        self.refresh()
        cmd = self._monitor.reset_request(ids)
        if cmd:
            self._summary()
            self._view.redraw()
            self.peak_reset_requested.emit(cmd)
        return cmd

    def reset_through(self, request, *, accepted=True):
        """按请求内的声道与截止采样清除。期间新到达的过载不会被清空。"""
        self.refresh()
        if not self._monitor.acknowledge(request, accepted=accepted):
            return False
        self.refresh()
        self._view.redraw()
        return True

    def _all(self):
        self.request_reset()

    def _retranslate(self):
        i = self._mode.current()
        self._mode.set_items([tr(self, "media.peak"), tr(self, "media.rms")], emit=False)
        self._mode.set_current(max(0, i), animate=False, emit=False)
        self._summary()
        self._view.redraw()

    def _suspend(self):
        self._timer.stop()

    def _restore(self):
        if (self._auto_refresh and self.isVisible() and not self.window().isMinimized()
                and self._monitor.layout.channels and self._state != "paused"):
            self._timer.start()
        else:
            self._timer.stop()

    def on_ui_activated(self):
        self._restore()

    def on_ui_deactivated(self):
        self._suspend()

    def hideEvent(self, event):
        self._activity.detach()
        self._suspend()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()
