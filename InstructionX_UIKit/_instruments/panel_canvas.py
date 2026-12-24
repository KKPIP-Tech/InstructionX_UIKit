# -*- coding: utf-8 -*-
"""多表共用的单帧绘制目标。只处理仪表用到的几何原语和单行标签。"""

from math import radians

from PySide6.QtCanvasPainter import QCanvasPainter as Canvas, QCanvasPainterWidget
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPainterPathStroker, QPen

from shiboken6 import isValid

from .._canvas_labels import window_labels
from .drawing import ink
from .viewport import SurfaceUpdate


class _DialPainter:
    """沿用原表位、字号、角度和命中区域。连续同色线段在改变状态前统一描边。"""

    _instrument_canvas = True

    def __init__(self, viewport, ctx):
        self._device = viewport
        self.ctx = ctx
        self.stack = []
        self.pen = self.brush = self.font = self.mask = self.clip = None
        self.lines = False
        ctx.setLineCap(Canvas.LineCap.Round)
        ctx.setLineJoin(Canvas.LineJoin.Round)
        ctx.setRenderHint(Canvas.RenderHint.Antialiasing)
        ctx.setTextWrapMode(Canvas.WrapMode.NoWrap)
        self.cache = window_labels(viewport, ctx)

    def device(self):
        return self._device

    def save(self):
        self.flush()
        self.stack.append((self.pen, self.brush, self.font, self.mask, self.clip))
        self.mask = None
        self.ctx.save()

    def restore(self):
        self.flush()
        self.ctx.restore()
        mask, clip = self.mask, self.clip
        self.pen, self.brush, self.font, self.mask, self.clip = self.stack.pop()
        # 设备上的裁剪区域可能保留到下一次描边，须恢复外层的局部坐标和可画范围。
        if self.clip != clip:
            self.ctx.resetClipping()
            if self.clip is not None:
                self.ctx.setClipRect(self.clip)
        if mask is not None:
            # 姿态面的底色单一，恢复后沿真实路径抠出圆形或圆角，保留旋转裁剪边缘。
            p = self.ctx
            p.beginPath()
            p.rect(mask.boundingRect().adjusted(-1, -1, 1, 1))
            p.beginHoleSubPath()
            p.addPath(mask)
            p.beginSolidSubPath()
            p.save()
            try:
                p.setGlobalAlpha(1.)
                p.setFillStyle(ink("bg.base"))
                p.fill()
            finally:
                p.restore()

    def setClipPath(self, path, mode):
        self.mask = path
        self.setClipRect(path.boundingRect(), mode)

    def setClipRect(self, box, mode):
        self.flush()
        self.clip = box if self.clip is None else self.clip.intersected(box)
        self.ctx.setClipRect(self.clip)

    def translate(self, *args):
        self.flush()
        self.ctx.translate(*args)
        self.clip = None

    def rotate(self, angle):
        self.flush()
        self.ctx.rotate(radians(angle))

    def setPen(self, value):
        self.flush()
        self.pen = value if isinstance(value, (QColor, QPen)) else None

    def setBrush(self, value):
        self.brush = value if isinstance(value, QColor) else None

    def setFont(self, value):
        self.font = value

    def drawText(self, box, flags, text):
        if not text:
            return
        self.flush()
        align = (Canvas.TextAlign.Center if flags & Qt.AlignHCenter.value else
                 Canvas.TextAlign.Right if flags & Qt.AlignRight.value else Canvas.TextAlign.Left)
        base = Canvas.TextBaseline.Middle
        # 数字和拉丁单位走画布原生字形。中文等复杂文字保留窗口级的整行字形缓存。
        if not text.isascii() and self.cache.draw(text, box, self.font, self.pen, align, base):
            return
        p = self.ctx
        p.setFont(self.font)
        p.setFillStyle(self.pen)
        p.setTextAlign(align)
        p.setTextBaseline(base)
        p.fillText(text, box)

    def _stroke(self):
        pen = self.pen
        if pen is not None:
            self.ctx.setStrokeStyle(pen.color())
            self.ctx.setLineWidth(pen.widthF())
            self.ctx.stroke()

    def flush(self):
        if self.lines:
            self._stroke()
            self.lines = False

    def drawPoint(self, point):
        self.flush()
        radius = self.pen.widthF()*.5
        self.ctx.beginPath()
        self.ctx.ellipse(point, radius, radius)
        self.ctx.setFillStyle(self.pen.color())
        self.ctx.fill()

    def drawLine(self, a, b):
        if self.pen is not None and self.pen.style() == Qt.DashLine:
            self.flush()
            line = QPainterPath(a)
            line.lineTo(b)
            self._dashed(line)
            return
        if not self.lines:
            self.ctx.beginPath()
            self.lines = True
        self.ctx.moveTo(a)
        self.ctx.lineTo(b)

    def _dashed(self, path):
        # 让 Qt 按原始画笔的线宽、端帽和虚线间距生成轮廓，避免虚线变成实线。
        self.ctx.beginPath()
        self.ctx.addPath(QPainterPathStroker(self.pen).createStroke(path))
        self.ctx.setFillStyle(self.pen.color())
        self.ctx.fill()

    def fillRect(self, box, color):
        self.flush()
        self.ctx.setFillStyle(color)
        self.ctx.fillRect(box)

    def _paint(self, shape, *args):
        self.flush()
        self.ctx.beginPath()
        shape(*args)
        if self.brush is not None:
            self.ctx.setFillStyle(self.brush)
            self.ctx.fill()
        self._stroke()

    def drawEllipse(self, rect):
        self._paint(self.ctx.ellipse, rect)

    def drawRect(self, rect):
        if self.pen is not None and self.pen.style() == Qt.DashLine:
            self.flush()
            path = QPainterPath()
            path.addRect(rect)
            self._dashed(path)
        else:
            self._paint(self.ctx.rect, rect)

    def drawRoundedRect(self, rect, x, y):
        self._paint(self.ctx.roundRect, rect, x)

    def _path(self, points):
        it = iter(points)
        self.ctx.moveTo(next(it))
        for pt in it:
            self.ctx.lineTo(pt)

    def _polygon(self, points):
        self._path(points)
        self.ctx.closePath()

    def drawPolygon(self, points):
        self._paint(self._polygon, points)

    def drawPolyline(self, points):
        self.flush()
        self.ctx.beginPath()
        self._path(points)
        self._stroke()

    def setRenderHints(self, hints):
        self.ctx.setRenderHint(Canvas.RenderHint.Antialiasing, bool(hints & QPainter.Antialiasing))

    def setOpacity(self, value):
        self.flush()
        self.ctx.setGlobalAlpha(value)


