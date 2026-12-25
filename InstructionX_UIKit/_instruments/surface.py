# -*- coding: utf-8 -*-
"""外部画面请求与返回。只保留一张已验证图面和最多一项在途请求。"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import count
from weakref import ref

from PySide6.QtCore import QDeadlineTimer, QEvent, QObject, Qt, QTimer, Slot
from PySide6.QtGui import QImage
from shiboken6 import isValid

from ..theme import ThemeManager
from .base import Instrument
from .model import ViewState


# 图源可供多个视口共用，返回信号须能区分同一图源的并发订阅。
_requests = count(1)


class _Pending:
    """仅保存图源弱引用，不在销毁回调中访问已销毁的视口。"""

    revision = None
    source = None

    def cancel(self):
        revision, self.revision = self.revision, None
        source = self.source() if self.source is not None else None
        if revision is not None and source is not None and isValid(source):
            try:
                source.cancel(revision)
            except Exception:
                # 即使外部服务无法取消，请求号也已失效。
                pass


class ExternalView(Instrument):
    """图源在 GUI 线程接收不可变请求，允许后台实现通过 Qt 信号返回结果。"""

    _payload = ViewState
    _preferred = (640, 400)
    _minimum = (320, 240)

    def __init__(self, parent=None, *, clock=None):
        self._provider = None
        self._subscriptions = ()
        self._surface = self._registration = self._request_state = None
        self._surface_status = "no_provider"
        self._pending = _Pending()
        self._retry = None
        self._applying_config = False
        super().__init__(parent, clock=clock)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._request)
        self._request_deadline = QDeadlineTimer()
        self._timeout = QTimer(self)
        self._timeout.setTimerType(Qt.PreciseTimer)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self._timed_out)
        self.destroyed.connect(self._pending.cancel)

    def set_provider(self, provider: QObject | None) -> None:
        """绑定 GUI 线程的外部 request、cancel 和 ready 信号接口。None 撤下图面并解绑。"""
        self._check_thread()
        if provider is self._provider:
            return
        if provider is not None:
            if (not isinstance(provider, QObject) or not isValid(provider)
                    or not callable(getattr(provider,"request",None))
                    or not callable(getattr(provider,"cancel",None))
                    or not callable(getattr(getattr(provider,"ready",None),"connect",None))):
                raise TypeError("图源需提供 request、cancel 和 ready 信号")
            if provider.thread() != self.thread():
                raise ValueError("图源接口须在界面线程，后台采集结果可通过信号交付")
        subscriptions = () if provider is None else (
            provider.ready.connect(self._ready), provider.destroyed.connect(self._lost_provider))
        for connection in self._subscriptions:
            QObject.disconnect(connection)
        self._discard()
        self._provider = provider
        self._pending.source = None if provider is None else ref(provider)
        self._subscriptions = subscriptions
        self._request()

    @Slot()
    def _lost_provider(self):
        self._provider = self._pending.source = None
        self._subscriptions = ()
        self._discard()
        self._present("no_provider")

    def set_view_state(self, payload: ViewState | Mapping | None) -> None:
        """发布视口及独立读数。清空时取消在途请求并撤下相关图层。"""
        self._publish(payload)

    def view_state(self) -> ViewState | None:
        """读取最近接受的宿主视口快照，不含内部的请求号。"""
        return self._channels.packet

    def surface_status(self) -> str:
        """图面状态。仅 ok、partial 或 overscale 可能持有已核验的外部图像。"""
        return self._surface_status

    def refresh_surface(self) -> None:
        """在数据不变时显式重试。过期、取消和前一个服务的结果均不再生效。"""
        self._check_thread()
        self._request()

    def _discard(self):
        self._retry.stop()
        self._timeout.stop()
        self._pending.cancel()
        self._surface = self._registration = self._request_state = None

    def _present(self, status, surface=None, registration=None):
        self._surface = surface
        self._registration = registration
        self._surface_status = status
        self._surface_changed()
        self._notify_surface()

    def _notify_surface(self):
        """向读屏和视口发布当前图面。同步图源可以等本轮请求结束后统一通知。"""
        self._accessible()
        self.update()

    def _surface_changed(self):
        """子类可在此发布外部图面配准状态。"""

    def _request(self):
        self._discard()
        if self._provider is None or not isValid(self._provider):
            self._present("no_provider")
            return
        if self.view_state() is None:
            self._present("missing")
            return
        if not self._running():
            self._present("waiting")
            return
        state, error = self._prepare_request()
        if state is None:
            self._present(error)
            return
        self._request_state = state
        self._pending.revision = revision = next(_requests)
        self._present("waiting")
        if self._pending.revision != revision:
            return
        timeout = int(self._config.get("request_timeout_ms", 5000))
        self._request_deadline.setRemainingTime(timeout, Qt.PreciseTimer)
        self._timeout.start(timeout)
        try:
            self._provider.request(state, revision)
        except Exception:
            if self._pending.revision == revision:
                self._discard()
                self._present("provider_failed")

    def _request_fields(self, size):
        return dict(size=size, dpr=self.devicePixelRatioF(), theme=ThemeManager.instance().effective_mode,
                    surface_id=self._value("surface_id", trusted=True), sampled_at=self.view_state().meta.sampled_at)

    def _timed_out(self):
        if self._pending.revision is not None:
            self._discard()
            self._present("provider_timeout")

    @Slot(int, object, object)
    def _ready(self, revision, surface, registration):
        if (revision != self._pending.revision or self.sender() is not self._provider
                or not self._running() or self._request_state is None):
            return
        # 界面繁忙时，图源信号可能先于已到期的定时器派发。按请求的实际期限判定，
        # 不受宿主暂停回放、调整业务时钟或事件处理顺序影响。
        if self._request_deadline.hasExpired():
            self._timed_out()
            return
        self._timeout.stop()
        self._pending.revision = None
        state = self._request_state
        try:
            status = self._validate_surface(state, registration)
            if status not in ("ok", "partial", "overscale"):
                self._present(status)
                return
            image = self._prepare_surface(state, surface)
            if image is None:
                self._present("no_surface")
                return
        except (TypeError, ValueError, RuntimeError, AttributeError, OverflowError):
            self._present("view_mismatch")
            return
        self._present(status, image, registration)

    def _prepare_surface(self, state, surface):
        if not isinstance(surface, QImage) or surface.isNull():
            return None
        w, h = state["size"]
        ratio = state["dpr"]
        if (abs(w*ratio-surface.width()) > .501 or abs(h*ratio-surface.height()) > .501
                or abs(surface.devicePixelRatio()-ratio) > .001):
            raise ValueError("图面尺寸或设备像素比与请求不匹配")
        # 脱离外部可复用缓冲区，包括来自 numpy 的非自有图像。
        image = surface.copy()
        return None if image.isNull() else image

    def _changed(self, previous):
        self._request()

    def set_config(self, **options) -> None:
        """更新视口参数，一次配置变更最多发出一个图面请求。"""
        self._applying_config = True
        try:
            super().set_config(**options)
        finally:
            self._applying_config = False

    def _configured(self, previous):
        if self._config != previous:
            self._request()

    def _queue_request(self):
        if self._retry is None or not self._running() or self._provider is None:
            return
        self._discard()
        self._present("waiting")
        self._retry.start(0)

    def _invalidate(self, *args):
        super()._invalidate(*args)
        # 同一套 QSS 重新 polish 也会派发多次字体、调色板变化。
        # 这些只影响视口标注。图源仅依赖真实主题、令牌、尺寸和 DPR。
        if self._applying_config or not args:
            return
        if (self._request_state is not None and args[0] in ("light", "dark")
                and self._request_state["theme"] == args[0]):
            return
        self._queue_request()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._queue_request()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.DevicePixelRatioChange:
            self._queue_request()
        return result

    def _suspend(self):
        super()._suspend()
        self._discard()
        self._present("waiting" if self._provider is not None else "no_provider")

    def _restore(self):
        super()._restore()
        if self._request_state is None:
            self._request()

    def on_ui_deactivated(self):
        """隐藏或最小化时取消在途请求并释放图像。"""
        super().on_ui_deactivated()
        self._suspend()

    def on_ui_activated(self):
        """重新显示时只请求最新快照。"""
        super().on_ui_activated()
        if self._request_state is None:
            self._request()
