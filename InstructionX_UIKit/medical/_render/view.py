# -*- coding: utf-8 -*-
"""同一交互坐标系的原生设备表面与软件参考视口。"""

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ..._instruments.drawing import ink, label, pen, clipped
from ..._viewport_activity import ViewportActivity
from ...i18n import tr, watch
from ...theme import ThemeManager


class View(QWidget):
    """设备子表面只绘图。源状态、输入与活动期都保留在 QWidget。"""

    backend_changed = Signal(str)
    _preferred = "canvas"

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        if backend not in ("auto", "raster", self._preferred):
            raise ValueError("backend")
        self._surface = None
        self._requested = backend
        self._failure = ""
        self._generation = self._version = 0
        self._active = False
        self._activity = ViewportActivity(self)
        self._trace = None
        self._custom_text = {}
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        watch(self, "_refresh")
        self._setup_surface()

    def _setup_surface(self):
        if (self._requested == "raster" or self._preferred == "raster"
                or QGuiApplication.platformName() in ("minimal", "offscreen", "minimalegl")):
            return
        try:
            surface = self._create_surface()
        except (ImportError, OSError, RuntimeError):
            self._failure = "backend.unavailable"
            return
        self._failure = ""
        self._surface = surface
        surface.failed.connect(self._fallback, Qt.QueuedConnection)
        surface.frameSubmitted.connect(self._submitted)
        surface.setAttribute(Qt.WA_TransparentForMouseEvents)
        surface.setAttribute(Qt.WA_OpaquePaintEvent)
        surface.setFocusPolicy(Qt.NoFocus)
        surface.setGeometry(self.rect())
        surface.lower()
        surface.show()

    def _create_surface(self):
        if self._preferred == "canvas":
            from .canvas import CanvasSurface
            return CanvasSurface(self)
        from .device import DeviceSurface
        return DeviceSurface(self)

    @property
    def backend(self):
        return self._preferred if self._surface is not None else "raster"

    def render_info(self):
        device = self._surface.rhi() if self._surface is not None else None
        state = getattr(self._surface, "state", None)
        attachments = getattr(self._surface, "attachments", {})
        extra = sum(r.resident_bytes for r in attachments.values())
        return dict(backend=self.backend, device=device.backendName() if device else "",
                    generation=self._generation, failure=self._failure,
                    resident_bytes=getattr(state, "resident_bytes", 0)+extra,
                    uploaded_bytes=getattr(state, "upload_bytes", 0)+getattr(attachments, "upload_bytes", 0),
                    block_upload_bytes=getattr(state, "block_bytes", 0),
                    block_index=getattr(state, "blocks_active", False),
                    layer_uploads=getattr(attachments, "upload_count", 0),
                    layer_bytes=extra,
                    dpr=self.devicePixelRatioF(), version=self._version)

    def set_submit_observer(self, callback=None):
        """可选的 Qt 提交观察者。只收到版本与设备指标，不能推断实际显示时刻。"""
        if callback is not None and not callable(callback):
            raise TypeError("observer")
        self._trace = callback

    def _unlink(self):
        surface = self._surface
        self._surface = None
        if surface is not None:
            surface.hide()
            surface.deleteLater()
        self._generation += 1

    @Slot(str)
    def _fallback(self, code):
        if self._surface is None or self.sender() is not self._surface:
            return
        self._unlink()
        self._failure = code
        self.backend_changed.emit(self.backend)
        self._refresh()

    def rebuild_surface(self):
        """释放旧表面并按最新源和当前屏幕重建。"""
        self._unlink()
        self._setup_surface()
        self.backend_changed.emit(self.backend)
        self._refresh()

    def sizeHint(self):
        return QSize(960, 540)

    def minimumSizeHint(self):
        return QSize(280, 180)

    def set_texts(self, texts):
        self._custom_text = dict(texts or {})
        self._refresh()

    def _text(self, key, **fields):
        if key in self._custom_text:
            return self._custom_text[key].format(**fields)
        return tr(self, "medical." + key, **fields)

    def _running(self):
        return self._active and self.isVisible() and not self.window().isMinimized()

    def on_ui_activated(self):
        self._active = True
        self._refresh()

    def on_ui_deactivated(self):
        self._active = False

    def _suspend(self):
        self.on_ui_deactivated()

    def _restore(self):
        self.on_ui_activated()

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):
        if (activity := getattr(self, "_activity", None)) is not None and isValid(activity):
            activity.detach()
            self._suspend()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._surface is not None:
            self._surface.setGeometry(self.rect())
        self._refresh()

    def event(self, event):
        if (event.type() in (QEvent.DevicePixelRatioChange, QEvent.EnabledChange,
                              QEvent.FontChange, QEvent.PaletteChange)
                and hasattr(self, "_version")):
            self._refresh()
        return super().event(event)

    def _refresh(self):
        self._version += 1
        if self._surface is not None:
            self._surface.update()
        else:
            self.update()

    def _submitted(self):
        if self._trace is not None and self.sender() is self._surface:
            self._trace(self._surface.painted, self.render_info())

    def grab(self, *args):
        if self._surface is None or args:
            return super().grab(*args)
        image = self._surface.grabFramebuffer()
        image.setDevicePixelRatio(self.devicePixelRatioF())
        return QPixmap.fromImage(image)

    def paintEvent(self, event):
        if self._surface is not None:
            return
        p = QPainter(self)
        try:
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            self._paint(p)
        finally:
            p.end()

    def _paint(self, p):
        box = QRectF(self.rect())
        p.fillRect(box, ink("bg.base"))
        label(p, box, tr(self, "empty.description"), "text.secondary")
