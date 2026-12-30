# -*- coding: utf-8 -*-
"""图鉴和应用工作台共用的演示节拍，更新次数与显示帧率分开。"""

from time import monotonic_ns

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication


class PlaybackClock(QObject):
    """以单调时钟的绝对时刻排程。帧过期只取最新时刻，暂停时不计入播放时长。"""

    tick = Signal(float)
    _pulse = Signal(object)

    class _Pacer:
        """只产生到期通知，不创建 QPainter 或读写界面。休眠期间不占用主线程。"""

        def __init__(self, signal):
            from threading import Lock
            self.signal = signal
            self.lock = Lock()
            self.epoch = self.pending = None
            self.thread = None

        def begin(self, base, rate):
            from threading import Thread
            with self.lock:
                self.epoch = object()
                self.base,self.rate = base,rate
                if self.thread is None:
                    self.thread = Thread(target=self.run,name="chart-preview-clock",daemon=True)
                    self.thread.start()

        def end(self):
            with self.lock:
                self.epoch = None

        def take(self, epoch):
            with self.lock:
                if self.pending is not epoch:
                    return False
                self.pending = None
                return self.epoch is epoch

        def run(self):
            from time import sleep
            while True:
                with self.lock:
                    epoch = self.epoch
                    if epoch is None:
                        self.thread = None
                        return
                    base,rate = self.base,self.rate
                now = monotonic_ns()
                step = (now-base)*rate//1_000_000_000+1
                due = base+(step*1_000_000_000+rate-1)//rate
                sleep(max(0.,(due-now)*1.e-9))
                with self.lock:
                    if self.epoch is not epoch or self.pending is not None:
                        continue
                    self.pending = epoch
                try:
                    self.signal.emit(epoch)
                except RuntimeError:
                    # 窗口可能在到期检查和投递之间关闭。
                    return

    def __init__(self, parent, rate=60):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._fire)
        self._pacer = None
        # Windows 的默认计时粒度在窗口被遮挡时可能接近 15.6 ms，即便已请求精确定时。
        if QApplication.platformName()=="windows":
            self._pacer = self._Pacer(self._pulse)
            self._pulse.connect(self._wake,Qt.QueuedConnection)
            self.destroyed.connect(self._pacer.end)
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
        if self._pacer is None:
            self._schedule(self._base)
        else:
            self._pacer.begin(self._base,self.rate)

    def stop(self):
        self._running = False
        self._timer.stop()
        if self._pacer is not None:
            self._pacer.end()

    def _wake(self, epoch):
        if self._pacer.take(epoch):
            self._fire()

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
            if self._running and self._pacer is None:
                self._schedule(monotonic_ns())
