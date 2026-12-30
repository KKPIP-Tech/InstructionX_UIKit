# -*- coding: utf-8 -*-
"""跨线程投递完整视频帧。队列不携带编辑结果、定位回执或音频事件。"""

from threading import Lock

from PySide6.QtCore import QObject, Signal

from .frames import MediaFrame


class VideoInbox:
    """通过 VideoViewer.open_inbox() 获取。生产者可在工作线程提交完整的 MediaFrame。

    只保留最后一次提交，不按帧号排序，允许倒放。素材或世代有变化时重新打开入口。
    """

    def __init__(self, relay, source):
        self._relay = relay
        self._source = source
        self._pending = None
        self._accepted = self._rejected = self._coalesced = self._taken = self._cancelled = 0

    def push(self, frame):
        """接收为 True，已关闭、素材不符或世代不符为 False。接收不表示已显示。"""
        if not isinstance(frame, MediaFrame):
            raise TypeError("只接受完整的 MediaFrame")
        relay = self._relay
        with relay.lock:
            if relay.current is not self or (frame.source_id, frame.epoch) != self._source:
                self._rejected += 1
                return False
            # 写时复制帧的最后一个引用在释放锁之后才回收。
            previous = self._pending
            self._pending = frame
            self._accepted += 1
            self._coalesced += int(previous is not None)
            relay.schedule()
        return True

    def close(self):
        """终止本入口并丢弃尚未交付的帧。已关闭的入口不会影响后续播放。"""
        self._relay.close(self)

    def stats(self):
        """返回计数快照。taken 只统计界面线程取走的帧。"""
        relay = self._relay
        with relay.lock:
            return dict(closed=relay.current is not self, accepted=self._accepted, rejected=self._rejected,
                        coalesced=self._coalesced, taken=self._taken, cancelled=self._cancelled,
                        pending=int(self._pending is not None))


class _Wakeup(QObject):
    ready = Signal()


class FrameRelay:
    """一个检视器共用一条唤醒通道。换源、反复显隐期间也只有一个在途通知。"""

    def __init__(self, active):
        self.lock = Lock()
        self.wake = _Wakeup()
        self.current = None
        self.posted = False
        self.active = active

    def open(self, source):
        self.close()
        with self.lock:
            self.current = VideoInbox(self, source)
            return self.current

    def close(self, inbox=None):
        with self.lock:
            old = self.current
            if old is None or inbox is not None and inbox is not old:
                return
            self.current = None
            pending, old._pending = old._pending, None
            old._cancelled += int(pending is not None)

    def shutdown(self):
        """销毁时断开唤醒对象。外部继续持有旧入口也不持有控件。"""
        self.close()
        self.wake = None

    def schedule(self):
        # 只在锁内调用。连接明确排队，唤醒信号本身不持有帧。
        if self.active and not self.posted and self.current and self.current._pending is not None:
            self.posted = True
            self.wake.ready.emit()

    def activate(self, active):
        with self.lock:
            self.active = active
            self.schedule()

    def take(self):
        with self.lock:
            self.posted = False
            inbox = self.current
            if not self.active or not inbox or inbox._pending is None:
                return None
            frame, inbox._pending = inbox._pending, None
            inbox._taken += 1
            return frame
