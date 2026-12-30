# -*- coding: utf-8 -*-
"""媒体可视区共用的图元。默认交给 Qt Canvas，离屏和设备故障复用同一套布局。"""

from collections import OrderedDict
from contextlib import contextmanager
from weakref import ref

from PySide6.QtCanvasPainter import QCanvasPainter as Canvas, QCanvasPainterWidget
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

from .._canvas_labels import window_labels
from ._composition import MediaComposition
from ..theme import T, ThemeManager


def ink(token, alpha=None):
    """宿主颜色可传 QColor，内部颜色名称均从当前主题读取。"""
    color = QColor(token if isinstance(token, QColor) else T("color." + token))
    if alpha is not None:
        color.setAlphaF(float(alpha))
    return color


class Painter:
    """逻辑像素几何。文字会按实际可用宽度省略，保证字号和交互坐标一致。"""

    def __init__(self, view, painter, canvas=None):
        self.p = painter
        self.gpu = canvas is not None
        self.view, self.canvas = view, canvas
        self._fonts = {}
        self._clip = None
        if self.gpu:
            painter.setAntialias(1.)
            painter.setLineJoin(Canvas.LineJoin.Round)
            painter.setTextWrapMode(Canvas.WrapMode.NoWrap)
            self.cache = window_labels(canvas, painter)
        else:
            painter.setRenderHint(QPainter.Antialiasing)

    @contextmanager
    def clip(self, area):
        previous = self._clip
        self._clip = area if previous is None else previous.intersected(area)
        self.p.setClipRect(self._clip)
        try:
            yield
        finally:
            self._clip = previous
            if previous is not None:
                self.p.setClipRect(previous)
            elif self.gpu:
                self.p.resetClipping()
            else:
                self.p.setClipping(False)

    def box(self, r, color, radius=0, *, border=None, width=1):
        if r.isEmpty():
            return
        p = self.p
        if self.gpu:
            if color is not None and not radius and border is None:
                p.setFillStyle(ink(color))
                p.fillRect(r)
                return
            p.beginPath()
            if radius:
                p.roundRect(r, min(radius, r.width()*.5, r.height()*.5))
            else:
                p.rect(r)
            self._finish(color, border, width)
        else:
            self._brush(color, border, width)
            p.drawRoundedRect(r, radius, radius)

    def dot(self, x, y, radius, color, *, border=None, width=1):
        if self.gpu:
            self.p.beginPath()
            self.p.ellipse(float(x), float(y), radius, radius)
            self._finish(color, border, width)
        else:
            self._brush(color, border, width)
            self.p.drawEllipse(QPointF(x, y), radius, radius)

    def _finish(self, color, stroke, width):
        if color is not None:
            self.p.setFillStyle(ink(color))
            self.p.fill()
        if stroke is not None:
            self.p.setStrokeStyle(ink(stroke))
            self.p.setLineWidth(width)
            self.p.stroke()

    def _brush(self, color, stroke, width):
        self.p.setBrush(ink(color) if color is not None else Qt.NoBrush)
        self.p.setPen(QPen(ink(stroke), width) if stroke is not None else Qt.NoPen)

    def line(self, x1, y1, x2, y2, color="border", width=1):
        self.lines(((x1, y1, x2, y2),), color, width)

    def lines(self, lines, color, width=1):
        if self.gpu:
            p = self.p
            p.beginPath()
            for x1, y1, x2, y2 in lines:
                p.moveTo(x1, y1)
                p.lineTo(x2, y2)
            self._finish(None, color, width)
        else:
            self._brush(None, color, width)
            self.p.drawLines([QLineF(*line) for line in lines])

    def path(self, path, color=None, *, border=None, width=1):
        if self.gpu:
            self.p.beginPath()
            self.p.addPath(path)
            self._finish(color, border, width)
        else:
            self._brush(color, border, width)
            self.p.drawPath(path)

    def polygon(self, points, color=None, *, border=None, width=1, closed=True):
        if len(points) < 2:
            return
        if self.gpu:
            p = self.p
            p.beginPath()
            p.moveTo(*points[0])
            for x, y in points[1:]:
                p.lineTo(x, y)
            if closed:
                p.closePath()
            self._finish(color, border, width)
        else:
            self._brush(color, border, width)
            polygon = QPolygonF([QPointF(x, y) for x, y in points])
            if closed:
                self.p.drawPolygon(polygon)
            else:
                self.p.drawPolyline(polygon)

    def _font(self, scale, bold):
        k = scale, bold
        if k not in self._fonts:
            font = QFont(self.view.font())
            font.setPixelSize(int(T("font."+scale)))
            if bold:
                font.setWeight(QFont.DemiBold)
            self._fonts[k] = font, QFontMetricsF(font)
        return self._fonts[k]

    def text_width(self, text, scale="sm", bold=False):
        return self._font(scale, bold)[1].horizontalAdvance(str(text))

    def text(self, rect, text, color="text.primary", align="left", scale="sm", bold=False):
        if not text or rect.isEmpty():
            return
        font, metrics = self._font(scale, bold)
        text = metrics.elidedText(str(text), Qt.ElideRight, rect.width())
        if not text:
            return
        fg = ink(color)
        if self.gpu:
            side = {"left": Canvas.TextAlign.Left, "right": Canvas.TextAlign.Right,
                    "center": Canvas.TextAlign.Center}[align]
            base = Canvas.TextBaseline.Middle
            if self.cache.draw(text, rect, font, fg, side, base):
                return
            self.p.setTextAlign(side)
            self.p.setTextBaseline(base)
            self.p.setFillStyle(fg)
            self.p.setFont(font)
            self.p.fillText(text, rect)
        else:
            flags = {"left": Qt.AlignLeft, "right": Qt.AlignRight, "center": Qt.AlignHCenter}
            self.p.setPen(fg)
            self.p.setFont(font)
            self.p.drawText(rect, flags[align] | Qt.AlignVCenter | Qt.TextSingleLine, text)

    def static_layer(self):
        if self.gpu and self.canvas._layer_image is not None:
            self.p.drawImage(self.canvas._layer_image, QRectF(self.view.rect()))
        else:
            self.view._draw_static(self)

    def image(self, rect, image, source=None):
        if image is None or image.isNull() or rect.isEmpty():
            return
        if source is None:
            source = QRectF(image.rect())
        if self.gpu:
            self.p.drawImage(self.canvas.texture(self.p, image), source, rect)
        else:
            self.p.setRenderHint(QPainter.SmoothPixmapTransform)
            self.p.drawImage(rect, image, source)


