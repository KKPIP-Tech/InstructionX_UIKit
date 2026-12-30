# -*- coding: utf-8 -*-
"""独立的源波形视图。接收原始样本或分块摘要，不启动音频设备。"""

from collections import OrderedDict
from fractions import Fraction
from math import ceil, floor, isfinite, log2

import numpy as np
from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..i18n import bind_text, tr, watch
from ..media._rows import ToolRow
from ..media._targets import edge_radius
from ..media._surface import Surface, ink
from ..media.peaks import PeakBlock, PeakRequest, SourceRange
from ..media.timing import MediaWindow, rational
from ..theme import T, set_font
from .button import Button
from .combo_box import ComboBox
from .line_edit import LineEdit
from .segmented import SegmentedControl


def _envelope(p, rect, columns, dpr, amplitude, color, width=1):
    middle = rect.center().y()
    scale = max(0, rect.height()*.5-2)/amplitude
    flag = min(4., rect.height()*.5)

    def y(value):
        return middle-min(amplitude, max(-amplitude, value))*scale

    normal, over = [], []
    for col, low, high, _, _ in columns:
        x = rect.left()+(col+.5)/dpr
        normal.append((x, y(high)-.5/dpr, x, y(low)+.5/dpr))
        if high > amplitude:
            over.append((x, rect.top(), x, rect.top()+flag))
        if low < -amplitude:
            over.append((x, rect.bottom()-flag, x, rect.bottom()))
    if normal:
        p.lines(normal, color, width/dpr)
        if len(columns) <= round(rect.width()*dpr):
            path = []
            last = None
            for col, low, high, a, b in columns:
                if a != b or (last is not None and last+1 != a):
                    if len(path) >= 2:
                        p.polygon(path, border=color, width=width/dpr, closed=False)
                    path = []
                if a == b:
                    path.append((rect.left()+(col+.5)/dpr, y(low)))
                last = b
            if len(path) >= 2:
                p.polygon(path, border=color, width=width/dpr, closed=False)
    if over:
        p.lines(over, "danger", width/dpr)