class PanelSurface(QCanvasPainterWidget):
    """整组共用一个设备表面，所有输入和无障碍对象仍属原生子表。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._failed = False
        self._sync = SurfaceUpdate(self) if parent._surface_below else None
        self.painted_frame = None
        self.renderFailed.connect(self._fail)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setSharedPainter(True)
        self.setFillColor(ink("bg.base"))
        self.hide()

    def graphicsResourcesInvalidated(self):
        super().graphicsResourcesInvalidated()
        self.painted_frame = None
        if self._sync is not None:
            self._sync.painted = self._sync.pending = None
            self._sync.submitted = False

    def showEvent(self, event):
        super().showEvent(event)
        if self._sync is not None:
            self._sync.attach()

    def hideEvent(self, event):
        if (sync := getattr(self, "_sync", None)) is not None and isValid(sync):
            sync.detach()
        self.painted_frame = None
        super().hideEvent(event)

    def schedule(self):
        """合并同一次发布引起的各子表更新。扩展图层仍由完整软件路径处理。"""
        panel = self.parentWidget()
        enabled = (not self._failed and not panel._compact() and not panel._layers
                   and not any(child._layers for child in panel._surface_parts()))
        if enabled == self.isHidden():
            if enabled:
                self.setGeometry(panel.rect())
                if panel._surface_below:
                    self.lower()
                else:
                    self.raise_()
            self.setVisible(enabled)
        if enabled:
            color = ink("bg.base")
            if color != self.fillColor():
                self.setFillColor(color)
            if self._sync is not None:
                self._sync.request()
            else:
                self.update()
        return enabled

    def _fail(self, reason=None):
        if not self._failed:
            self._failed = True
            self.failed.emit(str(reason or "仪表设备不可用"))

    def paint(self, ctx):
        if self._failed:
            return
        owner = self.parentWidget()
        self.painted_frame = None
        ctx.save()
        p = None
        try:
            p = _DialPainter(self, ctx)
            # 设备已经按填充色清屏。切换主题的第一帧也要立即使用新的底色。
            background = ink("bg.base")
            if self.fillColor() != background:
                p.fillRect(QRectF(owner.rect()), background)
            owner._paint_foreground(p, None)
            for part in owner._surface_parts():
                if part.isVisible():
                    p.save()
                    p.translate(part.x(), part.y())
                    part._paint_foreground(p, None)
                    p.restore()
            p.flush()
            self.painted_frame = owner.frame()
            if self._sync is not None:
                self._sync.painted = self.size(), self.devicePixelRatioF()
        except Exception as error:
            self._fail(error)
        finally:
            if p is not None:
                for _ in p.stack:
                    ctx.restore()
            ctx.restore()
