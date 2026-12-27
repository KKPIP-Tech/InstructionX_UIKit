# -*- coding: utf-8 -*-
"""多轨示例的唯一时钟。逐帧和倍率由宿主解释，暂停期间不累计时间。"""

from datetime import datetime, timedelta, timezone
from time import monotonic

from shiboken6 import isValid

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QTimer
from PySide6.QtWidgets import QScrollArea


class _VisibleHost(QObject):
    """只在仪表与各层滚动视口相交时推进模拟时间。"""

    def __init__(self, lab, interval):
        super().__init__(lab.view)
        self.lab = lab
        self.timer = QTimer(self, interval=interval)
        self.timer.timeout.connect(self._tick)
        self._watched = []
        self._ports = []
        lab.view.installEventFilter(self)

    def _attach(self):
        for obj in self._watched:
            if isValid(obj):
                obj.removeEventFilter(self)
        self._watched.clear()
        self._ports.clear()
        parent = self.lab.view.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                self._ports.append(parent.viewport())
                self._watched.append(parent.viewport())
                if parent.widget() is not None and parent.widget() is not self.lab.view:
                    self._watched.append(parent.widget())
            if parent.isWindow():
                self._watched.append(parent)
                break
            parent = parent.parentWidget()
        for obj in self._watched:
            obj.installEventFilter(self)

    def _visible(self):
        view = self.lab.view
        if not isValid(view) or not view.isVisible() or view.window().isMinimized():
            return False
        return all(isValid(port) and port.isAncestorOf(view) and
                   port.rect().intersects(QRect(view.mapTo(port, QPoint()), view.size()))
                   for port in self._ports)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Hide:
            self.timer.stop()
        elif kind in (QEvent.Show, QEvent.WindowStateChange, QEvent.Move, QEvent.Resize):
            if obj is self.lab.view and kind == QEvent.Show:
                self._attach()
            if not self._visible():
                self.timer.stop()
            elif not self.timer.isActive():
                self.refresh()
        return False


class TimelineHost(_VisibleHost):
    """模拟三路录制共享同一时刻。缺测区间只影响相应来源。"""

    def __init__(self, lab):
        super().__init__(lab, 33)
        self.stamp = monotonic()
        lab.view.playback_requested.connect(self._request)

    def reset(self):
        self.timer.stop()
        self.refresh()

    def refresh(self):
        self.timer.stop()
        view = self.lab.view
        self.stamp = monotonic()
        if (self._visible() and view._position() is not None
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
        if not self._visible() or view._position() is None:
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


class ClockHost(_VisibleHost):
    """每秒推进 Demo 模拟时钟。控件本身不补计、不读系统挂钟。"""

    def __init__(self, lab):
        super().__init__(lab, 200)
        self.anchor = monotonic()
        lab.view.timer_requested.connect(self._request)

    def reset(self):
        self.refresh()

    def refresh(self):
        self.timer.stop()
        self.anchor = monotonic()
        view = self.lab.view
        mode = view._value("clock", trusted=True)
        if (self._visible() and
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
        if not self._visible() or not (wall or running):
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
