# -*- coding: utf-8 -*-
"""视频示波器。仅接受与请求凭证匹配的结果，冻结期间只记最新目标。"""

from dataclasses import replace
from math import ceil, isfinite, log2
from operator import index

import numpy as np
from PySide6.QtCore import QEvent, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainterPath, QPen, QRhiCommandBuffer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..media._accessibility import _announce
from ..i18n import bind_text, tr, watch
from ..icons import get_icon
from ..media._rows import ToolRow
from ..media._scope_compute import ScopeCompute, _Job
from ..media._surface import Surface, _Canvas, ink
from ..media._scope_trace import Trace
from ..media.scopes import AnalysisKey, ScopeFrame, _Samples, scope_region
from ..theme import T, ThemeManager, set_font
from .button import Button
from .checkbox import CheckBox
from .combo_box import ComboBox
from .icon_button import IconButton
from .popover import Popover
from .segmented import SegmentedControl
from .slider import Slider


class _ScopeCanvas(_Canvas):
    """先在同一个 QRhi 上分桶，再让 Canvas 绘制上一帧已核验的读数。"""

    def __init__(self, parent):
        self.compute = ScopeCompute()
        self._running = None
        super().__init__(parent)
        self.destroyed.connect(self.compute.release)
        self.frameSubmitted.connect(self._collect)

    def _discard(self):
        self._running = None
        self.compute.release()

    def graphicsResourcesInvalidated(self):
        self._discard()
        super().graphicsResourcesInvalidated()

    def releaseResources(self):
        self._discard()
        super().releaseResources()

    def render(self, cb, *args):
        if isinstance(cb, QRhiCommandBuffer) and self._running is None:
            plot = self.parentWidget()
            owner = plot.v
            job = owner._pending
            if job is not None and owner._ready is None and plot._canvas is self:
                try:
                    if self.compute.submit(self.rhi(), cb, job):
                        self._running = job
                    else:
                        owner._defer(None, "unsupported")
                except (OSError, RuntimeError, TypeError, ValueError) as exc:
                    owner._defer(None, type(exc).__name__)
        super().render(cb, *args)

    def _collect(self):
        job, self._running = self._running, None
        if not job:
            return
        try:
            frame = self.compute.take(job)
        except (RuntimeError, TypeError, ValueError):
            frame = None
        plot = self.parentWidget()
        if plot and plot._canvas is self and plot.v._pending is job:
            plot.v._defer(frame, "" if frame else "readback")


