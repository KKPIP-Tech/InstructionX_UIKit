# -*- coding: utf-8 -*-
"""HIS 显示快照与跳号处理。切源只能由宿主主动完成，时钟为本机单调纳秒。"""

from collections.abc import Mapping
from time import monotonic_ns

from PySide6.QtCore import QObject, Qt, QTimer, Signal

from .documents import DisplayEvent
from .models import DocumentRef
from .source import MedicalError


class DisplayFeed(QObject):
    """接收端只保留最后一个可核验快照和待补版本上界，不接入任何服务。"""

    changed = Signal()
    snapshot = Signal(object)

    def __init__(self, parent, validate):
        super().__init__(parent)
        self._validate = validate
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._check)
        self._current = None
        self.state = "empty"
        self.awaiting = None
        self.serial = 0

    @property
    def current(self):
        return self._current

    def status(self):
        return dict(ref=self._current.ref if self._current is not None else None, state=self.state,
                    awaiting=self.awaiting, serial=self.serial)

    def _validated(self, event):
        if (not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef)
                or not isinstance(event.values, Mapping) or event.full is not True or
                any(v is not None and (type(v) is not int or v < 0)
                    for v in (event.timestamp_ns, event.expires_ns))):
            raise MedicalError("event.snapshot")
        self._validate(event.values)
        return event

    def reset(self, event):
        if event is not None:
            self._validated(event)
        self._install(event)

    def _install(self, event):
        self._timer.stop()
        self._current = event
        self.awaiting = None
        self.serial += 1
        self.state = "empty" if event is None else "valid" if event.quality == "valid" else "offline"
        if self.state == "valid" and not self._schedule():
            self.state = "expired"
        self.changed.emit()

    def _schedule(self):
        end = self._current.expires_ns
        if end is not None:
            delay = (end-monotonic_ns()+999999)//1000000
            if delay <= 0:
                return False
            self._timer.start(min(2_000_000_000, delay))
        return True

    def _check(self):
        if self.state == "valid" and not self._schedule():
            self._restrict("expired")

    def _restrict(self, state, revision=None):
        self._timer.stop()
        self.serial += 1
        self.state = state
        self.awaiting = revision
        current = self.serial
        self.changed.emit()
        if current == self.serial:
            self.snapshot.emit(self.status())

    def disconnect_source(self):
        if self._current and self.state != "offline":
            self._restrict("offline", self.awaiting)

    def ready(self):
        if self.state != "valid":
            return False
        stamp = self._current.expires_ns
        if stamp is not None and stamp <= monotonic_ns():
            self._restrict("expired")
            return False
        return True

    def apply(self, event):
        if (not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef)
                or not isinstance(event.values, Mapping) or type(event.full) is not bool):
            raise MedicalError("event.snapshot")
        before = self._current
        if (not before or event.ref.token != before.ref.token or before.ref.key != event.ref.key or
                event.ref.revision <= before.ref.revision or
                self.awaiting is not None and event.ref.revision < self.awaiting):
            return False
        if not event.full and (not self.ready() or event.ref.revision != before.ref.revision+1):
            if self.awaiting != event.ref.revision:
                self._restrict("gap", event.ref.revision)
            return False
        self._install(self._validated(event.merge(before)))
        return True
