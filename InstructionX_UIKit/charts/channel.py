# -*- coding: utf-8 -*-
"""原生视图与线程安全收件箱之间的合批连接。所有控件操作都在 GUI 线程。"""

from threading import Lock
from time import monotonic_ns
from weakref import ref

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from shiboken6 import isValid

from . import frames
from .inbox import Inbox


def _join(packets):
    rows = [frames.rows(p.payload) for p in packets]
    if any(not len(r) for r in rows):
        raise ValueError("空追加批次")
    if any(isinstance(r, np.ndarray) for r in rows):
        arrays = [np.asarray(r) for r in rows]
        if any(a.dtype != arrays[0].dtype for a in arrays):
            raise ValueError("追加批次的类型不一致")
        return np.concatenate(arrays, axis=0)
    return [row for batch in rows for row in batch]


class DataChannel(QObject):
    """整帧可覆盖待处理快照；追加和修订按连续序号组装后只绘制一次。"""

    _wake = Signal()
    resync_requested = Signal(object)
    applied = Signal(object)
    stale_changed = Signal(bool)

    def __init__(self, view, *, series, mode, capacity, stale_ms, **options):
        if mode != "snapshot" and series is None:
            raise ValueError("增量通道需要指定系列")
        self._index = None if series is None else frames._index(view, series)
        if series is not None and self._index is None:
            raise ValueError("目标系列不存在")
        if mode == "append":
            configured = view._option["series"][self._index].get("capacity")
            capacity = frames.ordinal(configured if capacity is None else capacity, "capacity", 1)
        if stale_ms is not None:
            stale_ms = frames.ordinal(stale_ms, "stale_ms", 1)
        inbox = Inbox(mode=mode, **options)
        super().__init__(view)
        self._inbox = inbox
        self._view = ref(view)
        self._capacity = capacity
        self._stale_ms = stale_ms
        self._last_received = None
        self._stale = False
        self._problem = ""
        self._updates = 0
        self._epoch = view._frames.generation
        self._scheduled = False
        self._active = view._ui_active
        self._lock = Lock()
        self._wake.connect(self._flush, Qt.QueuedConnection)
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self._flush)
        self._age = QTimer(self)
        self._age.setSingleShot(True)
        self._age.timeout.connect(self._timeout)
        self.destroyed.connect(lambda *_: inbox.reset(close=True))
        view._frames.channels.add(self)

    def status(self):
        status = self._inbox.status()
        received = self._last_received
        status.update(commits=self._updates, problem=self._problem, stale=self._stale,
                      age_ns=None if received is None else max(0, monotonic_ns() - received))
        return status

    def post(self, values, *, sequence, timestamp_ns=None, generation=None, release=None):
        """在采集线程复制或借用一批数据。只有成功进入队列才转移所有权。"""
        if not self._inbox.post(values, sequence=sequence, timestamp_ns=timestamp_ns,
                                generation=generation, release=release):
            return False
        with self._lock:
            if self._scheduled or not self._active:
                return True
            self._scheduled = True
        try:
            self._wake.emit()
        except RuntimeError:
            self._inbox.reset(close=True)
        return True

    def close(self):
        """撤销在途数据和定时器，允许宿主继续查询末次状态。"""
        self._inbox.reset(close=True)
        with self._lock:
            self._active = False
        view = self._view()
        if view is not None and isValid(view):
            view._frames.channels.discard(self)
        if isValid(self):
            self._retry.stop()
            self._age.stop()
            self.deleteLater()

    def set_active(self, active):
        with self._lock:
            changed = self._active != active
            self._active = active
        if not active:
            self._retry.stop()
            self._age.stop()
        elif changed:
            self._flush()
            if self._stale_ms is not None and self._last_received is not None:
                self._timeout()

    def _timeout(self):
        left = self._stale_ms - self.status()["age_ns"] // 1_000_000
        if left > 0:
            self._age.start(int(left))
        elif not self._stale:
            self._stale = True
            self.stale_changed.emit(True)

    def _commit(self, view, packets):
        last = packets[-1]
        index = self._index
        if index is None:
            return frames.submit(view, last.payload, last.sequence, last.stamp)
        state = view._frames
        option = view._option["series"][index]
        revision = state.revisions.get(index, 0)
        if self._inbox.mode == "snapshot":
            if last.sequence <= state.revisions.get(index, -1):
                return state.reject("stale-revision")
            return state.apply(view, {index: (frames.owned(last.payload), last.sequence)})
        current = option.get("data", [])
        if self._inbox.mode == "append":
            start = packets[0].sequence
            if index in state.sequences and state.sequences[index] + 1 != start:
                return state.reject("missing-sequence")
            batch = _join(packets)
            if index in state.fresh_windows:
                current = []
            from .quote_columns import structured
            candidate = frames.append_window(current, batch, self._capacity, quote=structured(option))
            dropped = len(current) + len(batch) - len(candidate)
            return state.apply(view, {index: (candidate, revision + len(packets))},
                               append=(index, last.sequence, dropped),
                               retired=frames.retirement(view, index, current, batch, dropped))
        if index in state.retained:
            return state.reject("snapshot-required")
        for packet in packets:
            obj = packet.payload
            if not isinstance(obj, dict) or not {"base_revision", "revision", "patch"} <= obj.keys():
                raise ValueError("缺少修订版本或补丁")
            if frames.ordinal(obj["base_revision"], "base_revision") != revision:
                return state.reject("stale-revision")
            revision = frames.ordinal(obj["revision"], "revision", revision + 1)
            current = frames._revised(dict(option,data=current), obj["patch"])
        return state.apply(view, {index: (current, revision)}, patch=True)

    @Slot()
    def _flush(self):
        with self._lock:
            self._scheduled = False
            if not self._active:
                return
        view = self._view()
        if view is None or not isValid(view) or self._epoch != view._frames.generation:
            self.close()
            return
        packets = self._inbox.drain()
        if packets:
            reason = ""
            try:
                if not self._commit(view, packets):
                    reason = view._frames.reason
            except (TypeError, ValueError, IndexError, OverflowError) as exc:
                reason = str(exc)
            finally:
                self._inbox.release(packets)
            if self._inbox.status()["closed"]:
                return
            self._problem = reason
            if reason:
                if self._inbox.mode != "snapshot":
                    self._inbox.block()
                self.resync_requested.emit(self.status())
                return
            self._updates += 1
            self._last_received = packets[-1].received
            if self._stale:
                self._stale = False
                self.stale_changed.emit(False)
            if self._stale_ms is not None:
                self._timeout()
            self.applied.emit(self.status())
        status = self._inbox.status()
        if status["closed"]:
            return
        if status["resync"] and not self._problem:
            self._problem = "missing-sequence"
            self.resync_requested.emit(self.status())
        elif status["pending"] and not self._scheduled:
            self._retry.start(10)
