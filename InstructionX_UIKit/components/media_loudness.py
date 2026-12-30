# -*- coding: utf-8 -*-
"""响度历史与选区复测。会话、目标、区间和重置均有独立状态。"""

from math import isfinite

from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media.loudness import LoudnessMetrics, LoudnessRequest, LoudnessSeries, LoudnessSession
from ..media.timing import MediaWindow, rational
from ..theme import T, set_font
from ..tokens import MONO_FAMILY
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .popconfirm import Popconfirm
from .spin_box import DoubleSpinBox


def _time(t):
    seconds = float(abs(t))
    return ("−" if t < 0 else "")+f"{int(seconds//60):02d}:{int(seconds%60):02d}"


def _reading(metrics, key, unit, empty="—"):
    value = metrics.reading(key) if metrics else None
    return f"{value:.1f} {unit}" if value is not None else empty


class _Graph(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.down = self.selection = None
        self._key = self._cache = None
        self.setMinimumSize(264, 174)

    def area(self):
        return QRectF(52, 14, self.width()-82, self.height()-44)

    def _draw(self, p):
        v, r = self.owner, self.area()
        p.box(QRectF(self.rect()), "bg.base")
        p.box(r, "bg.subtle", border="primary" if self.hasFocus() else None)
        if not v.series:
            p.text(r, tr(v, "media.empty"), "text.secondary", "center")
            return
        low, high = v._scale
        win = v.window_range()

        def y(db):
            return r.bottom()-(db-low)*r.height()/(high-low)

        def x(t):
            return r.left()+float(win.x(t, r.width()))

        for i in range(7):
            h = r.top()+r.height()*i/6
            p.text(QRectF(0, h-10, 42, 20), f"{high-(high-low)*i/6:g}", "text.secondary", "right")
            p.lines([(u, h, min(u+4, r.right()), h) for u in range(int(r.left()), int(r.right()), 8)],
                    "border.strong")
        ticks = min(6, max(1, int(r.width()/80)))
        for i in range(ticks+1):
            u = r.left()+r.width()*i/ticks
            p.line(u, r.top(), u, r.bottom())
            p.text(QRectF(u-30, r.bottom()+4, 60, 22), _time(win.at(i, ticks)), "text.secondary", "center")
        if not v.series.latest:
            p.text(r, tr(v, "media.loudWait"), "text.secondary", "center")
            return
        key = v.series, v.series.version, win, self.size(), self.devicePixelRatioF(), low, high
        if key != self._key:
            lines = []
            for name, color in (("momentary", "success"), ("short_term", "primary")):
                parts = v.series.envelope(name, win, round(r.width()*self.devicePixelRatioF()))
                for values in parts:
                    lines.append(([(x(t), y(value)) for t, value in values], color))
            self._cache, self._key = (lines, v.series.gaps(win)), key
        lines, gaps = self._cache
        with p.clip(r):
            for gap in gaps:
                if gap.start < v.series.latest.at:
                    p.box(QRectF(x(gap.start), r.top(), x(gap.end)-x(gap.start), r.height()), ink("warning", .12))
            for path, color in lines:
                if len(path) == 1:
                    p.dot(*path[0], 2, color)
                else:
                    p.polygon(path, border=color, width=1.7 if color == "primary" else 1., closed=False)
            interval = self.selection or (v.interval.interval if v.interval else None)
            if interval:
                p.box(QRectF(x(interval.start), r.top(), x(interval.end)-x(interval.start), r.height()),
                      ink("primary", .12), border="primary")
            if v.target is not None:
                h = y(v.target)
                p.lines([(u, h, min(u+6, r.right()), h) for u in range(int(r.left()), int(r.right()), 10)], "warning")
                tag = QRectF(r.right()-148, max(r.top(), min(r.bottom()-24, h-28)), 148, 24)
                p.box(tag, "bg.base", 4, border="warning")
                p.text(tag, tr(v, "media.loudTarget", value=f"{v.target:g}"), "text.primary", "center")
            if v._probe_time is not None:
                tx = x(v._probe_time)
                p.line(tx, r.top(), tx, r.bottom(), "text.secondary")
                if v._probe:
                    for name, color in (("momentary", "success"), ("short_term", "primary")):
                        if (db := v._probe.reading(name)) is not None:
                            p.dot(x(v._probe.at), y(db), 4, color, border="bg.base")

    def _time_at(self, pos):
        r = self.area()
        return self.owner.window_range().at(max(0, min(r.width(), pos.x()-r.left())), r.width())

    def mousePressEvent(self, event):
        if self.owner.series and self.owner.series.latest and event.button() == Qt.LeftButton:
            self.down = self._time_at(event.position())

    def mouseMoveEvent(self, event):
        v = self.owner
        if v.series and v.series.latest:
            now = self._time_at(event.position())
            if self.down is not None and now != self.down:
                self.selection = MediaWindow(*sorted((now, self.down)))
                v._interval_label(self.selection)
                self.redraw()
            elif not v._pin.isChecked():
                v.set_probe(now, pinned=False)

    def mouseReleaseEvent(self, event):
        if self.down is not None and event.button() == Qt.LeftButton:
            now = self._time_at(event.position())
            before, self.down, self.selection = self.down, None, None
            if abs(now-before)*self.area().width() < 3*self.owner.window_range().duration:
                self.owner.set_probe(now)
            else:
                self.owner.select_interval(*sorted((before, now)))

    def event(self, event):
        if event.type() in (QEvent.UngrabMouse, QEvent.WindowDeactivate, QEvent.Hide):
            self.down = self.selection = None
        return super().event(event)


class LoudnessHistory(QWidget):
    """响度测量结果可视化。只展示宿主有效的 M、S、I、响度范围和最大真峰值。"""

    interval_selected = Signal(object)
    reset_requested = Signal(object)
    probe_changed = Signal(object, object)
    target_changed = Signal(object)
    _keys = ("M", "S", "I", "Lra", "Tp")
    _units = ("LUFS", "LUFS", "LUFS", "LU", "dBTP")

    def __init__(self, parent=None, *, backend="auto", capacity=65536):
        super().__init__(parent)
        self._capacity = capacity
        self._scale = (-42, -6)
        self.series = self.target = self.interval = self.interval_result = self._pending = None
        self._window = self._probe = self._probe_time = self._dialog = None
        self._duration = rational(180)
        self._presets, self._failure, self._interval_error = (), "", ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._redraw)
        self._paused = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(T("layout.inline.gap"))
        head = ToolRow(self)
        self._title = QLabel(self)
        bind_text(self._title, "media.loudness")
        set_font(self._title, "title.sm", "semibold")
        head.addWidget(self._title)
        self._bus = QLabel(self)
        self._bus.setTextFormat(Qt.PlainText)
        head.addWidget(self._bus, 1)
        self._preset = ComboBox(parent=self)
        bind_text(self._preset, "media.loudTargetName", "accessibleName")
        self._preset.activated.connect(self._change_target)
        head.addWidget(self._preset)
        self._reset = Button(parent=self)
        bind_text(self._reset, "media.loudReset")
        self._reset.clicked.connect(self._ask_reset)
        head.addWidget(self._reset)
        root.addWidget(head)
        self._grid = QGridLayout()
        self._grid.setSpacing(T("layout.inline.gap"))
        root.addLayout(self._grid)
        self._cells = []
        self._values = []
        for key in self._keys:
            w = QWidget(self)
            group = QVBoxLayout(w)
            group.setContentsMargins(0, 0, 0, 0)
            group.setSpacing(0)
            label, value = QLabel(w), QLabel(w)
            bind_text(label, "media.loud"+key)
            bind_text(value, "media.loud"+key, "accessibleName")
            set_font(label, "sm")
            set_font(value, "title.sm", "medium")
            value.setStyleSheet(value.styleSheet()+f"\nQLabel {{ font-family: {MONO_FAMILY}; }}")
            group.addWidget(label)
            group.addWidget(value)
            self._cells.append(w)
            self._values.append(value)
        self._cols = 0
        self._arrange()
        self._view = _Graph(self, backend)
        bind_text(self._view, "media.loudness", "accessibleName")
        root.addWidget(self._view, 1)
        self._status, self._selection_text = QLabel(self), QLabel(self)
        for w in (self._status, self._selection_text):
            w.setWordWrap(True)
            w.setTextFormat(Qt.PlainText)
            root.addWidget(w)
        controls = ToolRow(self)
        self._at = DoubleSpinBox(-1e8, 1e8, decimals=3, suffix=" s", parent=self)
        self._at.setKeyboardTracking(False)
        self._at.valueChanged.connect(self._type_probe)
        bind_text(self._at, "media.loudPos", "accessibleName")
        self._pin = CheckBox(parent=self)
        bind_text(self._pin, "media.spectralPin")
        self._pin.toggled.connect(self._pin_changed)
        self._probe_text = QLabel(self)
        self._probe_text.setTextFormat(Qt.PlainText)
        self._probe_text.setWordWrap(True)
        controls.addWidget(self._at)
        controls.addWidget(self._pin)
        controls.addWidget(self._probe_text, 1)
        root.addWidget(controls)
        watch(self)
        self._retranslate()

    def _arrange(self):
        width = self.width()
        self._title.setVisible(width >= 530)
        n = 5 if width >= 664 else 3 if width >= 390 else 2
        if self._cols != n:
            self._cols = n
            for i, w in enumerate(self._cells):
                self._grid.removeWidget(w)
                self._grid.addWidget(w, i//n, i%n)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _retranslate(self):
        self._preset.clear()
        self._preset.addItem(tr(self, "media.loudNoTarget"), None)
        for label, value in self._presets:
            self._preset.addItem(label, value)
        self._preset.setVisible(bool(self._presets))
        self._preset.setCurrentIndex(self._preset.findData(self.target) if self.target is not None else 0)
        self._redraw()

    def viewport(self):
        return self._view

    def set_session(self, session, *, operation_id=None):
        if not isinstance(session, LoudnessSession):
            raise TypeError("请传入 LoudnessSession")
        if operation_id is not None and (not self._pending or operation_id != self._pending.operation_id):
            return False
        if self.series and self.series.session.id == session.id:
            if self.series.session != session:
                raise ValueError("测量方法改变时须切换会话")
            return operation_id is None
        self.series = LoudnessSeries(session, capacity=self._capacity)
        self.interval = self.interval_result = self._pending = self._window = None
        self._interval_error = self._failure = ""
        self._view._key = self._view._cache = self._view.down = self._view.selection = None
        self._pin.setChecked(False)
        self._probe = self._probe_time = None
        self._redraw()
        return True

    def set_targets(self, presets):
        values = tuple((name, float(value)) for name, value in presets)
        if not all(isfinite(value) for _, value in values):
            raise ValueError("目标响度无效")
        self._presets = values
        self._retranslate()

    def set_target(self, target):
        if target is not None and not isfinite(target):
            raise ValueError("目标响度无效")
        self.target = target
        self._preset.setCurrentIndex(self._preset.findData(target) if target is not None else 0)
        self._schedule()

    def _change_target(self, index):
        self.set_target(self._preset.itemData(index))
        self.target_changed.emit(self.target)

    def set_window(self, window=None, *, duration=180, scale=None):
        if rational(duration) <= 0 or (scale is not None and not
                (all(map(isfinite, scale)) and len(scale) == 2 and scale[0] < scale[1])):
            raise ValueError("响度显示范围无效")
        self._window, self._duration = window, rational(duration)
        if scale is not None:
            self._scale = tuple(scale)
        self._schedule()

    def window_range(self):
        if self._window:
            return self._window
        start = self.series.session.start
        if self.series.latest:
            start = max(start, self.series.latest.at-self._duration)
        return MediaWindow(start, start+self._duration)

    def append_metrics(self, value):
        if not self.series or not self.series.append(value):
            return False
        if not self._pin.isChecked() and self._probe_time is not None:
            self.set_probe(self._probe_time, pinned=False)
        self._schedule()
        return True

    def _pin_changed(self, enabled):
        if not enabled and self._probe_time is not None:
            self.set_probe(self._probe_time, pinned=False)

    def _type_probe(self, seconds):
        self.set_probe(seconds)

    def set_probe(self, seconds, *, pinned=True):
        if not self.series:
            return
        now = rational(seconds)
        value = self.series.nearest(now)
        changed = value != self._probe or (not value and self._probe_time != now)
        self._probe, self._probe_time = value, value.at if value else now
        with QSignalBlocker(self._pin):
            self._pin.setChecked(pinned)
        with QSignalBlocker(self._at):
            self._at.setValue(float(self._probe_time))
        self._read_probe()
        self._view.redraw()
        if changed:
            self.probe_changed.emit(self._probe_time, value)

    def _read_probe(self):
        if self._probe_time is None:
            self._probe_text.setText(tr(self, "media.loudLegend"))
            return
        m = self._probe
        text = [_time(self._probe_time), "M "+_reading(m, "momentary", "LUFS"),
                "S "+_reading(m, "short_term", "LUFS")]
        if not m:
            text.append(tr(self, "media.spectralGap"))
        elif (delta := m.deviation(self.target)) is not None:
            text.append(tr(self, "media.loudDev", value=f"{delta:+.1f}"))
        self._probe_text.setText("   ".join(text))
        self._view.setAccessibleDescription(self._probe_text.text())

    def select_interval(self, start, end):
        if not self.series or not self.series.latest:
            return None
        w = MediaWindow(start, end)
        if w.start < self.series.session.start or w.end > self.series.latest.at:
            self._interval_label(w, invalid=True)
            return None
        req = LoudnessRequest(self.series.session, w)
        self.interval, self.interval_result, self._interval_error = req, None, ""
        self._interval_label(w)
        self._view.redraw()
        self.interval_selected.emit(req)
        return req

    def set_interval_result(self, request, value=None, *, reason=""):
        if (not request or request != self.interval or self.interval_result is not None or self._interval_error
                or not self.series or self.series.session != request.session):
            return False
        if value is not None:
            if value.session_id != request.session.id or value.at != request.interval.end:
                return False
        elif not reason:
            return False
        self.interval_result, self._interval_error = value, str(reason)
        self._interval_label(request.interval)
        return True

    def _interval_label(self, interval, *, invalid=False):
        fields = [tr(self, "media.loudInterval", a=_time(interval.start), b=_time(interval.end),
                     length=f"{float(interval.duration):.3g}")]
        gap = sum(w.duration for w in self.series.gaps(interval))
        if gap:
            fields.append(tr(self, "media.loudGap", seconds=f"{float(gap):.3g}"))
        if invalid:
            fields.append(tr(self, "media.range"))
        elif self.interval and self.interval.interval == interval:
            if self.interval_result:
                fields.append(tr(self, "media.loudResult", value=_reading(self.interval_result, "integrated", "LUFS")))
                if self.interval_result.reason:
                    fields.append(self.interval_result.reason)
            else:
                fields.append(self._interval_error or tr(self, "media.loudCalculating"))
        self._selection_text.setText("    ".join(fields))
        self._selection_text.show()

    def _ask_reset(self):
        if not self.series or not self.series.latest or self._pending:
            return
        s = self.series.session
        if self.series.latest.at <= s.start:
            return
        hint = tr(self, "media.loudConfirm", bus=s.bus, session=s.id, start=_time(s.start),
                  end=_time(self.series.latest.at))
        confirm = Popconfirm(self._reset, hint, parent=self)
        confirm.setAttribute(Qt.WA_DeleteOnClose)
        confirm.setProperty("session", s.id)
        confirm.confirmed.connect(self._confirmed)
        self._dialog = confirm
        confirm.show_popup()

    def _confirmed(self):
        self.confirm_reset(self.sender().property("session"))

    def confirm_reset(self, session_id):
        """内置气泡或宿主完成确认后调用。确认只请求一次，不清空现有历史。"""
        if not self.series or not self.series.latest or self.series.session.id != session_id or self._pending:
            return None
        s = self.series.session
        if self.series.latest.at <= s.start:
            return None
        req = self._pending = LoudnessRequest(s, MediaWindow(s.start, self.series.latest.at), "reset")
        self._failure = ""
        self._redraw()
        self.reset_requested.emit(req)
        return req

    def reject_reset(self, operation_id, reason):
        if not self._pending or self._pending.operation_id != operation_id:
            return False
        self._pending, self._failure = None, str(reason)
        self._redraw()
        return True

    def _redraw(self):
        s = self.series.session if self.series else None
        m = self.series.latest if s else None
        self._bus.setText(tr(self, "media.loudSession", bus=s.bus, id=s.id) if s else "")
        self._reset.setEnabled(m is not None and m.at > s.start and not self._pending)
        self._at.setEnabled(m is not None)
        labels = []
        for label, key, unit in zip(self._values, LoudnessMetrics.fields, self._units):
            label.setText(_reading(m, key, unit, tr(self, "media.loudWait")))
        if m:
            labels.append(tr(self, "media.loudTime", time=_time(m.at-s.start)))
            if (delta := m.deviation(self.target)) is not None:
                labels.append(tr(self, "media.loudDev", value=f"{delta:+.1f}"))
            if m.reason:
                labels.append(m.reason)
            win = self.window_range()
            if win.start < m.at:
                gap = sum(w.duration for w in self.series.gaps(MediaWindow(win.start, min(m.at, win.end))))
                if gap:
                    labels.append(tr(self, "media.loudGap", seconds=f"{float(gap):.3g}"))
        if self._pending:
            labels.append(tr(self, "media.pending"))
        if self._failure:
            labels.append(self._failure)
        self._status.setText("    ".join(labels))
        self._status.setVisible(bool(labels))
        if self._view.selection or self.interval:
            self._interval_label(self._view.selection or self.interval.interval)
        else:
            self._selection_text.hide()
        self._read_probe()
        self._view.redraw()

    def _schedule(self):
        if self.isVisible() and not self._paused and not self._timer.isActive():
            self._timer.start(0)

    def on_ui_deactivated(self):
        self._timer.stop()
        self._paused = True

    def on_ui_activated(self):
        self._paused = False
        self._schedule()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()
