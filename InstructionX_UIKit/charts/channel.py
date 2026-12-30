# -*- coding: utf-8 -*-
"""原生视图与线程安全收件箱之间的合批连接。所有控件操作都在 GUI 线程。"""

from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns
from weakref import ref

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from shiboken6 import isValid

from . import frames
from .inbox import Inbox, footprint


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


@dataclass(slots=True)
class _Batch:
    """留存一次提交所需的自有数据，不保留包、借用回调或历史窗口链。"""

    changes: dict
    sequence: int
    stamp: int
    received: int
    frame: tuple | None = None
    append: tuple | None = None
    retired: dict | None = None
    size: int = 0
    rows: int = 0


def _basis(view, index):
    """防止程序从另一路改写可见版本后，以旧版本为基础的修订覆盖新数据。"""
    state = view._frames
    series = view._option["series"]
    indices = (i for i, _ in view._frame_targets()) if index is None else (index,)
    return tuple((i, state.source_generation(i), state.revisions.get(i),
                  state.sequences.get(i), id(series[i].get("data"))) for i in indices)


def _bytes(value):
    if isinstance(value, frames.NumericBuffer):
        return footprint(value.raw)
    return footprint(value)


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
        self._updates = self._retired = 0
        self._notified = 0
        self._visible_received = self._visible_stamp = self._visible_sequence = None
        self._paused = False
        self._request = None
        self._clear_history()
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
        weak = ref(self)

        def dispose(*_):
            channel = weak()
            if channel is not None:
                channel._paused = False
                channel._clear_history()
            inbox.reset(close=True)
        self.destroyed.connect(dispose)
        view._frames.channels.add(self)

    def status(self):
        status = self._inbox.status()
        received = self._last_received
        now = monotonic_ns()
        pending = self._pending
        count = pending.append[2] if pending and pending.append else 0
        status.update(commits=self._updates, problem=self._problem, stale=self._stale,
                      age_ns=None if received is None else max(0, now - received),
                      source_generation=self._epoch, paused=self._paused,
                      visible_sequence=self._visible_sequence, visible_sample_ns=self._visible_stamp,
                      visible_age_ns=None if self._visible_received is None else max(0, now-self._visible_received),
                      frozen_bytes=self._frozen_bytes, buffered_bytes=pending.size if pending else 0,
                      buffered_sequence=pending.sequence if pending else None,
                      buffered_rows=pending.rows if pending else 0,
                      retired_rows=self._retired, pending_retired_rows=count,
                      history_expired=bool(self._frozen_rows and pending and pending.append
                                           and (self._new_source or count >= self._frozen_rows)))
        return status

    def set_paused(self, paused):
        """在 GUI 线程冻结本通道的可见数据，继续消费采样。恢复时只提交最新完整窗口。"""
        if self._inbox.status()["closed"]:
            return
        paused = bool(paused)
        if paused == self._paused:
            return
        view = self._view()
        if view is None or not isValid(view) or self._epoch != view._frames.generation:
            self.close()
            return
        if paused and self._basis is None:
            self._basis = _basis(view, self._index)
            data = [view._option["series"][i].get("data", []) for i, *_ in self._basis]
            self._frozen_bytes = sum(_bytes(value) for value in data)
            if self._inbox.mode == "append":
                self._frozen_rows = len(data[0])
                self._new_source = self._index in view._frames.fresh_windows
        self._paused = paused
        if not paused:
            self._flush()

    def _clear_history(self):
        self._basis = self._pending = None
        self._frozen_bytes = self._frozen_rows = 0
        self._new_source = False

    def post(self, values, *, sequence, timestamp_ns=None, generation=None, release=None):
        """在采集线程复制或借用一批数据。只有成功进入队列才转移所有权。"""
        if not self._inbox.post(values, sequence=sequence, timestamp_ns=timestamp_ns,
                                generation=generation, release=release):
            return False
        with self._lock:
            if self._scheduled or self._request is not None or not self._active:
                return True
            self._scheduled = True
        try:
            self._wake.emit()
        except RuntimeError:
            self._inbox.reset(close=True)
        return True

    def close(self):
        """撤销在途数据和定时器，允许宿主继续查询末次状态。"""
        self._paused = False
        self._clear_history()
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
            if (self._stale_ms is not None and self._last_received is not None
                    and not self._inbox.status()["closed"]):
                self._timeout()

    def _timeout(self):
        left = self._stale_ms - self.status()["age_ns"] // 1_000_000
        if left > 0:
            self._age.start(int(left))
        elif not self._stale:
            self._stale = True
            self.stale_changed.emit(True)

    def _prepare(self, view, packets):
        last = packets[-1]
        index = self._index
        prior = self._pending
        state = view._frames
        batch = _Batch({}, last.sequence, last.stamp, last.received)
        if index is None:
            result = frames._transaction(view, last.payload, last.sequence, last.stamp)
            if not result:
                return None
            mapping, batch.frame = result
            options = view._option["series"]
            batch.changes = {i: (frames.snapshot_data(options[i], data),
                                 max(last.sequence, state.revisions.get(i, -1)+1))
                             for i, data in mapping.items()}
            return batch
        option = view._option["series"][index]
        if self._inbox.mode == "snapshot":
            if last.sequence <= state.revisions.get(index, -1):
                return state.reject("stale-revision")
            batch.changes[index] = frames.snapshot_data(option, last.payload), last.sequence
            return batch
        current, revision = (prior.changes[index] if prior else
                             (option.get("data", []), state.revisions.get(index, 0)))
        if self._inbox.mode == "append":
            previous = prior.sequence if prior else state.sequences.get(index)
            if previous is not None and previous + 1 != packets[0].sequence:
                return state.reject("missing-sequence")
            incoming = _join(packets)
            if not prior and index in state.fresh_windows:
                current = []
            from .quote_columns import structured
            candidate = frames.append_window(current, incoming, self._capacity, quote=structured(option))
            dropped = len(current) + len(incoming) - len(candidate)
            batch.rows = len(candidate)
            batch.changes[index] = candidate, revision + len(packets)
            batch.append = (index, last.sequence, dropped + (prior.append[2] if prior else 0))
            batch.retired = frames.retirement(view, index, current, incoming, dropped,
                                              prior.retired if prior else None)
            return batch
        if index in state.retained:
            return state.reject("snapshot-required")
        revisions = []
        for packet in packets:
            obj = packet.payload
            if not isinstance(obj, dict) or not {"base_revision", "revision", "patch"} <= obj.keys():
                raise ValueError("缺少修订版本或补丁")
            if frames.ordinal(obj["base_revision"], "base_revision") != revision:
                return state.reject("stale-revision")
            revision = frames.ordinal(obj["revision"], "revision", revision + 1)
            revisions.append(obj["patch"])
        stage = getattr(view, "_volume_sequence", None)
        if stage is not None and prior is None and option.get("type") in ("slice3D","volume3D","isosurface3D"):
            result = stage(index,current,revisions,revision)
            if result is not None:
                batch.changes = result
                return batch
        for patch in revisions:
            current = frames._revised(dict(option, data=current), patch)
        batch.changes[index] = current, revision
        return batch

    def _commit(self, view, packets):
        state = view._frames
        if self._basis is not None and self._basis != _basis(view, self._index):
            return state.reject("history-replaced")
        batch = self._prepare(view, packets) if packets else self._pending
        if not batch:
            return False
        if self._paused:
            return self._buffer(view,batch)
        return self._start(view,batch)

    def _buffer(self, view, batch):
        batch.size = sum(_bytes(data) for data, _ in batch.changes.values())
        if batch.size > self._inbox.byte_limit:
            return view._frames.reject("history-over-budget")
        self._pending = batch
        return True

    def _start(self, view, batch):
        return self._install_batch(view,batch)

    def _install_batch(self, view, batch):
        view._frames.apply(view, batch.changes, frame=batch.frame, append=batch.append,
                    patch=self._inbox.mode == "patch", retired=batch.retired)
        if batch.append:
            self._retired += batch.append[2]
        self._updates += 1
        self._visible_sequence = batch.sequence
        self._visible_stamp = batch.stamp
        self._visible_received = batch.received
        self._clear_history()
        return True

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
        active = self._request
        packets = self._inbox.drain() if active is None else []
        if active is not None or packets or (self._pending and not self._paused):
            reason = ""
            commits = self._updates
            try:
                outcome = self._commit(view, packets)
                if outcome is None:
                    return
                if not outcome:
                    reason = view._frames.reason
            except frames._IncompleteBlocks:
                reason = "incomplete-blocks"
            except (TypeError, ValueError, IndexError, OverflowError) as exc:
                reason = str(exc)
            finally:
                self._inbox.release(packets)
            if self._inbox.status()["closed"]:
                return
            if reason or not self._inbox.status()["resync"]:
                self._problem = reason
            if reason:
                if self._paused and self._inbox.mode == "snapshot":
                    self._pending = None
                else:
                    self._clear_history()
                if self._inbox.mode != "snapshot":
                    self._inbox.block()
                if active is not None and self._inbox.status()["pending"]:
                    self._retry.start(0)
                self.resync_requested.emit(self.status())
                return
            if packets or active is not None:
                self._last_received = packets[-1].received if packets else active.received
                if self._stale:
                    self._stale = False
                    self.stale_changed.emit(False)
                if self._stale_ms is not None and not self._inbox.status()["closed"]:
                    self._timeout()
            # 宿主可在断流恢复信号中同步解除暂停，内层刷新已报告同一次提交。
            # 在发信号之前记录序号，避免外层返回时再次通知。
            if (self._updates != commits and self._updates > self._notified
                    and not self._inbox.status()["closed"]):
                self._notified = self._updates
                self.applied.emit(self.status())
        elif not self._paused and self._basis is not None:
            self._clear_history()
        status = self._inbox.status()
        if status["closed"]:
            return
        if status["resync"] and not self._problem:
            self._problem = "missing-sequence"
            self.resync_requested.emit(self.status())
        elif status["pending"] and not self._scheduled:
            self._retry.start(0 if active is not None else 10)
