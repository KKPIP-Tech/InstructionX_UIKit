# -*- coding: utf-8 -*-
"""图鉴和应用工作台共用的演示节拍，更新次数与显示帧率分开。"""

from time import monotonic_ns

from PySide6.QtCore import QObject, Qt, QTimer, Signal


class PlaybackClock(QObject):
    """以单调时钟的绝对时刻排程。帧过期只取最新时刻，暂停时不计入播放时长。"""

    tick = Signal(float)

    def __init__(self, parent, rate=60):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._fire)
        self._running = False
        self._last = self._base = self._period = 0
        self._busy = False
        self.set_rate(rate)

    def set_rate(self, rate):
        if rate not in (30,60):
            raise ValueError("演示更新率只能选择每秒 30 或 60 次")
        self.rate = rate
        if self._running:
            self.stop()
            self.start()

    def isActive(self):
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._base = self._last = monotonic_ns()
        self._period = 1
        self._schedule(self._base)

    def stop(self):
        self._running = False
        self._timer.stop()

    def _schedule(self, now):
        due = self._base + self._period*1_000_000_000//self.rate
        delay = max(1, (due-now+999_999)//1_000_000)
        self._timer.start(delay)

    def _fire(self):
        if not self._running or self._busy:
            return
        now = monotonic_ns()
        elapsed = (now-self._last)*1.e-9
        self._last = now
        # 只有当前回调结束才安排下一帧，避免嵌套事件循环重入。
        self._period = max(self._period+1,(now-self._base)*self.rate//1_000_000_000+1)
        self._busy = True
        try:
            self.tick.emit(elapsed)
        finally:
            self._busy = False
            if self._running:
                self._schedule(monotonic_ns())
