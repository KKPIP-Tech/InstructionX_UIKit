# -*- coding: utf-8 -*-
"""共享 Canvas 画笔上的非 ASCII 短标签，按真实像素密度生成字形。"""

import math
from collections import OrderedDict

from PySide6.QtCanvasPainter import QCanvasPainter
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Slot
from PySide6.QtGui import (
    QFont, QFontMetricsF, QImage, QPainter, QPlatformSurfaceEvent, QTransform,
)


class CanvasLabelCache(QObject):
    """同一窗口的共享画笔复用标签图像，按条目和像素字节数双重限额。"""

    MAX_LABELS = 512
    MAX_BYTES = 8 * 1024 * 1024

    def __init__(self, owner):
        super().__init__(owner)
        self.painter = self._device = self._window = None
        self._labels = OrderedDict()
        self._bytes = 0
        self._used = set()
        owner.destroyed.connect(self._reset)

    @Slot()
    def _reset(self):
        # Python 循环回收可能先清空属性，随后 Qt 才发出窗口销毁信号。
        if not hasattr(self, "_labels"):
            return
        # Qt 自行回收失效画笔的资源，绝不能把旧句柄交给新画笔删除。
        self._labels.clear()
        self._used.clear()
        self._bytes = 0
        self.painter = self._device = None

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.PlatformSurface and obj is getattr(self, "_window", None)
                and event.surfaceEventType() == QPlatformSurfaceEvent.SurfaceAboutToBeDestroyed):
            self._reset()
        return False

    def begin(self, viewport, painter):
        # 视口单独迁移不会销毁原窗口的共享画笔，不能清空其他视口的缓存。
        window = viewport.window().windowHandle()
        if window is not self._window:
            self._window = window
            if window is not None:
                window.installEventFilter(self)
        device = viewport.rhi()
        if self.painter is not painter or self._device is not device:
            self._reset()
            self.painter, self._device = painter, device
        self._used.clear()
        self.dpr = viewport.devicePixelRatioF()

    def _rotated_bounds(self, rect, transform):
        """将旋转标签外接框向外对齐到物理像素，保留框内的亚像素位置。"""
        ratio = self.dpr
        bounds = transform.mapRect(rect.adjusted(-3, -3, 3, 3))
        left = math.floor(bounds.left() * ratio)
        top = math.floor(bounds.top() * ratio)
        width = math.ceil(bounds.right() * ratio) - left
        height = math.ceil(bounds.bottom() * ratio) - top
        target = QRectF(left / ratio, top / ratio, width / ratio, height / ratio)
        local = transform * QTransform.fromTranslate(-target.x(), -target.y())
        return target, (local, rect.getRect(), width, height)

    def _upload(self, key, text, color, font, rotation):
        fm = QFontMetricsF(font)
        w, h = fm.horizontalAdvance(text), fm.height()
        ratio = self.dpr
        if rotation is None:
            width = math.ceil((w + 6) * ratio)
            height = math.ceil((h + 6) * ratio)
        else:
            transform, bounds, width, height = rotation
        size = width * height * 4
        if not (0 < width <= 2048 and 0 < height <= 512) or size > self.MAX_BYTES:
            return None
        while len(self._labels) >= self.MAX_LABELS or self._bytes + size > self.MAX_BYTES:
            oldest = next(iter(self._labels))
            if oldest in self._used:
                # 本帧仍引用的纹理不能提前删除，超限项交由原生文字处理。
                return None
            old, _, _, cost = self._labels.pop(oldest)
            self.painter.removeImage(old)
            self._bytes -= cost
        image = QImage(width, height, QImage.Format_RGBA8888_Premultiplied)
        if image.isNull():
            return None
        image.fill(Qt.transparent)
        image.setDevicePixelRatio(ratio)
        pen = QPainter(image)
        try:
            pen.setRenderHint(QPainter.TextAntialiasing)
            pen.setFont(font)
            pen.setPen(color)
            if rotation is None:
                pen.drawText(QPointF(3, 3 + fm.ascent()), text)
            else:
                # 在最终角度栅格化文字，避免横排标签旋转采样后笔画变粗。
                pen.setRenderHint(QPainter.Antialiasing)
                pen.setTransform(transform)
                pen.drawText(QRectF(*bounds), Qt.AlignCenter, text)
        finally:
            pen.end()
        uploaded = self.painter.addImage(image, QCanvasPainter.ImageFlag.Premultiplied)
        if uploaded.isNull():
            return None
        self._bytes += size
        entry = uploaded, w, h, size
        self._labels[key] = entry
        return entry

    def draw(self, text, rect, font, color, align, baseline):
        if (len(text) > 128 or "\n" in text or "\t" in text
                or baseline not in (QCanvasPainter.TextBaseline.Top,
                                    QCanvasPainter.TextBaseline.Middle,
                                    QCanvasPainter.TextBaseline.Bottom)):
            return False
        key = (text, QFont(font), color.rgba(), self.dpr)
        rotation = None
        if (align == QCanvasPainter.TextAlign.Center
                and baseline == QCanvasPainter.TextBaseline.Middle):
            transform = self.painter.getTransform()
            if transform.isRotating():
                target, rotation = self._rotated_bounds(rect, transform)
                key += (rotation,)
        item = self._labels.get(key)
        if item is None:
            item = self._upload(key, text, color, font, rotation)
            if item is None:
                return False
        else:
            self._labels.move_to_end(key)
        self._used.add(key)
        image, width, height, _ = item
        if rotation is not None:
            self.painter.save()
            try:
                self.painter.resetTransform()
                self.painter.drawImage(image, target)
            finally:
                self.painter.restore()
            return True
        x, y = rect.left(), rect.top()
        if align == QCanvasPainter.TextAlign.Right:
            x = rect.right() - width
        elif align == QCanvasPainter.TextAlign.Center:
            x = rect.center().x() - width / 2
        if baseline == QCanvasPainter.TextBaseline.Middle:
            y = rect.center().y() - height / 2
        elif baseline == QCanvasPainter.TextBaseline.Bottom:
            y = rect.bottom() - height
        dpr = self.dpr
        target = QRectF(round((x - 3) * dpr) / dpr, round((y - 3) * dpr) / dpr,
                        image.width() / dpr, image.height() / dpr)
        self.painter.drawImage(image, target)
        return True


def paint_label(painter, text, rect, font, color, align, baseline):
    """保留原生数字与普通文字路径，避免共享画笔丢失后加入的中文字形。"""
    if not text.isascii():
        cache = getattr(painter, "_uikit_labels", None)
        if cache is not None and cache.draw(text, rect, font, color, align, baseline):
            return
    painter.setFillStyle(color)
    painter.setFont(font)
    painter.setTextAlign(align)
    painter.setTextBaseline(baseline)
    painter.fillText(text, rect)
