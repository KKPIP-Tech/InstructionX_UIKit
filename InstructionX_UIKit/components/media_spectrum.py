# -*- coding: utf-8 -*-
"""频谱与瀑布图。呈现宿主给出的单边谱，不在 UI 线程运行 FFT。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import QEvent, QRectF, Qt, QSignalBlocker, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._surface import Surface, ink
from ..media._waterfall import RowImage, WaterfallCanvas, palette
from ..media.spectrum import FrequencyColumns, SpectrumAxis, SpectrumFormat, SpectrumHistory
from ..theme import T, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .segmented import SegmentedControl
from .spin_box import DoubleSpinBox


def _hz(f):
    return f"{f/1000:.3g} kHz" if f >= 1000 else f"{f:.3g} Hz"


class _Spectrum(Surface):
    canvas_class = WaterfallCanvas

    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.rows = RowImage()
        self._key = self._columns = self._start = None
        self.setMinimumSize(260, 196)

    def area(self):
        right = 32 if self.owner.mode == "spectrum" else 74
        return QRectF(66, 30, max(1, self.width()-66-right), max(1, self.height()-68))

    def columns(self):
        v = self.owner
        width = max(1, round(self.area().width()*self.devicePixelRatioF()))
        width = min(width, (32*1024*1024)//v.history.capacity)
        key = v.format, v.axis, width
        if self._key != key:
            self._key = key
            self._columns = FrequencyColumns(*key)
        return self._columns

    def waterfall_params(self):
        v = self.owner
        if v.history and v.history.at() and v.mode != "spectrum":
            return v.history, self.columns(), v.db_range
        return None

    def render_stats(self):
        return dict(super().render_stats(), uploaded_rows=self.rows.uploaded, row_writes=self.rows.writes)

    def _draw(self, p):
        v, r = self.owner, self.area()
        p.box(QRectF(self.rect()), "bg.base")
        p.box(r, "bg.subtle", border="primary" if self.hasFocus() else None)
        if not v.format:
            p.text(r, tr(v, "media.scopeNone"), "text.secondary", "center")
            return
        params = self.waterfall_params()
        if params:
            self.rows.draw(p, r, *params)
            if v.mode == "overlay":
                p.box(r, ink("bg.base", .58))
        p.static_layer()
        frame = v.history.at()
        if not frame:
            p.text(r, tr(v, "media.spectralData"), "text.secondary", "center")
            return
        if v.mode != "waterfall":
            self._bars(p, r, frame)
        if v._band:
            low, high = v._band.low, v._band.high
            x, end = max(0., v.axis.project(low)), min(1., v.axis.project(high))
            if x < end:
                p.box(QRectF(r.left()+r.width()*x, r.top(), r.width()*(end-x), r.height()),
                      ink("primary", .16), border="primary")
        self._probe(p, r)

    def _static_key(self):
        v = self.owner
        if v.format:
            return v.axis, v.mode, v.format, v.db_range, v.history.capacity
        return None

    def _draw_static(self, p):
        v, r = self.owner, self.area()
        fmt, axis = v.format, v.axis
        low, high = v.db_range
        time_axis = v.mode == "waterfall"
        unit = "s" if time_axis else tr(v, "media.spectralUnit") if fmt.calibrated else tr(v, "media.spectralGuess")
        p.text(QRectF(0, 0, 130, 22), unit, "text.secondary")
        lines = []
        for j in range(7):
            h = r.top()+r.height()*j/6
            if time_axis:
                text = f"{-j/6*v.history.capacity*fmt.hop/fmt.sample_rate:.2f}"
            else:
                text = f"{high-(high-low)*j/6:g}" if fmt.calibrated else "—"
            p.text(QRectF(0, h-10, r.left()-22, 20), text, "text.secondary", "right")
            for x in range(int(r.left()), int(r.right()), 8):
                lines.append((x, h, min(r.right(), x+4), h))
        count = max(1, min(6, int(r.width()/74)))
        for i in range(count+1):
            x = r.left()+i*r.width()/count
            hz = axis.unproject(i/count)
            label = f"{hz/1000:.3g}k" if hz >= 1000 else f"{hz:.3g}"
            p.text(QRectF(x-30, r.bottom()+6, 60, 20), label, "text.secondary", "center")
            lines.append((x, r.top(), x, r.bottom()))
        p.lines(lines, ink("border.strong", .58))
        p.text(QRectF(r.right()-52, 0, 52, 22), "Hz", "text.secondary", "right")
        if axis.kind == "log":
            p.text(QRectF(r.left()-47, r.bottom()+6, 30, 20), tr(v, "media.spectralDC"),
                   "text.secondary", "center", "xs")
        if v.mode != "spectrum":
            table = palette()
            h = r.height()/64
            for i, color in enumerate(table[::4]):
                p.box(QRectF(r.right()+12, r.bottom()-(i+1)*h, 8, h+1), QColor(*map(int, color)))
            for j in range(4):
                label = f"{high-(high-low)*j/3:g}" if fmt.calibrated else "—"
                p.text(QRectF(r.right()+24, r.top()+r.height()*j/3-10, 48, 20), label, "text.secondary")

    def _bars(self, p, r, frame):
        v = self.owner
        columns = self.columns()
        low, high = v.db_range
        def ys(levels):
            return r.bottom()-np.clip((levels-low)/(high-low), 0, 1)*r.height()
        x = r.left()+(columns.columns+.5)*r.width()/columns.width
        y = ys(columns.maxima(frame.levels))
        z = ys(columns.maxima(v.history.peaks))
        if len(x):
            strokes = [(float(u), float(h), float(u), r.bottom()) for u, h in zip(x, y) if h < r.bottom()]
            if strokes:
                p.lines(strokes, ink("primary", .88), max(.6, 1/self.devicePixelRatioF()))
            points = [(float(u), float(h)) for u, h in zip(x, z)]
            p.polygon(points, border="success", closed=False, width=1.4)
        if columns.dc:
            p.box(QRectF(r.left()-14, r.top(), 6, r.height()), "bg.subtle")
            level = float(ys(frame.levels[0]))
            p.box(QRectF(r.left()-14, level, 6, r.bottom()-level), "primary")

    def _probe(self, p, r):
        v = self.owner
        probe = v.probe()
        if not probe:
            return
        dc = probe.hz == 0 and v.axis.kind == "log"
        u = v.axis.project(probe.hz)
        x = r.left()-11 if dc else r.left()+r.width()*max(0, min(u, 1))
        p.line(x, r.top(), x, r.bottom(), "text.primary")
        if v.mode != "spectrum":
            y = r.top()+(v._row+.5)/v.history.capacity*r.height()
            p.line(r.left(), y, r.right(), y, "text.primary")
        arrow = "" if dc else "← " if u < 0 else "→ " if u > 1 else ""
        text = arrow+_hz(probe.hz)+"   "+v._value(probe)
        width = min(188, r.width())
        left = x+10 if x+10+width <= r.right() else x-10-width
        rect = QRectF(max(r.x(), left), r.y()+12, width, 26)
        p.box(rect, "bg.base", T("radius.sm"), border="border")
        p.text(rect.adjusted(6, 0, -6, 0), text, "text.primary", "center")

    def _at(self, pos):
        v, r = self.owner, self.area()
        if not v.axis:
            return None
        if v.axis.kind == "log" and r.x()-20 <= pos.x() < r.x()-2:
            return 0.
        return v.axis.unproject((pos.x()-r.left())/r.width())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.owner.axis:
            self._start = event.position()

    def mouseMoveEvent(self, event):
        v, pos = self.owner, event.position()
        hz = self._at(pos)
        if hz is None:
            return
        if self._start is not None:
            v.set_band(*sorted((self._at(self._start), hz)))
        elif not v._pin.isChecked() and self.area().adjusted(-18, 0, 0, 0).contains(pos):
            r = self.area()
            row = 0 if v.mode == "spectrum" else int((pos.y()-r.y())/r.height()*v.history.capacity)
            v.set_probe(hz, row=min(v.history.capacity-1, max(row, 0)), pinned=False)

    def mouseReleaseEvent(self, event):
        if self._start is not None and event.button() == Qt.LeftButton:
            a, b = self._start, event.position()
            self._start = None
            if abs(a.x()-b.x()) >= 3:
                low, high = sorted((self._at(a), self._at(b)))
                self.owner.set_band(low, high, closed=high == self.owner.format.sample_rate/2, request=True)
            else:
                self.owner.set_probe(self._at(b), pinned=True)

    def event(self, event):
        if event.type() in (QEvent.UngrabMouse, QEvent.Hide, QEvent.WindowDeactivate):
            self._start = None
        return super().event(event)


class SpectrumAnalyzer(QWidget):
    """当前频谱、时间瀑布和叠加视图共用同一组频率探针与选区。"""

    probe_changed = Signal(object)
    band_requested = Signal(object)
    frozen_changed = Signal(bool, object)
    bus_requested = Signal()
    _modes = ("spectrum", "waterfall", "overlay")

    def __init__(self, parent=None, *, backend="auto", history_rows=512):
        super().__init__(parent)
        if type(history_rows) is not int or history_rows < 1:
            raise ValueError("历史行数须为正整数")
        self._capacity = history_rows
        self.history = self.format = self.axis = self._band = self._last = None
        self.mode = "spectrum"
        self.db_range = (-90., 0.)
        self._hz, self._row = None, 0
        self._paused = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._present)
        root = QVBoxLayout(self)
        root.setSpacing(T("layout.inline.gap"))
        root.setContentsMargins(0, 0, 0, 0)
        top = ToolRow(self)
        self._title, self._summary = QLabel(self), QLabel(self)
        self._summary.setTextFormat(Qt.PlainText)
        set_font(self._title, "title.sm", "semibold")
        bind_text(self._title, "media.spectrum")
        top.addWidget(self._title)
        top.addWidget(self._summary, 1)
        self._tabs = SegmentedControl(parent=self)
        bind_text(self._tabs, "media.spectrum", "accessibleName")
        self._tabs.currentChanged.connect(self._tab)
        top.addWidget(self._tabs)
        root.addWidget(top)
        self._view = _Spectrum(self, backend)
        self._view.drawn.connect(self._probe_ready, Qt.QueuedConnection)
        bind_text(self._view, "media.spectrum", "accessibleName")
        root.addWidget(self._view, 1)
        bar = ToolRow(self)
        self._axis = ComboBox(parent=self)
        self._axis.activated.connect(self._scale)
        bind_text(self._axis, "media.spectralScale", "accessibleName")
        self._axis.setMinimumWidth(84)
        self._input = DoubleSpinBox(0., 1e9, 0., step=1., decimals=5, suffix=" Hz", parent=self)
        self._input.setKeyboardTracking(False)
        self._input.valueChanged.connect(self._pick)
        bind_text(self._input, "media.spectralHz", "accessibleName")
        self._pin = CheckBox(parent=self)
        bind_text(self._pin, "media.spectralPin")
        self._hold = CheckBox(parent=self)
        bind_text(self._hold, "media.scopeHold")
        self._hold.toggled.connect(self.freeze)
        self._bus = Button(parent=self)
        self._bus.clicked.connect(self.bus_requested)
        bind_text(self._bus, "media.spectralBus")
        bar.addWidget(self._axis)
        bar.addWidget(self._input, 1)
        bar.addWidget(self._pin)
        bar.addWidget(self._hold)
        bar.addWidget(self._bus)
        root.addWidget(bar)
        self._note = QLabel(self)
        self._note.setTextFormat(Qt.PlainText)
        self._note.setWordWrap(True)
        root.addWidget(self._note)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        self._tabs.set_items([tr(self, "media.spectral"+key) for key in ("Bars", "Rows", "Both")], emit=False)
        self._tabs.set_current(self._modes.index(self.mode), animate=False, emit=False)
        self._view.invalidate_layer()
        self._axis.set_items([tr(self, "media.spectralLog"), tr(self, "media.linear")])
        self._refresh()

    def viewport(self):
        return self._view

    def set_format(self, fmt):
        if not isinstance(fmt, SpectrumFormat):
            raise TypeError("请传入 SpectrumFormat")
        if self.format and fmt == self.format:
            return
        if self.format and fmt.version <= self.format.version:
            raise ValueError("切换分析格式须提升版本")
        history = SpectrumHistory(fmt, self._capacity)
        high = fmt.sample_rate/2
        bounds = self.axis
        if bounds and bounds.low < high:
            bounds = SpectrumAxis(bounds.low, min(bounds.high, high), bounds.kind)
        else:
            bounds = SpectrumAxis(min(high/2, float(fmt.resolution)), high)
        was_frozen = self.history and self.history.frozen
        self.history, self.format, self.axis = history, fmt, bounds
        self._view.rows.key = self._view.rows.data = None
        self._view._start = None
        self._row, self._band, self._last = 0, None, None
        with QSignalBlocker(self._hold):
            self._hold.setChecked(False)
        self._refresh()
        if was_frozen:
            self.frozen_changed.emit(False, None)

    def push_bins(self, bins, *, version, serial, sample):
        """由 GUI 线程投递一帧，后台线程可通过 Qt 排队信号接入。"""
        if not self.history or not self.history.push(bins, version=version, serial=serial, sample=sample):
            return False
        if not self.history.frozen:
            self._schedule()
        return True

    def set_axis(self, low, high, kind="log"):
        if not self.format or high > self.format.sample_rate/2:
            raise ValueError("频率轴不能超过奈奎斯特频率")
        self.axis = SpectrumAxis(low, high, kind)
        self._axis.setCurrentIndex(int(kind == "linear"))
        self._schedule()

    def _scale(self, i):
        if self.format:
            low = self.axis.low if i == 1 or self.axis.low > 0 else min(self.axis.high/2, float(self.format.resolution))
            self.set_axis(low, self.axis.high, "linear" if i else "log")

    def set_db_range(self, low, high):
        if not (isfinite(low) and isfinite(high) and low < high):
            raise ValueError("幅值范围无效")
        if self.history and self.history.frozen:
            return False
        self.db_range = low, high
        self._schedule()
        return True

    def set_mode(self, mode):
        index = self._modes.index(mode)
        self.mode = mode
        self._tabs.set_current(index, emit=False, animate=False)
        if mode == "spectrum":
            self._row = 0
        self._schedule()

    def _tab(self, index):
        self.set_mode(self._modes[index])

    def _pick(self, hz):
        self.set_probe(hz, pinned=True)

    def set_probe(self, hz, *, row=0, pinned=True):
        if hz is not None and (not isfinite(hz) or hz < 0):
            raise ValueError("探针频率无效")
        if type(row) is not int or not 0 <= row < self._capacity:
            raise ValueError("探针时间超出范围")
        self._hz, self._row = hz, row
        self._pin.setChecked(pinned and hz is not None)
        with QSignalBlocker(self._input):
            self._input.setValue(hz or 0)
        self._schedule()

    def probe(self):
        if self.history and self._hz is not None:
            return self.history.probe(self._hz, self._row)
        return None

    def band(self):
        return self._band

    def set_band(self, low=None, high=None, *, closed=False, request=False):
        if low is None or not self.format:
            self._band = None
        else:
            self._band = self.format.band(low, high, closed=closed)
            if request and self._band.indices:
                self.band_requested.emit(self._band)
        self._schedule()
        return self._band

    def freeze(self, enabled=True):
        if self.history and self.history.frozen != enabled and self.history.freeze(enabled):
            self.frozen_changed.emit(enabled, self.history.at().serial)
            self._schedule()
        with QSignalBlocker(self._hold):
            self._hold.setChecked(bool(self.history and self.history.frozen))

    def _value(self, probe):
        if probe.state == "ok":
            return ("−∞" if probe.db == -np.inf else f"{probe.db:.2f}")+" dB"
        key = {"uncalibrated": "Guess", "gap": "Gap", "outside": "Outside"}[probe.state]
        return tr(self, "media.spectral"+key)

    def _refresh(self):
        fmt = self.format
        self._axis.setEnabled(bool(fmt))
        self._axis.setCurrentIndex(int(self.axis is not None and self.axis.kind == "linear"))
        text = tr(self, "media.spectralSetup", window=fmt.window, n=fmt.points,
                  khz=f"{fmt.sample_rate/1000:g}") if fmt else ""
        self._summary.setText(text)
        self._summary.setToolTip(text)
        self._schedule()

    def _schedule(self):
        if not self._paused and self.isVisible() and not self._timer.isActive():
            self._timer.start(0)

    def _present(self):
        v = self.probe()
        self._view.redraw()
        data = self.history is not None and self.history.at() is not None
        self._bus.setVisible(not data)
        self._hold.setEnabled(data)
        labels = []
        if not self.format or not data:
            labels.append(tr(self, "media.spectralData"))
        elif not self.format.calibrated:
            labels.append(tr(self, "media.spectralGuess"))
        if v:
            labels.append(tr(self, "media.spectralReadout", hz=_hz(v.hz), value=self._value(v),
                             time=f"{float(v.time):.3f} s" if v.time is not None else "—"))
        if self._band is not None:
            b = self._band
            labels.append(tr(self, "media.spectralBand", a=f"{b.low:g}", b=f"{b.high:g}",
                             count=len(b.indices)) if b.indices else tr(self, "media.spectralNone"))
        elif self.format:
            labels.append(tr(self, "media.spectralBin", n=self.format.points, bin=f"{float(self.format.resolution):.2f}"))
        self._note.setText("     ".join(labels))

    def _probe_ready(self):
        v = self.probe()
        if not self._paused and v != self._last:
            self._last = v
            self.probe_changed.emit(v)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._summary.setVisible(self.width() > 510)
        self._title.setVisible(self.width() > 354)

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