class _Canvas(MediaComposition, QCanvasPainterWidget):
    """纹理归独立画笔所有。失效或窗口迁移时抛弃上一代句柄。"""

    fault = Signal(str)
    _own_label_cache = True
    _limit = 64 * 1024 * 1024

    def __init__(self, parent):
        super().__init__(parent)
        self._init_composition()
        self.layer_builds = 0
        self._reset()
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setSharedPainter(False)
        self.setFillColor(ink("bg.base"))
        self.renderFailed.connect(self._failed)
        # 析构时 Qt 不保证再调用 Python 的资源失效覆写。已关闭的视口可能仍被宿主持有。
        handle = ref(self)

        def forget():
            canvas = handle()
            if canvas is not None and hasattr(canvas, "_device"):
                canvas._reset()

        self.destroyed.connect(forget)

    def _reset(self):
        self._textures = OrderedDict()
        self._bytes = 0
        self._used = set()
        self._device = self._layer_image = self._layer = self._layer_key = self._geometry = None

    def graphicsResourcesInvalidated(self):
        self._composition.invalidate()
        self._reset()
        super().graphicsResourcesInvalidated()

    def _release_layer(self, ctx):
        if self._layer_image is not None:
            ctx.removeImage(self._layer_image)
        if self._layer is not None:
            ctx.destroyCanvas(self._layer)
        self._layer_image = self._layer = self._layer_key = self._geometry = None

    def prePaint(self, ctx):
        super().prePaint(ctx)
        try:
            if self._device != (ctx, self.rhi()):
                self._reset()
                self._device = (ctx, self.rhi())
            self._used.clear()
            self._prepare_layer(ctx)
        except Exception as exc:
            self._failed(exc)

    def _prepare_layer(self, ctx):
        """一张与目标物理像素相同的透明图层。失效后复用分配，尺寸变化及时释放。"""
        view = self.parentWidget()
        version = view._static_key()
        size = self.renderTarget().pixelSize()
        shape = size, self.devicePixelRatioF(), self.sampleCount(), self.size()
        if self._layer is not None and (version is None or shape != self._geometry):
            self._release_layer(ctx)
        if version is None or size.isEmpty() or self.size().isEmpty() or size.width()*size.height() > 4096*2304:
            return
        key = version, view._layer_revision, view.font()
        if key == self._layer_key:
            return
        if self._layer is None:
            layer = ctx.createCanvas(size, self.sampleCount())
            if layer.isNull():
                return
            layer.setFillColor(QColor(Qt.transparent))
            self._layer, self._geometry = layer, shape
        self.beginCanvasPainting(self._layer)
        try:
            ctx.save()
            try:
                ctx.scale(size.width()/self.width(), size.height()/self.height())
                view._draw_static(Painter(view, ctx, self))
            finally:
                ctx.restore()
        finally:
            self.endCanvasPainting()
        if self._layer_image is None:
            image = ctx.addImage(self._layer, Canvas.ImageFlag.Premultiplied)
            if image.isNull():
                self._release_layer(ctx)
                return
            self._layer_image = image
        self._layer_key = key
        self.layer_builds += 1

    def texture(self, ctx, image):
        key = image.cacheKey()
        if key not in self._textures:
            cost = image.width()*image.height()*4
            while self._textures and (len(self._textures) >= 512 or self._bytes+cost > self._limit):
                if next(iter(self._textures)) in self._used:
                    break
                _, (old, size) = self._textures.popitem(last=False)
                ctx.removeImage(old)
                self._bytes -= size
            if len(self._textures) >= 512 or self._bytes+cost > self._limit:
                raise BufferError("媒体纹理超出单视图预算")
            tex = ctx.addImage(image)
            if tex.isNull():
                raise RuntimeError("媒体图像上传失败")
            self._textures[key] = tex, cost
            self._bytes += cost
        self._textures.move_to_end(key)
        self._used.add(key)
        return self._textures[key][0]

    def _failed(self, reason=None):
        self.fault.emit(str(reason or "renderFailed"))

    def paint(self, ctx):
        owner = self.parentWidget()
        ctx.save()
        try:
            owner._draw(Painter(owner, ctx, self))
            self._composition.painted(self)
            owner._presented()
        except Exception as exc:
            self._failed(exc)
        finally:
            ctx.restore()


