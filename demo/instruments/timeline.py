# -*- coding: utf-8 -*-
"""多轨示例的唯一时钟。逐帧和倍率由宿主解释，暂停期间不累计时间。"""

from datetime import datetime, timedelta, timezone
from time import monotonic

from shiboken6 import isValid

from PySide6.QtCore import QEvent, QObject, QTimer


class TimelineHost(QObject):
    """模拟三路录制共享同一时刻。缺测区间只影响相应来源。"""

    def __init__(self, lab):
        super().__init__(lab.view)
        self.lab = lab
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.stamp = monotonic()
        self.window = None
        lab.view.installEventFilter(self)
        lab.view.playback_requested.connect(self._request)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.WindowStateChange:
            self.refresh()
        elif event.type() == QEvent.Hide:
            self.timer.stop()
        elif event.type() == QEvent.Show:
            if self.window is not self.lab.view.window():
                if self.window is not None:
                    self.window.removeEventFilter(self)
                self.window = self.lab.view.window()
                self.window.installEventFilter(self)
            self.refresh()
        return False

    def reset(self):
        self.timer.stop()
        self.refresh()

    def refresh(self):
        self.timer.stop()
        view = self.lab.view
        self.stamp = monotonic()
        if (view.isVisible() and not view.window().isMinimized() and view._position() is not None
                and view._value("paused", trusted=True) is False and (view._value("rate", trusted=True) or 0) > 0):
            self.timer.start()

    def _request(self, action, value):
        view = self.lab.view
        packet = dict(view.data())
        duration = view._span()
        if action == "rate":
            packet.update(rate=value)
        elif action in ("play", "pause"):
            packet.update(paused=action == "pause")
            if action == "play" and value >= duration:
                packet.update(cursor=0.)
        else:
            shift = {"next": 1/30, "previous": -1/30, "seek": 0}
            packet.update(cursor=min(duration, max(0., value+shift[action])), paused=True)
        self._display(packet)
        self.refresh()

    def _tick(self):
        now = monotonic()
        view = self.lab.view
        if not view.isVisible() or view.window().isMinimized() or view._position() is None:
            self.timer.stop()
            return
        rate = view._value("rate", trusted=True)
        if not rate or view._value("paused", trusted=True) is not False:
            self.timer.stop()
            return
        cursor = min(view._span(), view._position()+(now-self.stamp)*rate)
        self.stamp = now
        end = cursor >= view._span()
        if end:
            self.timer.stop()
        self._display(dict(view.data()) | {"cursor": cursor, "paused": end})

    def _display(self, packet):
        view = self.lab.view
        view.set_data(packet)
        self.lab._load()
        cursor = view._position()
        absent = [key for key, rows in view._breaks.items() if any(a <= cursor < b for a, b in rows)]
        detail = "、".join(absent) + " 缺测" if absent else "轨道同步"
        self.lab.result.setText(f"模拟回放 {cursor:.3f} 秒，{detail}。左右键可按每秒 30 帧逐帧定位。")


class ClockHost(QObject):
    """每秒推进 Demo 模拟时钟。控件本身不补计、不读系统挂钟。"""

    def __init__(self, lab):
        super().__init__(lab.view)
        self.lab = lab
        self.timer = QTimer(self, interval=200)
        self.timer.timeout.connect(self._tick)
        self.anchor = monotonic()
        self.window = None
        lab.view.installEventFilter(self)
        lab.view.timer_requested.connect(self._request)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show:
            window = self.lab.view.window()
            if self.window is not window:
                if self.window is not None and isValid(self.window):
                    self.window.removeEventFilter(self)
                self.window = window
                window.installEventFilter(self)
            self.refresh()
        elif event.type() == QEvent.Hide:
            self.timer.stop()
        elif event.type() == QEvent.WindowStateChange:
            self.refresh()
        return False

    def reset(self):
        self.refresh()

    def refresh(self):
        self.timer.stop()
        self.anchor = monotonic()
        view = self.lab.view
        mode = view._value("clock", trusted=True)
        if (view.isVisible() and not view.window().isMinimized() and
                (mode == "wall" or mode == "sim" and view._value("state", trusted=True) == "running")):
            self.timer.start()

    def _request(self, action):
        if self.timer.isActive():
            self._tick()
        state = "running" if action == "resume" else "paused"
        self.lab.view.set_data(dict(self.lab.view.data()) | {"state": state})
        self.lab._load()
        self.refresh()

    def _tick(self):
        view = self.lab.view
        wall = view._value("clock", trusted=True) == "wall"
        running = view._value("state", trusted=True) == "running"
        if not view.isVisible() or view.window().isMinimized() or not (wall or running):
            self.timer.stop()
            return
        seconds = int(monotonic()-self.anchor)
        if seconds < 1:
            return
        self.anchor += seconds
        data = dict(view.data())
        for key in ("utc", "elapsed", "remaining"):
            value = view._value(key, trusted=True)
            if value is not None:
                if key == "utc":
                    data[key] = datetime.now(timezone.utc) if wall else value+timedelta(seconds=seconds)
                elif not running:
                    continue
                elif key == "elapsed":
                    data[key] = value+seconds
                else:
                    data[key] = max(0, value-seconds)
        view.set_data(data)
        if not self.lab.number.hasFocus():
            self.lab._load()
