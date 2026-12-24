# -*- coding: utf-8 -*-
"""仪表共用的 Qt 设备视口、透明标注和窗口同步。软件绘制不载入设备后端。"""

from __future__ import annotations

import logging
import os
from weakref import ref

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt
from PySide6.QtGui import QGuiApplication, QPaintEvent, QPainter, QRegion
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ..i18n import tr
from .base import Instrument


def report_failure(surface, key, reason):
    """每个视口只上报一次。设备未给出原因时，按当前仪表文案和语言取值。"""
    if surface._failed:
        return
    surface._failed = True
    message = str(reason) if reason is not None else ""
    if not message:
        owner = surface.parentWidget()
        message = owner._text(key) if isinstance(owner, Instrument) else tr(surface, "instrument." + key)
    surface.failed.emit(message)


class LayeredViewport:
    """透明标注和背景视口各自处理绘制，输入与焦点仍归原控件。"""

    def __init__(self, parent=None, *, clock=None):
        self._viewport = self._foreground = self._painted_key = None
        super().__init__(parent, clock=clock)
        self._init_viewport()

    def _create_viewport(self):
        raise NotImplementedError

    def _init_viewport(self):
        # 离屏或设备不支持时保留同一套 QWidget、读数、鼠标命中与软件参考图。
        if (QGuiApplication.platformName() in ("offscreen", "minimal", "minimalegl")
                or os.environ.get("UIKIT_INSTRUMENT_BACKEND", "").lower() == "raster"):
            return
        try:
            self._viewport = self._create_viewport()
        except (ImportError, OSError):
            return
        self._viewport.failed.connect(self._fallback, Qt.QueuedConnection)
        self._foreground = Foreground(self)
        self._resize_viewport()

    def _fallback(self, reason):
        if self._viewport is None:
            return
        logging.getLogger(__name__).warning(
            "%s", tr(self, "instrument.viewport_fallback", component=type(self).__name__, reason=reason))
        for part in (self._viewport, self._foreground):
            part.hide()
            part.deleteLater()
        self._viewport = self._foreground = None
        self._use_software()
        self._invalidate()

    def _use_software(self):
        """设备失效时允许派生类准备软件绘制资源。"""

    def _resize_viewport(self):
        if self._viewport is not None:
            self._viewport.setGeometry(self.rect())
            self._foreground.setGeometry(self.rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_viewport()
        if self._viewport is not None and self._foreground.isHidden() != self._direct_marks():
            self.update()

    def _invalidate(self, *args):
        self._painted_key = None
        super()._invalidate(*args)

    def _foreground_key(self):
        if self._details:
            return None
        layers = self._layer_key() if self._layers else ()
        if layers is None:
            return None
        content = self._marks_key()
        if content is not None:
            return (self.size(), self.devicePixelRatioF(), self.hasFocus(), self.isEnabled(), layers, content)

    def _marks_key(self):
        return None

    def _marks_damage(self, before, after):
        """已绘制前景与当前前景的变化范围。未知变化使用完整绘制。"""
        return None

    def _foreground_damage(self, current):
        old = self._painted_key
        if old is None or current is None or old[:-1] != current[:-1]:
            return None
        return self._marks_damage(old[-1], current[-1])

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.DevicePixelRatioChange and getattr(self, "_viewport", None) is not None:
            self._invalidate()
        return result

    def _large_surface(self):
        return self.width() >= 1024 and self.width()*self.height()*self.devicePixelRatioF()**2 >= 1920*1080

    def _direct_marks(self):
        """允许明确支持整套标注的后端一次完成大图和符号。"""
        return False

    def update(self, *args):
        if getattr(self, "_viewport", None) is None:
            super().update(*args)
            return
        direct = self._direct_marks()
        if self._foreground.isHidden() != direct:
            self._painted_key = None
            self._viewport._sync.pending = None
            self._foreground.setVisible(not direct)
        if direct:
            self._viewport.update()
            return
        # 仅比较实际画过的前景。发布被合并时，仍要包含旧线条和最新线条所在区域。
        if not args and self._painted_key is not None and self._running():
            current = self._foreground_key()
            if current == self._painted_key:
                if self.isWindow():
                    self._viewport.update()
                else:
                    self._viewport._sync.request()
                return
            dirty = self._foreground_damage(current)
            if dirty is not None:
                self._foreground.update(dirty)
                self._viewport._sync.request()
                return
        self._viewport._sync.pending = self._painted_key = None
        self._viewport.update(*args)
        self._foreground.update(*args)

    def paintEvent(self, event):
        if self._viewport is None:
            super().paintEvent(event)


class Foreground(QWidget):
    """透明前景与纹理共用父控件坐标。全部输入留给仪表处理。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, event):
        owner = self.parentWidget()
        with QPainter(self) as painter:
            owner._paint_foreground(painter, event.region())
        key = owner._foreground_key()
        area = QRegion(self.rect())
        if not area.subtracted(event.region()).isEmpty() and key != owner._painted_key:
            dirty = owner._foreground_damage(key)
            if dirty is None or not (dirty & area).subtracted(event.region()).isEmpty():
                key = None
        owner._painted_key = key


class SurfaceUpdate(QObject):
    """在同窗合成前仅更新已就绪的设备纹理，避免扩大其他控件的重绘区域。"""

    def __init__(self, view):
        super().__init__(view)
        self.window_ref = self.pending = self.painted = None
        self.submitted = False
        view.frameSubmitted.connect(self._submitted)

    def _submitted(self):
        self.submitted = self.painted is not None

    def attach(self):
        self.detach()
        window = self.parent().window()
        self.window_ref = ref(window)
        window.installEventFilter(self)

    def detach(self):
        window_ref = getattr(self, "window_ref", None)
        window = window_ref() if window_ref else None
        if window is not None and isValid(window):
            window.removeEventFilter(self)
        self.window_ref = self.pending = self.painted = None
        self.submitted = False

    def request(self):
        view = self.parent()
        window = self.window_ref() if self.window_ref else None
        if not self.submitted or window is None or window is not view.window():
            view.update()
        elif self.pending is None:
            self.pending = window.size()
            QCoreApplication.postEvent(window, QEvent(QEvent.UpdateRequest), Qt.LowEventPriority.value)

    def _stable(self, view, window):
        handle = window.windowHandle()
        if (not self.submitted or handle is None or not handle.isExposed()
                or self.pending != window.size() or self.painted != (view.size(), view.devicePixelRatioF())
                or view.nativeParentWidget() is not window or view.testAttribute(Qt.WA_NativeWindow)
                or window.testAttribute(Qt.WA_DontShowOnScreen) or view.rhi() is None):
            return False
        widget = view
        while widget is not None:
            if widget.graphicsEffect() is not None or widget.testAttribute(Qt.WA_WState_InPaintEvent):
                return False
            widget = widget.parentWidget()
        return True

    def eventFilter(self, obj, event):
        if (getattr(self, "pending", None) is None or event.type() != QEvent.UpdateRequest
                or not getattr(self, "window_ref", None) or obj is not self.window_ref()):
            return False
        view = self.parent()
        if (not getattr(view, "_failed", True) and view.isVisible() and view.updatesEnabled()
                and view.parentWidget()._running()):
            ready = self._stable(view, obj)
            self.pending = None
            if ready:
                self.painted = None
                self.submitted = False
                QCoreApplication.sendEvent(view, QPaintEvent(view.rect()))
                if self.painted is None and isValid(view):
                    view.update()
            else:
                view.update()
        else:
            self.pending = None
        return False