class _ScopePlot(Surface):
    canvas_class = _ScopeCanvas

    def __init__(self, owner, backend):
        super().__init__(owner, backend=backend)
        self.v = owner
        self.probe = None
        self.plots, self.images = [], {}
        self.setMinimumHeight(212)
        ThemeManager.instance().theme_changed.connect(self.invalidate)

    def invalidate(self):
        self.images.clear()
        self.plots.clear()
        self._probe(None)
        self.redraw()

    def _vector_texture(self, data):
        if "scopeVector" not in self.images:
            h, w = data.shape
            image = QImage(w, h, QImage.Format_RGBA8888)
            rgba = np.frombuffer(image.bits(), np.uint8).reshape(h, w, 4)[::-1]
            rgba[..., :3] = ink("primary").getRgb()[:3]
            strength = np.log1p(data.astype(np.float32))
            rgba[..., 3] = np.where(data, 44+211*strength/max(1., float(strength.max())), 0)
            self.images["scopeVector"] = image
        return self.images["scopeVector"]

    def _trace(self, p, area, mode, data, size, lo, hi):
        parade = mode == "scopeRGB"
        parts = 3 if parade else 1
        dpr = self.devicePixelRatioF()
        width = max(1, round(area.width()*dpr/parts))
        height = max(1, round(area.height()*dpr))
        gain = self.v._gain
        stamp = (mode, lo, hi, width, height, self.v._envelope, gain)
        cached = self.images.get("trace")
        if cached is None or cached[0] != stamp:
            trace = Trace.project(data, size, lo, hi, width, height)
            image = trace.texture(gain, overlay=mode == "scopeOverlay", envelope=self.v._envelope)
            cached = self.images["trace"] = (stamp, trace, image)
        _, trace, image = cached
        p.image(area, image)
        if parade:
            for i in range(3):
                left = area.x()+i*area.width()/3
                if i:
                    p.line(left, area.top(), left, area.bottom(), "media.scope.grid")
                p.text(QRectF(left, area.bottom()+2, area.width()/3, 22), "RGB"[i],
                       "text.primary", "center", "xs", True)
        return trace

    def _grid(self, p, outer, area, r, lo, hi, parade):
        p.box(area.adjusted(0, -4, 0, 4), "media.scope.field", T("radius.sm"))
        count = 3 if parade else 1
        for i in range(1, count*4):
            x = area.x()+area.width()*i/(count*4)
            p.line(x, area.top(), x, area.bottom(), "media.scope.minor")
        for i in range(5):
            y = area.bottom()-area.height()*i/4
            code = lo+(hi-lo)*i/4
            label = f"{r.ire(code):.3g}" if r and r.black is not None else str(round(code))
            p.text(QRectF(outer.left(), y-11, 44, 22), label, "text.secondary", "right", "xs")
            p.lines(((x, y, min(x+4, area.right()), y) for x in range(ceil(area.x()), int(area.right()), 8)),
                    "media.scope.grid", 1)

    def _draw(self, p):
        self.plots = []
        w, h = self.width(), self.height()
        mode = self.v._mode
        if mode == "scopeRGB" and self.v._overlay_rgb:
            mode = "scopeOverlay"
        if mode == "scopeDual" and w >= 640 and not self.v._compact:
            cut = max(w*.56, w-h-16)
            self._panel(p, QRectF(0, 0, cut-6, h), "scopeLuma")
            self._panel(p, QRectF(cut+6, 0, w-cut-6, h), "scopeVector")
        else:
            self._panel(p, QRectF(0, 0, w, h), mode if mode != "scopeDual" else "scopeLuma")

    def _panel(self, p, outer, mode):
        v, frame = self.v, self.v._frame
        key = frame.key if frame else v._key
        r = key.signal_range if key else None
        p.box(outer, "bg.subtle", T("radius.md"))
        area = outer.adjusted(52, 40, -16, -24)
        if area.isEmpty():
            return
        title = tr(v, "media."+mode)
        known = r and r.black is not None
        size = 2**r.bits if r else 256
        data = None
        if frame:
            data = {"scopeLuma": frame.waveform, "scopeRGB": frame.rgb,
                    "scopeVector": frame.vectorscope, "scopeHist": frame.histogram,
                    "scopeOverlay": frame.rgb}[mode]
        lo, hi = (r.black, r.white) if known and not v._full.isChecked() else (0, size-1)
        if mode == "scopeVector":
            diameter = min(outer.width()-68, outer.height()-80)
            area = QRectF(outer.center().x()-diameter/2, outer.center().y()+8-diameter/2, diameter, diameter)
            if diameter < 20:
                return
            calibrated = bool(known and r.center is not None and r.space)
            title += f"  ·  {v._target:.0%}" if calibrated else "  ·  "+tr(v, "media.scopeRaw")
            center = area.center()
            radius = area.width()/2
            for step in (.25, .5, .75, 1.):
                p.dot(center.x(), center.y(), radius*step, None, border="border.strong")
            p.line(area.left(), center.y(), area.right(), center.y(), "border.strong")
            p.line(center.x(), area.top(), center.x(), area.bottom(), "border.strong")
            if calibrated:
                kr, kb = {"bt601": (.299, .114), "bt2020": (.2627, .0593)}.get(r.space.lower(), (.2126, .0722))
                span = (r.chroma_width or size)*v._target/size
                for label, (red, green, blue), token in (("R", (1, 0, 0), "danger"), ("Mg", (1, 0, 1), "danger"),
                    ("B", (0, 0, 1), "primary"), ("Cy", (0, 1, 1), "success"), ("G", (0, 1, 0), "success"),
                    ("Yl", (1, 1, 0), "warning")):
                    yy = kr*red+(1-kr-kb)*green+kb*blue
                    dx = (blue-yy)/(1-kb)*span*radius
                    dy = -(red-yy)/(1-kr)*span*radius
                    p.box(QRectF(center.x()+dx-4, center.y()+dy-4, 8, 8), "bg.base", 1, border=token)
                    p.text(QRectF(center.x()+dx*1.19-16, center.y()+dy*1.19-10, 32, 20),
                           label, "text.secondary", "center", "xs")
            if data is not None:
                offset = (r.center/size-.5) if calibrated else 0.
                image = self._vector_texture(data)
                area.translate(-offset*diameter, offset*diameter)
                p.image(area, image)
            lo, hi = 0, size-1
        elif mode == "scopeHist":
            title += "  ·  "+tr(v, "media.scopeRaw")
            self._histogram(p, area, data, lo, hi)
        else:
            title += "  ·  "+("IRE" if known else tr(v, "media.scopeRaw"))
            if v._envelope:
                title += "  ·  "+tr(v, "media.scopeEnvelope")
            self._grid(p, outer, area, r, lo, hi, mode == "scopeRGB")
            if data is not None:
                data = self._trace(p, area, mode, data, size, lo, hi)
        p.text(outer.adjusted(14, 4, -8, 0).intersected(QRectF(outer.left(), 4, outer.width(), 26)),
               title, "text.secondary", "left", "sm", True)
        text = "media.scope.luma" if mode in ("scopeLuma", "scopeRGB", "scopeOverlay") else "text.secondary"
        if data is None:
            msg = tr(v, "media.scopeUnavailable") if frame else v._waiting()
            p.text(area, msg, text, "center")
        elif not frame.count:
            p.text(area, tr(v, "media.empty"), text, "center")
        else:
            self.plots.append((mode, area, data, lo, hi))
            if v._sample:
                self._paint_sample(p, mode, area, data, size, lo, hi)

    def _paint_sample(self, p, mode, area, data, size, lo, hi):
        key, pixel, luma, rgb, chroma = self.v._sample
        if key != self.v._frame.key:
            return

        def ring(u, v, color):
            x, y = area.x()+u*area.width(), area.bottom()-v*area.height()
            p.dot(x, y, 6, None, border="media.scope.field", width=4)
            p.dot(x, y, 6, None, border=color, width=2)

        if isinstance(data, Trace):
            left, _, span, _ = key.region
            levels = (luma,) if mode == "scopeLuma" else rgb
            for i, code in enumerate(levels):
                location = data.locate(pixel[0]-left, code, span, size, i)
                if location is not None:
                    x, y = location
                    if mode == "scopeRGB":
                        x = (x+i)/3
                    color = "warning" if mode == "scopeLuma" else "media.scope."+("red", "green", "blue")[i]
                    ring(x, y, color)
        elif mode == "scopeVector" and chroma:
            bins = data.shape[0]
            u, v = (code*bins//size for code in chroma)
            if data[v, u]:
                ring((u+.5)/bins, (v+.5)/bins, "warning")
        elif mode == "scopeHist" and lo <= luma <= hi and data[luma]:
            x = area.x()+(luma-lo+.5)*area.width()/(hi+1-lo)
            p.line(x, area.top(), x, area.bottom(), "warning", 2)

    def _histogram(self, p, area, data, lo, hi):
        for i in range(5):
            x = area.x()+i*area.width()/4
            p.line(x, area.top(), x, area.bottom())
            p.text(QRectF(x-28, area.bottom(), 56, 20), str(round(lo+(hi-lo)*i/4)), "text.secondary", "center", "xs")
        if data is not None:
            n = max(1., float(data[lo:hi+1].max()))
            count = min(hi-lo+1, int(area.width()))
            scale = area.width()/count
            starts = np.arange(count)*(hi-lo+1)//count
            peaks = np.maximum.reduceat(data[lo:hi+1], starts)
            p.lines(((area.x()+(i+.5)*scale, area.bottom(), area.x()+(i+.5)*scale,
                      area.bottom()-area.height()*k/n) for i, k in enumerate(peaks) if k), "primary", max(1., scale))

    def _probe(self, result):
        if self.probe == result:
            return
        self.probe = result
        if result:
            if "counts" in result:
                description = tr(self, "media.scopeOverlayProbe", domain=result["domain"],
                                 red=result["counts"][0], green=result["counts"][1], blue=result["counts"][2])
            else:
                description = tr(self, "media.scopeProbe", domain=result["domain"], count=result["count"])
            self.setAccessibleDescription(description)
            self.v._info.setText(description)
        else:
            self.setAccessibleDescription("")
            self.v._status()
        self.v._overlay()
        self.v.probe_changed.emit(result)

    def mouseMoveEvent(self, event):
        for mode, area, data, lo, hi in self.plots:
            if area.contains(event.position()) and self.v._frame:
                key = self.v._frame.key
                x = min(.999999, max(0, (event.position().x()-area.x())/area.width()))
                y = min(.999999, max(0, (area.bottom()-event.position().y())/area.height()))
                n = 2**key.signal_range.bits
                if mode == "scopeHist":
                    column = int(lo+x*(hi+1-lo))
                    domain, count = str(column), data[column]
                elif isinstance(data, Trace):
                    part = int(3*x) if mode == "scopeRGB" else 0
                    if mode == "scopeRGB":
                        x = x*3-part
                    a, _, width, _ = key.region
                    (x0, x1), (low, high), counts = data.hit(x, y, a, width, n)
                    channel = "RGB"[part] if mode == "scopeRGB" else "RGB" if mode == "scopeOverlay" else "Y"
                    domain = f"X [{x0},{x1})  {channel} [{low},{high})"
                    if mode == "scopeLuma" and key.signal_range.black is not None:
                        start, end = key.signal_range.ire(low), key.signal_range.ire(high-1)
                        domain += f"  {start:.1f}" + (f"–{end:.1f}" if high-low > 1 else "") + " IRE"
                    result = dict(domain=domain, count=counts[part], key=key, mode=mode,
                                  columns=(x0, x1), codes=(low, high), channel=channel)
                    if mode == "scopeOverlay":
                        result.update(count=max(counts), counts=counts)
                    return self._probe(result)
                else:
                    h, w = data.shape
                    col, row = int(x*w), int(y*h)
                    count = data[row, col]
                    domain = (f"Cb [{ceil(col*n/w)},{ceil((col+1)*n/w)})  "
                              f"Cr [{ceil(row*n/h)},{ceil((row+1)*n/h)})")
                return self._probe({"domain": domain, "count": int(count), "key": key, "mode": mode})
        self._probe(None)

    def leaveEvent(self, event):
        self._probe(None)
        super().leaveEvent(event)


class VideoScopes(QWidget):
    """独立使用或 attach 到 VideoViewer 的分析面板。播放器由宿主继续驱动。"""

    region_requested = Signal(object)
    analysis_requested = Signal(object)
    scope_frame_changed = Signal(object)
    original_requested = Signal(object)
    hold_changed = Signal(bool)
    probe_changed = Signal(object)
    _modes = ("scopeDual", "scopeLuma", "scopeRGB", "scopeVector", "scopeHist")
    _keys = ("dual", "luma", "rgb", "vector", "histogram")

    def __init__(self, parent=None, *, backend="auto", compact=False):
        super().__init__(parent)
        self._compact = bool(compact)
        self._frame = self._key = self._viewer = self._drag = self._sample = None
        self._mode, self._target = self._modes[0], .75
        self._gain = 1.
        self._overlay_rgb = False
        self._envelope = False
        self._paused = self._queued = False
        self._version = 0
        self._pending = self._ready = None
        self._stats = dict(path="", reason="", cpu=0, compute=0, host=0, cancelled=0)
        self._delivery = QTimer(self)
        self._delivery.setSingleShot(True)
        self._delivery.timeout.connect(self._deliver)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(T("layout.inline.gap"))
        row = ToolRow(self)
        self._title = QLabel(self)
        set_font(self._title, "title.sm", "semibold")
        bind_text(self._title, "media.scopeTitle")
        self._tabs = SegmentedControl(parent=self)
        bind_text(self._tabs, "media.scopeTitle", "accessibleName")
        self._tabs.currentChanged.connect(self._change)
        self._hold, self._full = CheckBox(parent=self), CheckBox(parent=self)
        bind_text(self._hold, "media.scopeHold")
        bind_text(self._full, "media.scopeRange")
        self._hold.clicked.connect(self._freeze)
        self._full.toggled.connect(self._range)
        self._menu = ComboBox(parent=self)
        bind_text(self._menu, "media.scopeTitle", "accessibleName")
        self._menu.activated.connect(self._select_single)
        row.addWidget(self._title)
        row.addStretch()
        self._settings = IconButton(parent=self)
        bind_text(self._settings, "media.scopeDisplay", "accessibleName")
        bind_text(self._settings, "media.scopeDisplay", "toolTip")
        self._settings.clicked.connect(self._show_options)
        self._popup = None
        ThemeManager.instance().theme_changed.connect(self._update_icon)
        self._update_icon()
        for widget in (self._tabs, self._menu, self._hold, self._full, self._settings):
            row.addWidget(widget)
        column.addWidget(row)
        self._plot = _ScopePlot(self, backend)
        self._plot.backend_changed.connect(self._raster)
        bind_text(self._plot, "media.scopeTitle", "accessibleName")
        column.addWidget(self._plot, 1)
        self._info = QLabel(self)
        self._info.setTextFormat(Qt.PlainText)
        self._info.setWordWrap(True)
        self._info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        set_font(self._info, "sm")
        footer = QHBoxLayout()
        footer.addWidget(self._info, 1)
        self._region, self._reset, self._original = [Button(parent=self) for _ in range(3)]
        for w, key in ((self._region, "scopeSelect"), (self._reset, "scopeFull"), (self._original, "scopeFullInput")):
            bind_text(w, "media."+key)
            footer.addWidget(w)
        self._region.setCheckable(True)
        self._region.hide()
        self._region.toggled.connect(self._overlay)
        self._reset.clicked.connect(self._clear)
        self._original.clicked.connect(self._request_original)
        column.addLayout(footer)
        self.set_compact(compact)
        watch(self)
        self._retranslate()

    def viewport(self):
        return self._plot

    def set_compact(self, compact):
        """窄栏显示模式、冻结和结果摘要。区域与原片请求仍可由宿主控制。"""
        self._compact = bool(compact)
        self._sync_modes()
        self._full.setVisible(not compact)
        self._reset.setVisible(not compact)
        self._region.setVisible(not compact and self._viewer is not None)
        if compact:
            self._region.setChecked(False)
        self._plot.setMinimumHeight(T("layout.control.h.md")*5 if compact else 212)
        self._status()

    def _sync_modes(self, *, translate=False):
        # 宿主的双窗偏好在窄栏暂时投影为亮度页。只有用户选了其他页才覆盖偏好。
        single = self._compact or self.width() < 640
        self._title.setVisible(not self._compact and self.width() >= 684)
        if translate or getattr(self, "_single", None) != single:
            self._single = single
            names = [tr(self, "media."+key) for key in self._modes]
            self._tabs.set_items(names[int(single):], emit=False)
            with QSignalBlocker(self._menu):
                self._menu.clear()
                self._menu.addItems(names[1:])
            self._sync_selection()
            self._plot._probe(None)
            self._plot.redraw()
        self._menu.setVisible(self._compact)
        self._tabs.setVisible(not self._compact)

    def _sync_selection(self):
        index = self._modes.index(self._mode)
        self._tabs.set_current(max(0, index-int(self._single)), animate=False, emit=False)
        self._menu.setCurrentIndex(max(0, index-1))

    def _update_icon(self):
        self._settings.set_icon(get_icon("settings-profiles"))

    def _show_options(self):
        if not self._popup:
            popup = self._popup = Popover(parent=self)
            body = QWidget(popup)
            body.setMinimumWidth(T("layout.control.h.md")*8)
            col = QVBoxLayout(body)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(T("layout.inline.gap"))
            self._edge_toggle = CheckBox(parent=body, checked=self._envelope)
            bind_text(self._edge_toggle, "media.scopeEnvelope")
            self._edge_toggle.toggled.connect(self.set_envelope)
            self._gain_label = QLabel(body)
            self._gain_label.setTextFormat(Qt.PlainText)
            self._slider = Slider(minimum=-30, maximum=30, parent=body)
            self._slider.set_tip_enabled(False)
            bind_text(self._slider, "media.scopeIntensity", "accessibleName")
            self._slider.valueChanged.connect(self._adjust_gain)
            self._rgb_switch = SegmentedControl(parent=body)
            bind_text(self._rgb_switch, "media.scopeLayout", "accessibleName")
            self._rgb_switch.currentChanged.connect(self._arrange)
            default = Button(parent=body)
            bind_text(default, "media.scopeResetGain")
            default.clicked.connect(self._reset_gain)
            for item in (self._rgb_switch, self._edge_toggle, self._gain_label, self._slider, default):
                col.addWidget(item)
            popup.set_content(body)
        self._sync_options()
        self._popup.show_for(self._settings, placement="bottom")

    def _sync_options(self):
        if self._popup:
            self._popup.set_title(tr(self, "media.scopeDisplay"))
            self._rgb_switch.set_items([tr(self, "media.scopeParade"), tr(self, "media.scopeOverlay")],
                                       emit=False)
            self._rgb_switch.set_current(int(self._overlay_rgb), animate=False, emit=False)
            self._sync_gain()

    def _sync_gain(self):
        if self._popup:
            with QSignalBlocker(self._slider):
                self._slider.setValue(round(log2(self._gain)*10))
            label = tr(self, "media.scopeGain", value=f"{self._gain:.0%}")
            self._gain_label.setText(label)
            self._slider.setAccessibleDescription(label)

    def _arrange(self, index):
        self.set_mode("rgb_overlay" if index else "rgb", target=self._target)

    def _adjust_gain(self, value):
        self.set_trace_gain(2**(value/10))

    def _reset_gain(self):
        self.set_trace_gain(1.)

    def set_envelope(self, enabled):
        """标出本帧每个显示列中非空信号的上下界。只改变波形显示，不累积历史峰值。"""
        if bool(enabled) == self._envelope:
            return
        self._envelope = bool(enabled)
        if self._popup:
            with QSignalBlocker(self._edge_toggle):
                self._edge_toggle.setChecked(self._envelope)
        self._plot.redraw()

    def envelope(self):
        """当前是否显示亮度和 RGB 各通道的瞬时峰值轮廓。"""
        return self._envelope

    def set_trace_gain(self, gain):
        """设置亮度和 RGB 示波迹线增益（1/8 至 8），保留原始计数和冻结状态。"""
        if not isfinite(gain) or not .125 <= gain <= 8:
            raise ValueError("波形增益超出范围")
        self._gain = float(gain)
        self._sync_gain()
        self._plot.redraw()

    def trace_gain(self):
        """当前示波迹线增益。"""
        return self._gain

    def _retranslate(self):
        self._sync_options()
        self._sync_modes(translate=True)
        self._status()

    def _select_single(self, index):
        if 0 <= index < len(self._keys)-1:
            self._choose(self._keys[index+1])

    def _change(self, index):
        if 0 <= index < self._tabs.count():
            self._choose(self._keys[index+int(self._single)])

    def _choose(self, mode):
        self.set_mode("rgb_overlay" if mode == "rgb" and self._overlay_rgb else mode, target=self._target)

    def set_mode(self, mode, *, target=.75):
        """选择 dual、luma、rgb 并排、rgb_overlay 叠加、vector 或 histogram。"""
        if mode not in (*self._keys, "rgb_overlay") or not isfinite(target) or not 0 < target <= 1:
            raise ValueError("分析模式或色靶幅度无效")
        if mode in ("rgb", "rgb_overlay"):
            self._overlay_rgb = mode == "rgb_overlay"
            mode = "rgb"
            if self._popup:
                self._rgb_switch.set_current(int(self._overlay_rgb), animate=False, emit=False)
        index = self._keys.index(mode)
        self._target, self._mode = target, self._modes[index]
        self._sync_selection()
        self._plot.plots.clear()
        self._plot._probe(None)
        self._plot.redraw()

    def set_sample(self, key, pixel, luma, *, rgb=None, chroma=None):
        """标出宿主取样的源像素与整数码值。只接受当前分析帧，不从画面猜测色彩转换。"""
        if (not self._frame or key != self._frame.key or key != self._key or self._paused
                or self._hold.isChecked() or not self.isVisible()):
            return False
        try:
            x, y = map(index, pixel)
            luma = index(luma)
            rgb = () if rgb is None else tuple(map(index, rgb))
            chroma = () if chroma is None else tuple(map(index, chroma))
        except (TypeError, ValueError) as exc:
            raise ValueError("需要源像素位置与整数码值") from exc
        n = 2**key.signal_range.bits
        if (len(rgb) not in (0, 3) or len(chroma) not in (0, 2)
                or not all(0 <= code < n for code in (luma, *rgb, *chroma))):
            raise ValueError("取样通道或码值超出范围")
        left, top, width, height = key.region
        if not (left <= x < left+width and top <= y < top+height):
            self.clear_sample()
            return False
        sample = (key, (x, y), luma, rgb, chroma)
        if sample != self._sample:
            self._sample = sample
            self._status()
            self._plot.redraw()
        return True

    def clear_sample(self):
        """移除宿主取样标记，保留分析结果和冻结状态。"""
        if self._sample:
            self._sample = None
            self._status()
            self._plot.redraw()

    def set_target(self, key):
        """更新目标，不更改结果自带的帧编号。隐藏和冻结时只保留最后一个请求。"""
        if key is not None and not isinstance(key, AnalysisKey):
            raise TypeError("需要 AnalysisKey")
        if key == self._key:
            return False
        self._cancel()
        self._key = key
        self.clear_sample()
        if key is None:
            self._frame = None
            self._plot.invalidate()
        else:
            self._version = max(self._version, key.region_version)
            if self._frame and not self._hold.isChecked() and self._frame.key.identity[:3] != key.identity[:3]:
                self._frame = None
                self._plot.invalidate()
        self._status()
        self._overlay()
        self._request()
        return True

    def analysis_key(self):
        return self._key

    def scope_frame(self):
        return self._frame

    def set_scope_frame(self, frame):
        """回填由宿主生成的统计，取代同版本尚未提交的原始平面。"""
        if not isinstance(frame, ScopeFrame):
            raise TypeError("需要 ScopeFrame")
        if self._hold.isChecked() or (self._key is not None and self._key != frame.key):
            return False
        self._cancel()
        return self._accept(frame, "host")

    def _accept(self, frame, path, reason=""):
        self._sample = None
        self._frame = frame
        self._key = frame.key
        self._version = max(self._version, frame.key.region_version)
        self._queued = False
        self._stats.update(path=path, reason=reason)
        self._stats[path] += 1
        self._plot.invalidate()
        self._status()
        self.scope_frame_changed.emit(frame)
        return True

    def set_planes(self, key, luma, *, cb=None, cr=None, rgb=None, columns=448, bins=256):
        """按当前请求接收整幅整数平面。返回是否接收，统计就绪后发出 scope_frame_changed。"""
        if not isinstance(key, AnalysisKey):
            raise TypeError("需要 AnalysisKey")
        if key != self._key or self._hold.isChecked() or self._paused or not self.isVisible():
            return False
        samples = _Samples.select(key, luma, cb=cb, cr=cr, rgb=rgb, columns=columns, bins=bins)
        canvas = self._plot._canvas
        job = _Job.prepare(samples) if canvas else None
        self._cancel()
        if job is None:
            return self._accept(samples.counts(), "cpu", "capacity" if canvas else "raster")
        self._queued = False
        self._pending = job
        self._plot.redraw()
        return True

    def analysis_stats(self):
        """实际接收的统计来源、回退原因、排队状态与设备分配次数。"""
        canvas = self._plot._canvas
        return dict(self._stats, pending=self._pending is not None,
                    allocations=canvas.compute.allocations if canvas else 0)

    def _cancel(self):
        if self._pending is not None:
            self._stats["cancelled"] += 1
            self._ready = self._pending = None
            self._delivery.stop()
            self._queued = self._key is not None

    def _defer(self, frame, reason):
        # 交给宿主时 Qt 已结束绘制，槽中可安全更新布局或切换素材。
        self._ready = (frame, reason)
        self._delivery.start(0)

    def _raster(self):
        if self._pending is not None and self._ready is None:
            self._defer(None, "raster")

    def _deliver(self):
        if self._pending is None or self._ready is None:
            return
        frame, reason = self._ready
        samples = self._pending.samples
        self._pending = self._ready = None
        if frame is not None:
            self._accept(frame, "compute")
        else:
            self._accept(samples.counts(), "cpu", reason)

    def _request(self):
        self._queued = self._key is not None
        if self._queued and not self._hold.isChecked() and not self._paused and self.isVisible():
            self._queued = False
            self.analysis_requested.emit(self._key)

    def showEvent(self, event):
        super().showEvent(event)
        if self._queued:
            self._request()

    def hideEvent(self, event):
        if self._popup:
            self._popup.hide()
        self._cancel()
        self._drag = None
        self.clear_sample()
        self._plot._probe(None)
        self._plot.images.clear()
        self._overlay()
        super().hideEvent(event)

    def on_ui_deactivated(self):
        self._cancel()
        self._paused = True
        self.clear_sample()
        self._plot._probe(None)
        self._drag = None
        self._overlay()

    def on_ui_activated(self):
        self._paused = False
        if self._queued:
            self._request()

    def resizeEvent(self, event):
        self._sync_modes()
        super().resizeEvent(event)

    def set_hold(self, held):
        if bool(held) != self._hold.isChecked():
            self._hold.setChecked(bool(held))
            self._sync_hold()

    def _freeze(self, held):
        self._sync_hold()
        self.hold_changed.emit(held)

    def _sync_hold(self):
        self.clear_sample()
        if self._hold.isChecked():
            self._cancel()
        else:
            self._request()
        self._drag = None
        self._status()
        self._overlay()
        if self._hold.isChecked() and self._frame:
            _announce(self, tr(self, "media.scopeHeldFrame", id=self._frame.key.frame_id))

    def _range(self, full):
        self._plot.plots.clear()
        self._plot._probe(None)
        if full and self._frame and self._frame.clipped:
            self._request()
        self._plot.redraw()

    def _waiting(self):
        return tr(self, "media.scopeWait", frame=self._key.frame_id) if self._key else tr(self, "media.scopeNone")

    def _status(self):
        f = self._frame
        self._original.setVisible(not self._compact and bool(f and (f.proxy_size or f.key.step > 1)))
        enabled = bool(self._key and not self._hold.isChecked())
        self._region.setEnabled(enabled)
        self._reset.setEnabled(enabled and self._key.region != (0, 0, *self._key.size))
        if not f:
            self._info.setText(self._waiting())
            self._info.setToolTip("")
            self._info.setAccessibleDescription("")
            return
        k = f.key
        r = k.signal_range
        if self._sample:
            _, (x, y), luma, rgb, chroma = self._sample
            parts = [f"({x}, {y})", f"Y′ {luma}"]
            if r.black is not None:
                parts.append(f"{r.ire(luma):.1f} IRE")
            if rgb:
                parts.append(f"RGB {rgb}")
            if chroma and not self._compact:
                parts.append(f"Cb {chroma[0]}  Cr {chroma[1]}")
            label = "  ·  ".join(parts)
            self._info.setText(label)
            self._info.setToolTip(label)
            self._info.setAccessibleDescription(label)
            return
        parts = [tr(self, "media.scopeFrame", id=k.frame_id), f"{k.region}", f"{r.bits} bit",
                 r.space, r.transfer, tr(self, "media.scopeCount", count=f.count)]
        if k.grade_version or k.color_version or k.draft_id:
            parts.append(tr(self, "media.gradeVersion", version=k.grade_version))
        if k.draft_id:
            parts.append(tr(self, "media.scopeDraft", number=k.draft_version))
        if k.bypass:
            parts.append(tr(self, "media.gradeBypass"))
        if r.black is None:
            parts.append(tr(self, "media.scopeRaw"))
        if f.proxy_size:
            parts.append(tr(self, "media.scopeProxy", w=f.proxy_size[0], h=f.proxy_size[1]))
        if k.step > 1:
            parts.append(tr(self, "media.scopeStep", n=k.step))
        outside = f.outside
        if f.clipped:
            parts.append(tr(self, "media.scopeClipped"))
        elif outside and any(outside):
            parts.append(tr(self, "media.scopeEdge", low=outside[0], high=outside[1]))
        brief = [parts[0], *parts[6:]]
        if self._hold.isChecked():
            parts.insert(0, tr(self, "media.scopeHold"))
            brief.insert(0, parts[0])
        elif self._key and self._key != k:
            lag = self._key.frame_id-k.frame_id
            parts.insert(0, tr(self, "media.scopeOld", lag=lag) if lag else tr(self, "media.gradeStale"))
            brief.insert(0, parts[0])
        status = "  ·  ".join(filter(None, parts))
        self._info.setText("  ·  ".join(brief) if self._compact else status)
        self._info.setAccessibleDescription(status)
        self._info.setToolTip(status)

    def _request_original(self):
        if self._key:
            self.original_requested.emit(replace(self._key, step=1))

    def _clear(self):
        self._region.setChecked(False)
        self.set_region(None, notify=True)

    def set_region(self, rect, *, notify=False):
        if not self._key or self._hold.isChecked():
            return False
        area = scope_region(rect, self._key.size)
        if area[3] == 1 and area[2] == self._key.size[0]:
            # 单行定位由检视器取点驱动，不能继续拦截点击作为框选。
            self._region.setChecked(False)
            self._drag = None
        if area == self._key.region:
            return False
        self._version += 1
        key = replace(self._key, region=area, region_version=self._version)
        self.set_target(key)
        if notify:
            self.region_requested.emit(key)
        return True

    def attach(self, viewer):
        """绑定检视器的区域手势，传 None 解绑。数据与版本仍由宿主回填。"""
        if self._viewer and isValid(self._viewer):
            self._viewer.viewport().removeEventFilter(self)
            self._viewer.remove_layer(self._paint_region)
            self.destroyed.disconnect(self._cleanup)
            self._viewer.destroyed.disconnect(self._on_detach)
        self._viewer = viewer
        self.clear_sample()
        self._drag = None
        self._region.setVisible(viewer is not None and not self._compact)
        if viewer is not None:
            viewer.viewport().installEventFilter(self)
            viewer.add_layer(self._paint_region)
            viewer.destroyed.connect(self._on_detach)
            layer = self._paint_region
            def cleanup():
                if isValid(viewer) and isValid(viewer.viewport()):
                    viewer.remove_layer(layer)
            self._cleanup = self.destroyed.connect(cleanup)

    def _on_detach(self):
        self.destroyed.disconnect(self._cleanup)
        self._viewer = self._drag = None
        self.clear_sample()
        self._region.hide()

    def _overlay(self):
        if self._viewer and isValid(self._viewer):
            self._viewer.viewport().update()

    def _paint_region(self, painter, mapping):
        if (not self._key or not self.isVisible() or self._paused
                or self._key.identity != mapping.frame.identity):
            return
        probe = self._plot.probe
        if (probe and "columns" in probe and probe["key"] == self._key
                and self._frame and self._frame.key == self._key and not self._drag):
            start, end = probe["columns"]
            _, top, _, height = self._key.region
            band = QPainterPath()
            band.addRect(QRectF(start, top, end-start, height))
            band = mapping.forward.map(band)
            painter.fillPath(band, ink("warning", .25))
            painter.setPen(QPen(ink("media.scope.field", .85), 3))
            painter.drawPath(band)
            painter.setPen(QPen(ink("warning"), 1))
            painter.drawPath(band)
        region = self._drag[2] if self._drag else self._key.region
        if not region or region == (0, 0, *self._key.size):
            return
        path = QPainterPath()
        x, y, w, h = region
        if h == 1:
            path.moveTo(x, y+.5)
            path.lineTo(x+w, y+.5)
            path = mapping.forward.map(path)
            painter.setPen(QPen(ink("media.scope.field", .8), 3))
            painter.drawPath(path)
            painter.setPen(QPen(ink("media.scope.luma"), 1))
            painter.drawPath(path)
            return
        path.addRect(QRectF(*region))
        painter.setPen(QPen(ink("primary"), 2, Qt.DashLine))
        painter.setBrush(ink("primary", .14))
        painter.drawPath(mapping.forward.map(path))

    def eventFilter(self, obj, event):
        if (not self._viewer or not self._region.isChecked() or not self._region.isEnabled()
                or not self.isVisible() or self._paused):
            return False
        v = self._viewer
        typ = event.type()
        if typ in (QEvent.Hide, QEvent.FocusOut, QEvent.WindowDeactivate, QEvent.UngrabMouse):
            self._drag = None
            self._overlay()
            return False
        if typ == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if v.tool != "pick" or not v._ready() or self._key.identity != v.displayed_frame.identity:
                return False
            hit = v.map_to_source(event.position())
            if hit:
                self.clear_sample()
                self._drag = (hit.pixel, v._shown, None)
                return True
        if self._drag and typ in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            (x, y), m, _ = self._drag
            if m is not v._shown:
                self._drag = None
                self._overlay()
                return True
            a, b = m.source_at(*event.position().toTuple())
            try:
                region = scope_region((x, y, round(a)-x, round(b)-y), self._key.size)
            except ValueError:
                region = None
            self._drag = (x, y), m, region
            if region:
                self._info.setText(tr(self, "media.scopeROI")+f"  {region}")
            if typ == QEvent.MouseButtonRelease:
                self._drag = None
                if region:
                    self.set_region(region, notify=True)
                self._status()
            self._overlay()
            return True
        return False
