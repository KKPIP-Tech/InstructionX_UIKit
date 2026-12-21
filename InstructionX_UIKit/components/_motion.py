# -*- coding: utf-8 -*-
"""原生自绘组件共用的按需帧时钟、可中断弹簧与主题色插值。"""

from PySide6.QtCore import QElapsedTimer, Qt, QTimer
from PySide6.QtGui import QColor
from shiboken6 import isValid

from .._viewport_activity import ViewportActivity
from ..theme import ThemeManager
from ..tokens import TokenState


def unit(value: float) -> float:
    return min(1.0, max(0.0, value))


def blend(a: QColor, b: QColor, t: float) -> QColor:
    """在两个令牌色之间插值，透明度也参与混合。"""
    t = unit(t)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


class Spring:
    """保留速度的阻尼弹簧，快速反向操作时从当前帧继续。"""

    __slots__ = ("value", "target", "_velocity", "_stiffness", "_damping")

    def __init__(self, value=0.0, *, stiffness=320.0, damping=30.0):
        self._stiffness = stiffness
        self._damping = damping
        self.snap(value)

    def snap(self, value):
        self.value = self.target = float(value)
        self._velocity = 0.0

    def advance(self, seconds: float, reduced=False) -> bool:
        if self.value == self.target and self._velocity == 0:
            return False
        if not reduced:
            # 约束积分步长，窗口拖动或系统繁忙时也不会发散。
            remaining = min(0.1, seconds)
            while remaining > 0:
                dt = min(remaining, 1 / 180)
                self._velocity += dt * (self._stiffness * (self.target - self.value)
                                       - self._damping * self._velocity)
                self.value += self._velocity * dt
                remaining -= dt
            if abs(self.target - self.value) > 0.001 or abs(self._velocity) > 0.01:
                return True
        self.snap(self.target)
        return False


class MotionMixin:
    """每个组件只用一个计时器，静止和后台不调度。子类的 _advance 返回是否续帧。"""

    def _init_motion(self, reduced_motion: bool = False) -> None:
        self._reduced_motion = bool(reduced_motion)
        self._active = False
        self._pending_frame = False
        self._elapsed = QElapsedTimer()
        self._frame_timer = QTimer(self)
        self._frame_timer.setTimerType(Qt.PreciseTimer)
        self._frame_timer.setInterval(16)
        self._frame_timer.timeout.connect(self._motion_tick)
        self._activity = ViewportActivity(self)
        ThemeManager.instance().theme_changed.connect(self._motion_theme)
        TokenState.instance().token_changed.connect(self._motion_theme)

    def _motion_theme(self, _key):
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        """省略装饰性动画，保留业务时间和交互阈值。"""
        if self._reduced_motion != bool(reduced):
            self._reduced_motion = bool(reduced)
            self._wake()
            self.update()

    def reduced_motion(self) -> bool:
        return self._reduced_motion

    def _wake(self) -> None:
        self._pending_frame = True
        if self._active and not self._frame_timer.isActive():
            self._elapsed.start()
            self._frame_timer.start()

    def _motion_tick(self) -> None:
        seconds = self._elapsed.nsecsElapsed() * 1e-9
        self._elapsed.restart()
        self._pending_frame = False
        more = self._advance(seconds)
        # 业务信号可能在本帧内关闭控件或触发另一次更新。
        if not isValid(self):
            return
        self._pending_frame = self._pending_frame or more
        if not self._pending_frame or not self._active:
            self._frame_timer.stop()
        self.update()

    def _suspend(self):
        self._active = False
        self._frame_timer.stop()

    def _restore(self):
        self._active = True
        if self._pending_frame:
            self._wake()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):  # noqa: N802
        activity = getattr(self, "_activity", None)
        if activity is not None and isValid(activity):
            if not self.isVisible():
                activity.detach()
            self._suspend()
        super().hideEvent(event)