class Surface(QWidget):
    """绘制和命中共用 QWidget 本地坐标。Canvas 无焦点，鼠标事件由父视图直接接收。"""

    canvas_class = _Canvas
    drawn = Signal()
    backend_changed = Signal(str)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        if backend not in ("auto", "raster", "canvas"):
            raise ValueError("未知媒体绘图后端")
        platform = QApplication.platformName()
        self._reason = ("raster" if backend == "raster" else
                        platform if platform in ("offscreen", "minimal") else "")
        self._layer_revision = 0
        self._canvas = None if self._reason else self.canvas_class(self)
        self._frames = 0
        if self._canvas:
            self._canvas.fault.connect(self._fallback, Qt.QueuedConnection)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        ThemeManager.instance().theme_changed.connect(self.invalidate_layer)

    def _static_key(self):
        return None

    def invalidate_layer(self):
        self._layer_revision += 1
        self.redraw()

    def _fallback(self, reason):
        if self._canvas:
            device, self._canvas = self._canvas, None
            device.hide()
            device.deleteLater()
            self._reason = reason
            self.update()
            self.backend_changed.emit("raster")

    def render_stats(self):
        """绘制次数不代表屏幕实际呈现次数。"""
        return {"backend": "canvas" if self._canvas else "raster", "reason": self._reason,
                "draws": self._frames, "dpr": self.devicePixelRatioF(),
                "layer_builds": self._canvas.layer_builds if self._canvas else 0,
                "texture_bytes": self._canvas._bytes if self._canvas else 0,
                "layer_bytes": (self._canvas._geometry[0].width()*self._canvas._geometry[0].height()*4
                                if self._canvas and self._canvas._geometry else 0)}

    def _presented(self):
        self._frames += 1
        self.drawn.emit()

    def redraw(self):
        if self._canvas:
            color = ink("bg.base")
            if self._canvas.fillColor() != color:
                self._canvas.setFillColor(color)
                self._canvas.setAttribute(Qt.WA_OpaquePaintEvent, color.alpha() == 255)
            self._canvas.refresh_frame()
        else:
            self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._canvas:
            self._canvas.setGeometry(self.rect())

    def paintEvent(self, event):
        if self._canvas:
            return
        with QPainter(self) as p:
            p.fillRect(self.rect(), ink("bg.base"))
            self._draw(Painter(self, p))
        self._presented()

    def _draw(self, paint):
        raise NotImplementedError
