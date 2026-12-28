# -*- coding: utf-8 -*-
"""三维通道的等值面数值准备。界面线程只派发不可变输入和接收完整结果。"""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic_ns
from weakref import ref

from ..channel import DataChannel, _basis
from . import isosurfaces
from .geometry import empty
from .volume_data import Volume


_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="chart-iso")
_SLOTS = BoundedSemaphore(2)
_KEYS = ("threshold","levels","inside","cap","clipBox","clipPlane","maxTriangles",
         "blockSize","flatShading")


class _Changes(dict):
    """与一次原子提交绑定的计算结果，不放入公开选项。"""


def _compute(tasks):
    started = monotonic_ns()
    volumes, results = {}, {}
    for index, source, opt, old, touched in tasks:
        if id(source) not in volumes:
            volumes[id(source)] = Volume(source,previous=old.get("volume"),touched=touched)
        results[index] = isosurfaces._prepare(volumes[id(source)],opt,old)
    return results, monotonic_ns()-started


def _release(_future):
    _SLOTS.release()


def _tasks(view, changes):
    tasks = []
    for obj in view._objects:
        if obj.kind != "isosurface3D":
            continue
        source = obj.meta.get("sourceIndex",obj.index)
        if source not in changes or empty(changes[source][0]):
            continue
        item = view._option["series"][obj.index]
        opt = {k:item[k] for k in _KEYS if k in item}
        old = {k:obj.meta[k] for k in ("volume","tiles","meshKey") if k in obj.meta}
        touched = getattr(changes,"blocks",{}).get(source)
        tasks.append((obj.index, changes[source][0], opt, old, touched))
    return tasks


class SurfaceChannel(DataChannel):
    """每通道最多一个在途任务。等待期间只在原收件箱排队，保持增量序号连续。"""

    def __init__(self, view, **kwargs):
        super().__init__(view, **kwargs)
        self._future = self._request = self._base = self._options = None
        self._started = self._completed = self._cancelled = self._duration = 0
        self._suspended = False
        weak = ref(self)

        def cleanup(*_):
            channel = weak()
            if channel is not None:
                channel._cancel()
        self.destroyed.connect(cleanup)

    def status(self):
        status = super().status()
        status.update(preparing=self._request is not None, jobs_started=self._started,
                      jobs_completed=self._completed, jobs_discarded=self._cancelled,
                      last_prepare_ns=self._duration)
        return status

    def _cancel(self):
        if self._request is not None:
            self._cancelled += 1
        if self._future is not None:
            self._future.cancel()
        self._future = self._request = self._base = self._options = None

    def close(self):
        self._cancel()
        super().close()

    def set_active(self, active):
        if not active and self._request is not None:
            self._suspended = True
        super().set_active(active)

    def _start(self, view, batch):
        tasks = _tasks(view, batch.changes)
        if not tasks:
            return self._install_batch(view, batch)
        self._request = batch
        self._base = _basis(view, self._index)
        self._options = tuple(view._option["series"][index] for index,*_ in tasks)
        if _SLOTS.acquire(blocking=False):
            try:
                self._future = _EXECUTOR.submit(_compute, tasks)
            except RuntimeError:
                _SLOTS.release()
                self._cancel()
                return view._frames.reject("worker-unavailable")
            self._future.add_done_callback(_release)
            self._started += 1
        self._retry.start(2 if self._future is not None else 5)
        return None

    def _commit(self, view, packets):
        if self._request is None:
            return super()._commit(view, packets)
        future, batch = self._future, self._request
        if future is not None and not future.done():
            self._retry.start(2)
            return None
        if self._base != _basis(view, self._index):
            self._cancel()
            return view._frames.reject("history-replaced")
        newer = self._inbox.mode == "snapshot" and self._inbox.status()["pending"]
        if newer and (self._suspended or self._paused or future is None):
            self._cancel()
            self._suspended = False
            self._retry.start(0)
            return None
        self._suspended = False
        current = tuple(view._option["series"][index] for index,*_ in _tasks(view,batch.changes))
        same = len(current)==len(self._options) and all(a is b for a,b in zip(self._options,current))
        if future is None or not same:
            if future is not None:
                self._cancel()
            return self._start(view,batch)
        self._future = self._request = self._base = self._options = None
        try:
            results,self._duration = future.result()
        except Exception as error:
            self._cancelled += 1
            raise ValueError(f"等值面计算失败 {error}") from error
        self._completed += 1
        if self._paused:
            return self._buffer(view,batch)
        if not hasattr(batch.changes,"blocks"):
            batch.changes = _Changes(batch.changes)
        batch.changes.prepared = results
        return self._install_batch(view,batch)
