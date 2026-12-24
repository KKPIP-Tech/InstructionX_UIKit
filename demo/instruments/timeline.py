# -*- coding: utf-8 -*-
"""多轨示例的唯一时钟。逐帧和倍率由宿主解释，暂停期间不累计时间。"""

from time import monotonic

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