class _Waves(Surface):
    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.owner = owner
        self.gesture = self.preview = None
        self.edge = 0
        self.setMinimumHeight(T("layout.control.h.md")*8)

    def field(self):
        return QRectF(64, 32, max(1, self.width()-80), max(1, self.height()-36))

    def x(self, sample):
        r = self.field()
        return r.left()+float(self.owner._window.x(sample, r.width()))

    def index(self, x):
        r = self.field()
        t = self.owner._window.at(x-r.left(), r.width())
        return max(0, min(self.owner._length, floor(t)))

    def _static_key(self):
        v = self.owner
        return (v._window, v._channels, v._mode.current(), v._reference(), v._amplitude,
                self.preview or v._selection, tr(v, "media.waveLoading"), tr(v, "media.waveGap"),
                tr(v, "media.noAudio"))

    def _draw(self, p):
        v, r = self.owner, self.field()
        p.static_layer()
        if v._channels and v._position is not None:
            with p.clip(r):
                x = self.x(v._position)
                p.line(x, r.top(), x, r.bottom(), "warning", 2)

    def _draw_availability(self, p, rect, key, a, b, empty):
        """只给尚未送达的区间加斜纹，真实缺样保持断开。叠加模式各声道占自己的提示带。"""
        cursor = a
        holes = []
        for lo, hi, _ in self.owner._segments(key, a, b):
            if lo > cursor:
                holes.append((cursor, lo))
            cursor = hi
        if cursor < b:
            holes.append((cursor, b))
        spacing = T("layout.gutter")
        for start, end in holes:
            left, right = self.x(start), self.x(end)
            area = rect.intersected(QRectF(left, rect.y(), right-left, rect.height()))
            if area.isEmpty():
                continue
            with p.clip(area):
                p.lines(((x, area.bottom(), x+area.height(), area.top())
                         for x in range(floor(area.left()-area.height()), ceil(area.right()), spacing)),
                        "border", 1)
        if empty:
            missing = sum(block._missing_in(lo, hi)
                          for lo, hi, block in self.owner._segments(key, a, b))
            text = tr(self.owner, "media.waveGap" if missing == b-a else "media.waveLoading")
            with p.clip(rect):
                p.text(rect, text, "text.secondary", "center")

    def _draw_static(self, p):
        v, r = self.owner, self.field()
        p.box(r, "bg.subtle", T("radius.sm"))
        if not v._channels:
            p.text(r, tr(v, "media.noAudio"), "text.secondary", "center")
            return
        dpr = self.devicePixelRatioF()
        width = max(1, round(r.width()*dpr))
        a, b = floor(v._window.start), ceil(v._window.end)
        ticks = max(1, int(r.width()/94))
        for i in range(ticks+1):
            t = a+(b-a)*i//ticks
            x = r.left()+r.width()*i/ticks
            value = str(t) if (b-a)/width <= 1 else f"{t/v._rate:.3f}"
            p.text(QRectF(x-44, 0, 88, 22), value, "text.secondary", "center" if i < ticks else "left")
            p.line(x, 24, x, 30, "border.strong")
        selected = self.preview or v._selection
        if selected is not None:
            x, y = map(self.x, selected)
            rect = r.intersected(QRectF(x, r.top(), y-x, r.height()))
            p.box(rect, "primary.subtle")
        mode = v._mode.current()
        channels = (v._reference(),) if mode == 2 else v._channels
        step = r.height()/(1 if mode else len(channels))
        v._visible.clear()
        with p.clip(r):
            h = r.height()/len(channels)
            for i, key in enumerate(channels):
                entries = v._columns(key, a, b, width)
                v._visible[key] = entries
                band = QRectF(r.x(), r.top()+i*h, r.width(), h)
                self._draw_availability(p, band, key, a, b, not entries)
            for i, key in enumerate(channels):
                rect = QRectF(r.x(), r.top()+(0 if mode else i)*step, r.width(), step)
                color = ("primary", "success", "warning", "danger")[i % 4]
                _envelope(p, rect, v._visible[key], dpr, v._amplitude, color, 1.5 if not mode else 1)
            if selected:
                for x in map(self.x, selected):
                    p.line(x, r.top(), x, r.bottom(), "primary", 2)
        for i, key in enumerate(channels):
            p.text(QRectF(2, r.top()+i*h, 56, h), key, ("primary", "success", "warning", "danger")[i % 4],
                   "center", bold=True)

    def _update_gesture(self, x, *, preview=True):
        v = self.owner
        kind, initial, span = self.gesture
        at = self.index(x)
        if kind == "move":
            size = span[1]-span[0]
            a = max(0, min(v._length-size, span[0]+at-initial))
            self.preview = a, a+size
        else:
            t = v.snap_sample(at)
            fixed = span[1-self.edge] if kind == "edge" else initial
            self.preview = tuple(sorted((fixed, t)))
        if preview:
            v._refresh()
            self.redraw()
            # 区间可以到排除端，试听永远指向一个真实样本。
            sample = min(at, v._length-1)
            v.scrubbed.emit(sample, Fraction(sample, v._rate), v._revision)

    def mousePressEvent(self, event):
        if self.gesture or event.button() != Qt.LeftButton or not self.owner._channels:
            return
        self.setFocus(Qt.MouseFocusReason)
        x, span = event.position().x(), self.owner._selection
        start, kind = self.index(x), "new"
        if span:
            dist = tuple(abs(self.x(i)-x) for i in span)
            if min(dist) <= edge_radius(self, 8):
                if dist[0] != dist[1]:
                    self.edge = int(dist[1] < dist[0])
                kind = "edge"
            elif span[0] < start < span[1]:
                kind = "move"
        self.gesture = kind, self.owner.snap_sample(start) if kind == "new" else start, span

    def mouseMoveEvent(self, event):
        if self.gesture:
            self._update_gesture(event.position().x())
        elif self.owner._channels:
            r, x = self.field(), event.position().x()
            index = int((x-r.x())*self.devicePixelRatioF())
            text = []
            for key, cols in self.owner._visible.items():
                for i, lo, hi, a, b in cols:
                    if i == index:
                        text.append(f"{key}   {lo:.5g} @ {a}   {hi:.5g} @ {b}")
            self.setToolTip("\n".join(text))

    def mouseReleaseEvent(self, event):
        if not self.gesture or event.button() != Qt.LeftButton:
            return
        v = self.owner
        serial = v._source_serial
        was_previewing = self.preview is not None
        self._update_gesture(event.position().x(), preview=False)
        a, b = self.preview
        self.gesture = self.preview = None
        v._refresh()
        self.redraw()
        if was_previewing:
            v.scrub_finished.emit()
        if serial != v._source_serial or self.gesture is not None:
            return
        if a == b:
            v.seek_requested.emit(min(a, v._length-1))
        elif (a, b) != v._selection:
            v.request_range(a, b)

    def wheelEvent(self, event):
        if self.owner._channels and not self.gesture:
            v, r = self.owner, self.field()
            factor = Fraction(5, 4) if event.angleDelta().y() > 0 else Fraction(4, 5)
            w = v._window.zoom(min(factor, v._window.duration), event.position().x()-r.left(), r.width())
            v.set_window(w.start, w.end)
            event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.owner._schedule()

    def event(self, event):
        if (event.type() in (QEvent.Hide, QEvent.FocusOut, QEvent.UngrabMouse, QEvent.WindowDeactivate)
                and getattr(self, "gesture", None)):
            self.owner.cancel_scrub()
        if event.type() == QEvent.DevicePixelRatioChange and hasattr(self, "owner"):
            self.owner._schedule()
        return super().event(event)


