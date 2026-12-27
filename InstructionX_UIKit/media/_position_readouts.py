# -*- coding: utf-8 -*-
"""声对象连续广播时用小纹理复用原生数值框。输入、焦点与无障碍仍归原控件。"""

from time import monotonic

from PySide6.QtCore import QEvent, QObject, QRectF, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ._surface import Surface, _Canvas, ink


class _ValueCanvas(_Canvas):
    """仅保留最近一次数值更新的图像，旧纹理在下一次绘制前移除。"""

    def texture(self, ctx, image):
        if image.cacheKey() not in self._textures:
            for old, _ in self._textures.values():
                ctx.removeImage(old)
            self._textures.clear()
            self._bytes = 0
        return super().texture(ctx, image)


class _Readout(Surface):
    """与数值框同位的鼠标穿透层，使用原控件的样式和当前屏幕的物理像素。"""

    canvas_class = _ValueCanvas
    _stop = (QEvent.FocusIn, QEvent.Enter, QEvent.MouseButtonPress, QEvent.Wheel,
             QEvent.KeyPress, QEvent.Hide, QEvent.Move, QEvent.Resize, QEvent.ParentAboutToChange,
             QEvent.StyleChange, QEvent.FontChange, QEvent.EnabledChange, QEvent.PaletteChange,
             QEvent.DevicePixelRatioChange, QEvent.LocaleChange, QEvent.LayoutDirectionChange)

    def __init__(self, field):
        super().__init__(field.parentWidget())
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.field = field
        self.active = False
        self._image = None
        self.hide()
        field.installEventFilter(self)
        field.lineEdit().installEventFilter(self)
        self.backend_changed.connect(self.restore)

    def eventFilter(self, obj, event):  # noqa: N802
        if getattr(self, "active", False) and event.type() in self._stop:
            self.restore()
        return False

    def restore(self):
        if not self.active:
            return
        self.active = False
        self._image = None
        self.hide()
        if isValid(self.field):
            self.field.setUpdatesEnabled(True)

    def show_value(self):
        f = self.field
        if (not self._canvas or not f.isVisible() or not f.isEnabled() or f.hasFocus() or f.underMouse()
                or f.window().isMinimized() or not (self.active or f.updatesEnabled())):
            self.restore()
            return
        if not self.active:
            self.active = True
            f.setUpdatesEnabled(False)
            self.setGeometry(f.geometry())
            self.show()
            self.raise_()
        self._image = None
        self.redraw()

    def _draw(self, p):
        if not self.active:
            return
        if self._image is None:
            f = self.field
            # 暂停更新的父控件 render 时不会递归绘制子编辑器，须将两者按原位合成。
            dpr = f.devicePixelRatioF()
            result = QImage(f.size()*dpr, QImage.Format_RGBA8888_Premultiplied)
            if result.isNull():
                self.restore()
                return
            result.setDevicePixelRatio(dpr)
            result.fill(ink("bg.base"))
            f.render(result, renderFlags=QWidget.DrawWindowBackground)
            edit = f.lineEdit()
            edit.render(result, edit.pos(), renderFlags=QWidget.RenderFlag(0))
            self._image = result
        p.image(QRectF(self.rect()), self._image)


class PositionReadouts(QObject):
    """连续回填时按需创建，暂停后回到原控件。离屏、手动编辑和单次设置无需额外图层。"""

    def __init__(self, owner):
        super().__init__(owner)
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.timeout.connect(self.stop)
        self._last = self._count = 0
        self.layers = {}

    def broadcast(self):
        now = monotonic()
        if now-self._last > .15:
            self.stop()
        self._last = now
        self._count = min(3, self._count+1)
        self._idle.start(250)

    def prepare(self, field):
        if self._count < 3:
            return
        if field not in self.layers:
            self.layers[field] = _Readout(field)
        self.layers[field].show_value()

    def stop(self):
        self._idle.stop()
        self._count = 0
        for layer in self.layers.values():
            layer.restore()
