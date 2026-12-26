# -*- coding: utf-8 -*-
"""读数和电极各自的最新快照、独立时限及固定容量的跨线程入口。"""

from collections.abc import Mapping
from threading import Lock
from time import monotonic_ns

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot

from .documents import DisplayEvent
from .models import DocumentRef
from .source import MedicalError
from ._source import SourceToken


def _valid(event, validate):
    if (not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef)
            or not isinstance(event.values, Mapping) or event.full is not True
            or type(event.ref.revision) is not int or not isinstance(event.ref.key, str)
            or event.quality not in ("valid", "missing", "invalid", "offline", "intermittent", "unknown")
            or any(n is not None and (type(n) is not int or n < 0)
                   for n in (event.timestamp_ns,event.expires_ns))
            or event.expires_ns is not None and event.timestamp_ns is not None
            and event.expires_ns < event.timestamp_ns):
        raise MedicalError("reading.snapshot")
    validate(event)


class _Mailbox:
    """只保存每键最新完整事件。换源后，旧入口永远不能向新的窗口发布。"""

    def __init__(self):
        self.lock = Lock()
        self.closed = True
        self.epoch = 0
        self.pending = {}
        self.wake = None

    def close(self):
        with self.lock:
            self.closed = True
            self.epoch += 1
            self.pending.clear()
            self.wake = None

    def bind(self, token, keys, validate, wake):
        with self.lock:
            self.closed = token is None
            self.epoch += 1
            epoch = self.epoch
            self.pending.clear()
            self.coalesced = 0
            self.wake = wake

        def submit(event):
            if (not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef)
                    or event.ref.token != token or event.ref.key not in keys):
                return False
            _valid(event, validate)
            with self.lock:
                if self.closed or epoch != self.epoch:
                    return False
                key = event.ref.key
                if key in self.pending:
                    if self.pending[key].ref.revision >= event.ref.revision:
                        return False
                    self.coalesced += 1
                notify = not self.pending
                self.pending[key] = event
                if notify:
                    try:
                        self.wake.emit()
                    except RuntimeError:
                        self.pending.clear()
                        self.closed = True
                        return False
                return True
        return submit

    def take(self):
        with self.lock:
            items = tuple(self.pending.values())
            self.pending.clear()
            return items


class Readings(QObject):
    """运行于界面线程的状态表。冻结只锁观看快照，输入和过期检查独立继续。"""

    changed = Signal()
    queued = Signal()

    def __init__(self, parent, validate, *, clock=None, capacity=512):
        super().__init__(parent)
        if type(capacity) is not int or capacity < 1:
            raise MedicalError("reading.limit")
        self.clock = clock or monotonic_ns
        self._validate = validate
        self._capacity = capacity
        self._box = _Mailbox()
        self.destroyed.connect(self._box.close)
        self.queued.connect(self.drain, Qt.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.check)
        self.serial = 0
        self.active = False
        self.reset(None, ())

    def reset(self, token, keys, events=()):
        keys = tuple(keys)
        if (token is not None and not isinstance(token, SourceToken) or token is None and keys
                or len(keys) > self._capacity or not all(isinstance(k,str) and k for k in keys)
                or len(set(keys)) != len(keys)):
            raise MedicalError("reading.keys")
        initial = dict.fromkeys(keys)
        for event in events:
            _valid(event, self._validate)
            if event.ref.token != token or event.ref.key not in initial or initial[event.ref.key] is not None:
                raise MedicalError("reading.source")
            initial[event.ref.key] = event
        self.timer.stop()
        self.token = token
        self.receive = self._box.bind(token, frozenset(keys), self._validate, self.queued)
        self.latest = initial
        self.offline = set()
        self.frozen = self.locked = self.frozen_ns = None
        self._update(self.clock())

    @property
    def display(self):
        return self.latest if self.frozen is None else self.frozen

    def _state(self, key, now):
        event = self.latest[key]
        if key in self.offline:
            return "offline"
        if event is None:
            return "waiting"
        if event.quality == "offline":
            return "offline"
        if event.expires_ns is not None and event.expires_ns <= now:
            return "expired"
        return event.quality

    def visible_states(self):
        if self.locked is not None:
            return self.locked
        now = self.clock()
        return {k: self._state(k, now) for k in self.latest}

    def _schedule(self, now):
        self.timer.stop()
        if self.active:
            expiry = min((e.expires_ns for key,e in self.latest.items() if e is not None
                          and e.expires_ns is not None and e.expires_ns > now and key not in self.offline
                          and e.quality != "offline"), default=None)
            if expiry is not None:
                self.timer.start(min(2_000_000_000, (expiry-now+999_999)//1_000_000))

    def _update(self, now):
        self.states = {key:self._state(key, now) for key in self.latest}
        self._schedule(now)
        self.serial += 1
        self.changed.emit()

    def check(self):
        now = self.clock()
        if any(state != self._state(k, now) for k,state in self.states.items()):
            self._update(now)
        elif not self.timer.isActive():
            self._schedule(now)

    def set_active(self, enabled):
        self.active = bool(enabled)
        if self.active:
            self.check()
        else:
            self.timer.stop()

    def status(self, key):
        if key not in self.latest:
            raise MedicalError("reading.key")
        now = self.clock()
        event = self.display[key]
        last = self.latest[key]
        state = self._state(key, now)
        shown = state if self.locked is None else self.locked[key]
        return dict(key=key, token=self.token, ref=event.ref if event else None,
                    latest=last.ref if last else None, input=state, state=shown,
                    frozen=self.frozen is not None, frozen_ns=self.frozen_ns, serial=self.serial,
                    timestamp_ns=event.timestamp_ns if event else None, expires_ns=event.expires_ns if event else None,
                    skipped=self._box.coalesced)

    def update_events(self, events):
        changed = {}
        for event in events:
            if not isinstance(event, DisplayEvent) or not isinstance(event.ref, DocumentRef):
                raise MedicalError("reading.snapshot")
            ref = event.ref
            if ref.token != self.token or ref.key not in self.latest:
                continue
            _valid(event, self._validate)
            before = changed.get(ref.key) or self.latest[ref.key]
            if before is not None and (before.ref.revision >= ref.revision or
                    before.timestamp_ns is not None and event.timestamp_ns is not None
                    and event.timestamp_ns < before.timestamp_ns):
                continue
            changed[ref.key] = event
        if changed:
            self.latest.update(changed)
            self.offline.difference_update(changed)
            self._update(self.clock())
        return len(changed)

    @Slot()
    def drain(self):
        self.update_events(self._box.take())

    def disconnect_source(self, key=None):
        if key is not None and key not in self.latest:
            raise MedicalError("reading.key")
        # 显式失联构成发布屏障。更早排队的快照先计入版本，不能在失联后自行恢复。
        token = self.token
        self.drain()
        if self.token != token:
            return
        self.offline.update(self.latest if key is None else (key,))
        self._update(self.clock())

    def freeze(self):
        if self.frozen is None and self.latest:
            now = self.clock()
            self.frozen = dict(self.latest)
            self.frozen_ns = now
            self.locked = {k:self._state(k,now) for k in self.latest}
            self._update(now)

    def follow_latest(self):
        self.drain()
        if self.frozen is not None:
            self.frozen = self.locked = self.frozen_ns = None
            self._update(self.clock())
