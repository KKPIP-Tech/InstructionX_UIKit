# -*- coding: utf-8 -*-
"""范围、直方图、灰阶、数值和预设共用一份显示窗。"""

from math import ceil, isfinite

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from ..components import Button, CheckBox, DoubleSpinBox, SegmentedControl, Slider
from ._panel import Panel, caption, layout
from ._render.pixels import plane_window
from ._render.view import ink, label, pen
from ._wave_scene import line
from .models import readonly


class _Presets(SegmentedControl):
    """预设按钮与图例等宽，保留原生焦点与指示块。"""

    def _item_rects(self):
        rects = super()._item_rects()
        if rects:
            x = rects[0].left()
            span = max(1., (self.width()-2*x)/len(rects))
            for i, rect in enumerate(rects):
                rect.setX(x+span*i)
                rect.setWidth(span)
        return rects

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._realign_thumb()


class _Distribution(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.setFocusPolicy(Qt.StrongFocus)
        self._held = None
        self._invalidate()
        self._part = 1
        self.setMinimumHeight(102)
        self.setCursor(Qt.SizeHorCursor)

    def _invalidate(self):
        self._bar_key = self._bar_cache = None

    @staticmethod
    def _columns(p, bars, rect, color):
        base = rect.bottom()
        span = rect.width()/len(bars)
        width = max(.7, span-.65)
        data = [QRectF(rect.x()+i*span, base-height, width, height)
                for i, height in enumerate(rect.height()*bars*.94) if height > 0.]
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRects(data)
        p.restore()

    def _bars(self, p, bars, rect):
        """只缓存直方图列。保持物理像素和子像素偏移，拖动时仍逐次绘制窗口和手柄。"""
        color = ink("medical.check", .42)
        transform = p.deviceTransform()
        dpr = p.device().devicePixelRatioF()
        if (not transform.isAffine() or transform.m11() != dpr or transform.m22() != dpr
                or transform.m12() or transform.m21() or p.opacity() != 1.
                or p.compositionMode() != QPainter.CompositionMode_SourceOver):
            return self._columns(p, bars, rect, color)
        dx, dy = transform.dx() % 1, transform.dy() % 1
        w, h = ceil(self.width()*dpr+dx), ceil(self.height()*dpr+dy)
        key = self.size(), dpr, dx, dy, color.rgba(), p.renderHints()
        if key != self._bar_key:
            self._invalidate()
            if w*h > 4 << 20:
                return self._columns(p, bars, rect, color)
            cache = QPixmap(w, h)
            if cache.isNull():
                return self._columns(p, bars, rect, color)
            cache.setDevicePixelRatio(dpr)
            cache.fill(Qt.transparent)
            with QPainter(cache) as painter:
                painter.setRenderHints(p.renderHints())
                painter.translate(dx/dpr, dy/dpr)
                self._columns(painter, bars, rect, color)
            self._bar_key, self._bar_cache = key, cache
        p.drawPixmap(QPointF(-dx/dpr, -dy/dpr), self._bar_cache)

    def _region(self):
        return QRectF(12, 8, max(1, self.width()-24), max(1, self.height()-55))

    def _x(self, value):
        r = self._region()
        a, b = self.parent()._domain
        return r.left()+r.width()*max(0, min(1, (value-a)/(b-a)))

    def _positions(self):
        p = self.parent()
        c, w = plane_window(*p._window)
        return (c-w/2, c, c+w/2)

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            self._draw(p)
        finally:
            p.end()

    def _draw(self, p):
        editor = self.parent()
        r = self._region()
        if not editor._window:
            label(p, QRectF(self.rect()), editor._text("noHistogram"), "medical.muted")
            return
        a, b = editor._domain
        x0, xc, x1 = map(self._x, self._positions())
        base = r.bottom()
        p.fillRect(QRectF(x0, r.y(), x1-x0, r.height()), ink("primary", .06))
        p.setPen(pen("border", .8))
        for i in range(6):
            y = base-r.height()*i/5
            line(p, r.left(), y, r.right(), y)
        for i in range(11):
            x = r.left()+r.width()*i/10
            line(p, x, base, x, r.y())
        self._bars(p, editor._heights, r)
        p.setPen(pen("primary", 1.5))
        low, high = (r.top(), base) if editor._inverted else (base, r.top())
        c, w = plane_window(*editor._window)
        def y(value):
            ratio = max(0, min(1, (value-c)/w+.5)) if w else float(value > c)
            return low+(high-low)*ratio
        line(p, r.left(), y(a), x0, y(max(a, c-w/2)))
        line(p, x0, y(max(a, c-w/2)), x1, y(min(b, c+w/2)) if w else high)
        line(p, x1, y(min(b, c+w/2)) if w else high, r.right(), y(b))
        for x in (x0, x1):
            stroke = pen("primary", 1.)
            stroke.setStyle(Qt.DashLine)
            p.setPen(stroke)
            line(p, x, r.y(), x, base)
        for i, (x, cy) in enumerate(((x0, base), (xc, r.center().y()), (x1, base))):
            focused = self.hasFocus() and self._part == i
            p.setPen(pen("primary", 2 if focused else 1.5))
            p.setBrush(ink("primary" if focused else "bg.base"))
            p.drawEllipse(QRectF(x-5, cy-5, 10, 10))
        p.setBrush(Qt.NoBrush)
        gradient = QLinearGradient(r.x(), 0, r.right(), 0)
        for i, role in enumerate(("medical.image", "medical.paper")):
            gradient.setColorAt(1-i if editor._inverted else i, ink(role))
        p.fillRect(QRectF(r.x(), base+11, r.width(), 10), gradient)
        n = 4 if r.width() > 336 else 2
        for i in range(n+1):
            align = Qt.AlignLeft if i == 0 else Qt.AlignRight if i == n else Qt.AlignHCenter
            size = r.width()/n
            x = r.x()+r.width()*i/n - (0 if i == 0 else size if i == n else size*.5)
            label(p, QRectF(x, base+22, size, 22), f"{a+(b-a)*i/n:.5g}", "medical.muted",
                  "xs", align=align | Qt.AlignVCenter)

    def _change(self, value):
        editor = self.parent()
        if editor._read_only or not editor._window:
            return
        lo, hi = editor._domain
        value = max(lo, min(hi, value))
        left, _, right = self._positions()
        if self._part == 0:
            left = min(value, right)
        elif self._part == 2:
            right = max(value, left)
        else:
            editor.set_window(value+.5, editor._window[1])
            return
        editor.set_window((left+right+1)*.5, right-left+1)

    def mousePressEvent(self, event):
        if not self.parent()._window or self.parent()._read_only or event.button() != Qt.LeftButton:
            return
        r = self._region()
        pts = [QPointF(self._x(v), r.center().y() if i == 1 else r.bottom())
               for i, v in enumerate(self._positions())]
        self._part = min(range(3), key=lambda i: (pts[i]-event.position()).manhattanLength())
        if pts[0] == pts[2] and event.position().x() > pts[2].x() and self._part == 0:
            self._part = 2
        self._held = event.position()
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self._held is not None:
            r = self._region()
            lo, hi = self.parent()._domain
            self._change(lo+(hi-lo)*(event.position().x()-r.x())/r.width())

    def mouseReleaseEvent(self, event):
        self.mouseMoveEvent(event)
        self._held = None

    def keyPressEvent(self, event):
        if self.parent()._window and event.key() in (Qt.Key_Left, Qt.Key_Right):
            a, b = self.parent()._domain
            self._change(self._positions()[self._part]+(b-a)/512*(1 if event.key() == Qt.Key_Right else -1))
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            self._part = (self._part+(1 if event.key() == Qt.Key_Down else -1)) % 3
            self.update()
        else:
            super().keyPressEvent(event)


class WindowLevelEditor(Panel):
    """编辑校准后的显示域。只发出窗状态，不持有病历、诊断预设或可写像素。"""

    window_changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._window = self._defaults = self._domain = None
        self._custom, self._preset, self._inverted = {}, "original", False
        self._scope = caption(self._top, scale="sm", role="secondary")
        self._bar.addStretch()
        self._bar.addWidget(self._scope)
        self._modes = _Presets(parent=self)
        self._modes.currentChanged.connect(self._choose)
        self._body.addWidget(self._modes)
        legend = QWidget(self)
        bar = layout(legend, True)
        self._distribution = caption(legend, scale="sm", weight="semibold")
        self._range = caption(legend, scale="sm", role="secondary")
        bar.addWidget(self._distribution)
        bar.addStretch()
        bar.addWidget(self._range)
        self._body.addWidget(legend)
        self._hist = _Distribution(self)
        self._body.addWidget(self._hist, 1)
        self._sliders, self._fields, self._terms = [], [], []
        for _ in range(2):
            group = QWidget(self)
            row = layout(group, True, gap="layout.card.gap")
            term = caption(group, scale="sm", weight="semibold")
            slider = Slider(maximum=8192, parent=group)
            slider.set_tip_enabled(False)
            field = DoubleSpinBox(decimals=3, parent=group)
            field.setKeyboardTracking(False)
            field.setMinimumWidth(96)
            row.addWidget(term)
            row.addWidget(slider, 1)
            row.addWidget(field)
            self._terms.append(term)
            self._sliders.append(slider)
            self._fields.append(field)
            self._body.addWidget(group)
            slider.valueChanged.connect(self._slide)
            field.valueChanged.connect(self._edit)
        footer = QWidget(self)
        bar = layout(footer, True)
        self._reverse = CheckBox(parent=footer)
        self._reset = Button(parent=footer)
        bar.addWidget(self._reverse)
        bar.addStretch()
        bar.addWidget(self._reset)
        self._reverse.toggled.connect(self.set_inverted)
        self._reset.clicked.connect(self.reset)
        self._body.addWidget(footer)
        self._translate()

    def sizeHint(self):
        return QSize(492, 506)

    def _translate(self):
        self._title.setText(self._text("imageWindow"))
        self._distribution.setText(self._text("imageHist"))
        self._keys = ("original", "full", *self._custom, "custom")
        self._modes.set_items([self._text("original"), self._text("originalRange"),
                               *[v[0] for v in self._custom.values()], self._text("manualRange")],
                              emit=False)
        self._reset.setText(self._text("resetImage"))
        self._reverse.setText(self._text("invert"))
        for k, term, slider, field in zip(("imageWidth", "imageLevel"), self._terms,
                                           self._sliders, self._fields):
            term.setText(self._text(k))
            slider.setAccessibleName(term.text())
            field.setAccessibleName(term.text())
        self._hist.setAccessibleName(self._distribution.text())
        self._sync()

    def set_histogram(self, counts, domain, *, window=None, presets=None, scope="", unit=""):
        """传入等宽分箱及对应值域。预设映射的值为显示名、中心、宽度。"""
        values = readonly(counts, ndim=1, dtype=float)
        a, b = map(float, domain)
        if (not 0 < len(values) <= 65536 or not np.isfinite(values).all() or
                np.min(values) < 0 or not np.max(values) or not isfinite(b-a) or a >= b):
            raise ValueError("window.domain")
        original = tuple(window) if window is not None else ((a+b+1)*.5, b-a+1)
        plane_window(*original)
        custom = {}
        for k, (title, center, width) in (presets or {}).items():
            if not k or k in ("original", "full", "custom"):
                raise ValueError("window.preset")
            plane_window(center, width)
            custom[k] = (str(title), center, width)
        self._hist._held = None
        self._hist._invalidate()
        self._domain = a, b
        self._unit = str(unit)
        self._scope.setText(str(scope))
        self._counts = values
        if len(values) > 1024:
            values = np.add.reduceat(values, np.arange(1024)*len(values)//1024)
        self._heights = values/values.max()
        self._custom = custom
        self._defaults = self._window = original
        self._preset, self._inverted = "original", False
        self._translate()
        self.window_changed.emit(self.state())

    def set_document(self, frame, *, bins=256, presets=None, scope=""):
        """从只读灰阶帧建立有效值直方图。大数组宜在后台计算后调用 set_histogram。"""
        if frame is None:
            self.clear()
            return
        if not 2 <= bins <= 65536 or frame.pixels.ndim != 2:
            raise ValueError("window.frame")
        values = frame.pixels.astype(float)*frame.slope+frame.intercept
        valid = np.isfinite(values)
        if frame.valid is not None:
            valid &= frame.valid
        if not valid.any():
            self.clear()
            return
        values = values[valid]
        counts, limits = np.histogram(values, bins=bins)
        self.set_histogram(counts, (limits[0], limits[-1]), window=frame.window,
                           presets=presets, scope=scope, unit=frame.unit)

    def clear(self):
        """移除分布、预设和单位，并禁用编辑。"""
        self._hist._invalidate()
        self._window = self._domain = self._defaults = self._heights = self._counts = None
        self._custom = {}
        self._preset = "original"
        self._scope.clear()
        self._translate()
        self.window_changed.emit(None)

    def state(self):
        """返回独立状态，包含中心、宽度、预设、单位与输入范围。"""
        if not self._window:
            return None
        return dict(center=self._window[0], width=self._window[1], preset=self._preset,
                    invert=self._inverted, domain=self._domain, unit=self._unit)

    def set_window(self, center, width, *, invert=None):
        """更新显示窗，进入自定义状态。非法窗不改变已有参数。"""
        if self._domain is None:
            raise ValueError("window.empty")
        plane_window(center, width)
        self._window = float(center), float(width)
        self._preset = "custom"
        if invert is not None:
            self._inverted = bool(invert)
        self._sync()
        self.window_changed.emit(self.state())

    def set_inverted(self, enabled):
        """只改变显示灰阶极性。"""
        if self._inverted != bool(enabled):
            self._inverted = bool(enabled)
            self._sync()
            self.window_changed.emit(self.state())

    def set_preset(self, key):
        """切换 original、full、custom 或宿主预设键。"""
        if self._domain is None or key not in self._keys:
            raise ValueError("window.preset")
        if key == "original":
            self._window = self._defaults
        elif key == "full":
            a, b = self._domain
            self._window = (a+b+1)*.5, b-a+1
        elif key != "custom":
            self._window = self._custom[key][1:]
        self._preset = key
        self._sync()
        self.window_changed.emit(self.state())

    def reset(self):
        """恢复源窗及原始光度。"""
        if self._domain is not None:
            self._inverted = False
            self.set_preset("original")

    def _choose(self, index):
        if not self._read_only and 0 <= index < len(self._keys) and self._window:
            self.set_preset(self._keys[index])

    def _sync(self):
        enabled = bool(self._window) and not self._read_only
        for widget in (self._modes, self._reset, self._reverse, self._hist, *self._sliders, *self._fields):
            widget.setEnabled(enabled)
        self._hist.update()
        if not self._window:
            self._range.clear()
            self._hist._held = None
            for field, slider in zip(self._fields, self._sliders):
                with QSignalBlocker(field), QSignalBlocker(slider):
                    field.clear()
                    slider.setValue(0)
            with QSignalBlocker(self._reverse):
                self._reverse.setChecked(False)
            return
        a, b = self._domain
        center, width = self._window
        limit = b-a+1
        self._range.setText(self._text("imageDomain", low=f"{a:.6g}", high=f"{b:.6g}")+" "+self._unit)
        self._modes.set_current(self._keys.index(self._preset), animate=False, emit=False)
        with QSignalBlocker(self._reverse):
            self._reverse.setChecked(self._inverted)
        ranges = ((1., max(limit*2, width)), (min(a, center), max(b+1, center)))
        for i, (low, high) in enumerate(ranges):
            v = (width, center)[i]
            field, slider = self._fields[i], self._sliders[i]
            with QSignalBlocker(field), QSignalBlocker(slider):
                field.setRange(low, high)
                field.setValue(v)
                field.lineEdit().setText(field.textFromValue(field.value()))
                slider.setValue(round((v-low)/(high-low)*slider.maximum()))

    def _slide(self, value):
        if self._window and not self._read_only:
            i = self._sliders.index(self.sender())
            field = self._fields[i]
            v = field.minimum()+(field.maximum()-field.minimum())*value/self.sender().maximum()
            self._change(i, v)

    def _edit(self, value):
        if self._window and not self._read_only:
            self._change(self._fields.index(self.sender()), value)

    def _change(self, i, value):
        center, width = self._window
        self.set_window(value if i else center, width if i else value)
