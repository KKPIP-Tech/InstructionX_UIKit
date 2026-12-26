# -*- coding: utf-8 -*-
"""在当前可见的曲面分区上提前准备拾取索引。相机和几何更新不等候线程池。"""

from concurrent.futures import CancelledError
from threading import Event
from weakref import ref

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer

from .._reply import ui_reply
from .mesh_geometry import FaceIndex


class _Source:
    def __init__(self, mesh):
        self.mesh = mesh


class _Build(QRunnable):
    def __init__(self, source, stop, reply):
        super().__init__()
        self.source = ref(source)
        self.stop, self.reply = stop, reply

    def run(self):
        index = None
        try:
            source = self.source()
            if source is not None and not self.stop.is_set():
                index = FaceIndex(source.mesh, stop=self.stop)
        except (CancelledError, ValueError, MemoryError, ArithmeticError):
            pass
        finally:
            self.reply(self.stop, None if self.stop.is_set() else index)


class PickPreparation(QObject):
    """一个视口只启动一项计算。排队中的工作不保留换源前的几何或窗口。"""

    def __init__(self, owner):
        super().__init__(owner)
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.setInterval(120)
        self._idle.timeout.connect(self._start)
        self._source = self._active = None
        self._failed = set()
        self._reply = ui_reply(self._finish)
        owner.destroyed.connect(self.cancel)

    def cancel(self):
        self._idle.stop()
        self._failed.clear()
        self._source = None
        if self._active is not None:
            self._active.set()

    def request(self):
        owner = self.parent()
        if (not owner._running() or owner._style == "points" or not owner._feed.display):
            self.cancel()
            return
        if self._source is not None:
            if self._current(self._source.mesh):
                return
            self.cancel()
        # 连续替换同一分区时只在稳定后准备，不影响当前输入及绘制。
        self._failed.clear()
        self._idle.start()

    def _current(self, mesh):
        owner = self.parent()
        key = mesh.partition
        part = owner._feed.display.get(key)
        return (part is not None and part.mesh is mesh and key not in owner._indices
                and owner._visible[key] and owner._alpha[key] > 0.
                and owner.can_measure_between(key, key))

    def _start(self):
        owner = self.parent()
        if (self._active is not None or not owner._running() or owner._style == "points"
                or self._idle.isActive()):
            return
        # 排序向量、两级边界及索引的保守常驻上限。小网格在点选时按需生成。
        budget = min(64 << 20, owner._feed.max_bytes//4)
        budget -= sum(10*len(index.order) for index in owner._indices.values())
        for key, part in owner._feed.display.items():
            mesh = part.mesh
            if (key in self._failed or mesh.faces is None or not 65536 <= len(mesh.faces) <= budget//10
                    or not self._current(mesh)):
                continue
            self._active = Event()
            self._source = _Source(mesh)
            QThreadPool.globalInstance().start(_Build(self._source, self._active, self._reply), -1)
            return

    def _finish(self, stop, index):
        source = self._source
        self._active = self._source = None
        if source is not None and not stop.is_set() and self._current(source.mesh):
            key = source.mesh.partition
            if index is not None and index.mesh is source.mesh:
                self.parent()._indices[key] = index
            else:
                self._failed.add(key)
        self._start()