class AudioWaveform(QWidget):
    """源采样选区、摘要订阅、缺口和过零点。所有索引以单声道计。"""

    peaks_requested = Signal(object)
    request_cancelled = Signal(object)
    range_requested = Signal(object)
    seek_requested = Signal(object)
    scrubbed = Signal(object, object, object)
    scrub_finished = Signal()
    window_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        self._id, self._stream, self._revision = "", "", 0
        self._length, self._rate = 0, 1
        self._channels, self._window = (), MediaWindow(0, 1)
        self._selection = self._position = None
        self._amplitude, self._radius = 1., 0
        self._pending, self._cache, self._visible = {}, OrderedDict(), {}
        self._memo, self._coverage, self._bytes = {}, {}, 0
        self._request_epoch = self._source_serial = 0
        self._retry_requested = False
        self._repairs = set()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fetch)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T("layout.inline.gap"))
        row = ToolRow(self)
        self._title = QLabel(self)
        bind_text(self._title, "media.waveform")
        set_font(self._title, "title.sm", "semibold")
        self._channel = ComboBox(parent=self)
        bind_text(self._channel, "media.trackSamples", "accessibleName")
        self._mode = SegmentedControl(parent=self)
        row.addWidget(self._title)
        row.addStretch(1)
        row.addWidget(self._channel)
        row.addWidget(self._mode)
        col.addWidget(row)
        self._view = _Waves(self, backend)
        bind_text(self._view, "media.waveform", "accessibleName")
        self._channel.currentIndexChanged.connect(self._channel_changed)
        self._mode.currentChanged.connect(self._channel_changed)
        col.addWidget(self._view, 1)
        row = ToolRow(self)
        self._fields = []
        for key in ("sampleIn", "sampleOut"):
            field = LineEdit(parent=self)
            bind_text(field, "media."+key, "accessibleName")
            bind_text(field, "media."+key, "placeholderText")
            row.addWidget(field, 1)
            self._fields.append(field)
        for key, slot in (("apply", self._apply), ("retry", self._retry)):
            btn = Button(parent=self)
            bind_text(btn, "media."+key)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        col.addWidget(row)
        self._summary = QLabel(self)
        self._summary.setWordWrap(True)
        self._summary.setTextFormat(Qt.PlainText)
        set_font(self._summary, "sm")
        col.addWidget(self._summary)
        watch(self)
        self._retranslate()

    def _retranslate(self):
        i = self._mode.current()
        self._mode.set_items([tr(self, "media."+k) for k in ("stack", "overlay", "single")], emit=False)
        self._mode.set_current(max(i, 0), animate=False, emit=False)
        self._refresh()
        self._view.redraw()

    def _reference(self):
        return self._channel.currentText()

    def _channel_changed(self):
        self._view.setToolTip("")
        self._update_summary()
        self._view.redraw()

    def viewport(self):
        return self._view

    def set_source(self, source_id, *, sample_rate, channels, length, stream_id="", revision=0):
        channels = tuple(channels)
        if (type(sample_rate) is not int or sample_rate <= 0 or type(length) is not int or length <= 0
                or len(channels) != len(set(channels))):
            raise ValueError("无效的波形源")
        if (source_id, stream_id) == (self._id, self._stream) and revision < self._revision:
            return False
        was_previewing = self._view.preview is not None
        self._source_serial += 1
        pending = self._detach_requests()
        self._cache.clear()
        self._visible.clear()
        self._coverage.clear()
        self._memo.clear()
        self._bytes = 0
        self._view.setToolTip("")
        self._view.gesture = self._view.preview = self._selection = self._position = None
        self._id, self._stream, self._revision = source_id, stream_id, revision
        self._rate, self._channels, self._length = sample_rate, channels, length
        self._window = MediaWindow(0, length)
        self._channel.set_items(channels)
        self._refresh()
        self._schedule()
        self._view.invalidate_layer()
        # 先完成换源。宿主如在取消回调中再次换源，不能用外层状态覆盖后者。
        if was_previewing:
            self.scrub_finished.emit()
        for cmd in pending:
            self.request_cancelled.emit(cmd)
        return True

    def set_window(self, start, end):
        window = MediaWindow(start, end)
        if window.duration < 1 or not self._length:
            raise ValueError("视窗至少覆盖一个采样")
        self._window = window.bounded(MediaWindow(0, self._length))
        self._view.setToolTip("")
        self._update_summary()
        self._schedule()
        self._view.redraw()
        self.window_changed.emit(self._window)

    def set_position(self, sample):
        if sample is not None and (type(sample) is not int or not 0 <= sample < self._length):
            return False
        self._position = sample
        self._view.redraw()
        return True

    def selection(self):
        return self._selection

    def set_selection(self, span):
        if span is not None and not (len(span) == 2 and all(type(i) is int for i in span)
                                     and 0 <= span[0] < span[1] <= self._length):
            raise ValueError("选区越界")
        self._selection = tuple(span) if span else None
        self._refresh()
        self._view.redraw()

    def cancel_scrub(self):
        """撤销波形拖动，保留已确认的选区。只有进入过试听才会通知宿主结束。"""
        if self._view.gesture is None:
            return False
        was_previewing = self._view.preview is not None
        self._view.gesture = self._view.preview = None
        self._refresh()
        self._view.redraw()
        if was_previewing:
            self.scrub_finished.emit()
        return True

    def request_range(self, a, b):
        if 0 <= a < b <= self._length:
            self.range_requested.emit(SourceRange(self._id, self._revision, a, b, "sample",
                                                  self._stream, self._channels))

    def set_snap_radius(self, samples):
        if type(samples) is not int or samples < 0:
            raise ValueError("过零搜索半径无效")
        self._radius = samples
        self._update_summary()

    def set_amplitude(self, value):
        if not isfinite(value) or value <= 0:
            raise ValueError("纵向比例无效")
        self._amplitude = value
        self._view.redraw()

    def snap_sample(self, sample):
        if not self._radius or not self._channels or not 0 <= sample < self._length:
            return sample
        # 带上搜索左端的前一个样本，避免跨分块的符号翻转被遗漏。
        a, b = max(0, sample-self._radius-1), min(self._length, sample+self._radius+1)
        start = end = None
        pieces = []
        for lo, hi, block in self._segments(self._reference(), a, b):
            if block.bucket != 1 or (end is not None and lo != end):
                if end is not None and end > sample:
                    break
                pieces.clear()
                start = end = None
            if block.bucket != 1:
                continue
            if start is None:
                if lo > sample:
                    break
                start = lo
            end = hi
            pieces.append(block.minimum[lo-block.start:hi-block.start])
        if end is None or end <= sample:
            return sample
        if len(pieces) == 1:
            values = pieces[0]
        else:
            values = np.concatenate(pieces)
        return PeakBlock._crossing(values, start, sample, self._radius)

    def samples_per_pixel(self):
        return float(self._window.duration)/max(1, self._view.field().width()*self.devicePixelRatioF())

    def put_peaks(self, channel, block, *, request=None):
        """直接输入静态块或带请求身份回填。回收旧版本时不复用请求。"""
        if (channel not in self._channels or not isinstance(block, PeakBlock)
                or block.end > self._length or block.nbytes > 64*1024*1024):
            return False
        if request is not None:
            if (not isinstance(request, PeakRequest) or request.channel != channel
                    or self._pending.get(request.request_id) != request
                    or block.start > request.start or block.end < request.end or block.bucket > request.bucket):
                return False
            del self._pending[request.request_id]
            self._repairs.discard(request.request_id)
        key = channel, block.start, block.end, block.bucket
        if key in self._cache:
            self._bytes -= self._cache.pop(key).nbytes
        self._cache[key] = block
        self._bytes += block.nbytes
        while len(self._cache) > 256 or self._bytes > 64*1024*1024:
            evicted, old = self._cache.popitem(last=False)
            self._bytes -= old.nbytes
            self._memo.pop(evicted[0], None)
            self._coverage.pop(evicted[0], None)
        self._memo.pop(channel, None)
        self._coverage.pop(channel, None)
        self._view.setToolTip("")
        self._view.invalidate_layer()
        self._update_summary()
        return True

    def _segments(self, key, a, b):
        """同一采样只使用最细的一份数据。相同精度时采用最后回填的块。"""
        if key not in self._coverage:
            blocks = [block for k, block in reversed(self._cache.items()) if k[0] == key]
            edges = sorted({t for block in blocks for t in (block.start, block.end)})
            blocks.sort(key=lambda block: block.bucket)
            spans = []
            for lo, hi in zip(edges, edges[1:]):
                current = next((d for d in blocks if d.start <= lo < d.end), None)
                if current is None:
                    continue
                if spans and spans[-1][2] is current and spans[-1][1] == lo:
                    spans[-1] = spans[-1][0], hi, current
                else:
                    spans.append((lo, hi, current))
            self._coverage[key] = spans
        for lo, hi, block in self._coverage[key]:
            if lo < b and hi > a:
                yield max(a, lo), min(b, hi), block

    def _columns(self, key, a, b, width):
        memo = self._memo.get(key)
        if memo and memo[0] == (a, b, width):
            return memo[1]
        result = []
        for lo, hi, block in self._segments(key, a, b):
            result.extend(block._columns(a, b, width, lo, hi))
        self._memo[key] = (a, b, width), result
        return result

    def _schedule(self):
        self._request_epoch += 1
        if self.isVisible():
            self._timer.start(0)

    def _repair_blocks(self, a, b, bucket):
        # 原始采样中的缺口也要请求原始采样，缩小时的粗略摘要不能修补它。
        for key in self._channels:
            for lo, hi, block in self._segments(key, a, b):
                if not block.missing or block.bucket > bucket:
                    continue
                step = block.bucket*2048
                for start in range(lo//step*step, hi, step):
                    end = min(start+step, self._length)
                    if block._missing_in(max(start, lo), min(end, hi)):
                        yield key, start, end, block.bucket

    def _fetch(self):
        if not self._channels or not self.isVisible():
            return
        self._request_epoch += 1
        epoch = self._request_epoch
        bucket = 2**max(0, floor(log2(max(1, self.samples_per_pixel()))))
        a, b = floor(self._window.start), ceil(self._window.end)
        step = bucket*2048

        def covered(key, start, end):
            cursor, stop = max(a, start), min(b, end)
            for lo, hi, block in self._segments(key, cursor, stop):
                if lo > cursor or block.bucket > bucket:
                    return False
                cursor = hi
            return cursor >= stop

        wanted = set()
        for key in self._channels:
            for start in range(a//step*step, b, step):
                end = min(self._length, start+step)
                if not covered(key, start, end):
                    wanted.add((key, start, end, bucket))
        retry, self._retry_requested = self._retry_requested, False
        repairs = set()
        if retry or self._repairs:
            repairs.update(self._repair_blocks(a, b, bucket))
        if retry:
            wanted.update(repairs)
        for k, req in tuple(self._pending.items()):
            params = req.channel, req.start, req.end, req.bucket
            if not retry and k in self._repairs and params in repairs:
                wanted.discard(params)
                continue
            restart = retry and (not repairs or params in repairs)
            if params not in wanted or restart:
                self._repairs.discard(k)
                if self._pending.pop(k, None) is not None:
                    self.request_cancelled.emit(req)
                    if epoch != self._request_epoch:
                        return
            else:
                wanted.remove(params)
        for key, start, end, level in sorted(wanted):
            # 同步响应可一次带回相邻数据，也可能切换来源、窗口或隐藏控件。
            repair = (key, start, end, level) in repairs
            if repair:
                # 前一次同步回填可能已经补齐了多个块。
                if not any(block.bucket == level and block._missing_in(lo, hi)
                           for lo, hi, block in self._segments(key, max(a, start), min(b, end))):
                    if level != bucket or covered(key, start, end):
                        continue
                    repair = False
            elif covered(key, start, end):
                continue
            cmd = PeakRequest(self._id, self._revision, self._stream, key, start, end, level)
            self._pending[cmd.request_id] = cmd
            if repair:
                self._repairs.add(cmd.request_id)
            self.peaks_requested.emit(cmd)
            if epoch != self._request_epoch:
                return

    def _detach_requests(self):
        self._request_epoch += 1
        self._timer.stop()
        requests = tuple(self._pending.values())
        self._pending.clear()
        self._repairs.clear()
        self._retry_requested = False
        return requests

    def _retry(self):
        # 保留旧块，直到宿主送达更正数据。没有确认的缺口时允许重启挂起的读取。
        self._retry_requested = True
        self._schedule()

    def _apply(self):
        try:
            a, b = (int(f.text()) for f in self._fields)
            if not 0 <= a < b <= self._length:
                raise ValueError
            self.request_range(a, b)
        except ValueError:
            self._summary.setText(tr(self, "media.invalid"))

    def _refresh(self):
        span = self._view.preview or self._selection
        for i, f in enumerate(self._fields):
            if not f.hasFocus():
                f.setText(str(span[i]) if span else "")
        self._update_summary()

    def _update_summary(self):
        span = self._view.preview or self._selection
        items = []
        if span:
            n = span[1]-span[0]
            items.append(tr(self, "media.sampleRange", count=n, seconds=f"{n/self._rate:.4f}"))
        a, b = floor(self._window.start), ceil(self._window.end)
        missing, raw = 0, False
        for lo, hi, block in self._segments(self._reference(), a, b):
            unavailable = block._missing_in(lo, hi)
            missing += unavailable
            raw |= block.bucket == 1 and unavailable < hi-lo
        if self._radius and not raw:
            items.append(tr(self, "media.noSnap"))
        if missing:
            items.append(tr(self, "media.missingSamples", count=missing))
        self._summary.setText("  ·  ".join(items))

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule()

    def hideEvent(self, event):
        for cmd in self._detach_requests():
            self.request_cancelled.emit(cmd)
        super().hideEvent(event)
