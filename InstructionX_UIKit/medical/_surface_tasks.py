# -*- coding: utf-8 -*-
"""曲面工作单。每个测量层只运行一项计算，并保留最后一次新请求。"""

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal
from shiboken6 import isValid

from ._surface_geometry import SurfaceIndex, section
from .source import CancelToken, MedicalError


class _Channel(QObject):
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.token = None

    def stop(self):
        if self.token:
            self.token.cancel()


class _Work(QRunnable):
    def __init__(self, channel, mesh, result, ticket, graph, limit):
        super().__init__()
        self.channel, self.mesh, self.result = channel, mesh, result
        self.token, self.ticket = channel.token, ticket
        self.index, self.limit = graph, limit

    def run(self):
        try:
            self.token.check()
            if self.result["mode"] == "path":
                if self.index is None or self.index.mesh is not self.mesh:
                    self.index = SurfaceIndex(self.mesh, cancel=self.token, max_bytes=self.limit)
                path = self.index.path(*self.result["anchors"], cancel=self.token)
                size = float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum())
                self.result.update(value=size*self.result["scale"], path=path, reason="")
            else:
                if self.mesh.faces.nbytes*4 > self.limit:
                    raise MedicalError("surface.limit")
                lines = section(self.mesh, self.result["local"])
                length = float(np.linalg.norm(lines[:, 1]-lines[:, 0], axis=1).sum())
                self.result.update(segments=lines, value=length*self.result["scale"] if len(lines) else None,
                                   reason="" if len(lines) else "surface.no_section")
            self.token.check()
        except MedicalError as exc:
            self.result.update(reason=exc.code, value=None, segments=None, path=None)
        except (MemoryError, ValueError, ArithmeticError, IndexError):
            self.result.update(reason="surface.limit", value=None, segments=None, path=None)
        finally:
            if isValid(self.channel):
                self.channel.done.emit((self.ticket, self.result, self.index))


class SurfaceTasks(QObject):
    ready = Signal(object)

    def __init__(self, parent, limit):
        super().__init__(parent)
        self._limit = limit
        self._index = self._next = None
        self._channel = _Channel()
        self._channel.done.connect(self._receive, Qt.QueuedConnection)
        self.destroyed.connect(self._channel.stop)
        self._ticket = 0

    def clear(self, *, release=False):
        self._ticket += 1
        self._channel.stop()
        self._next = None
        if release:
            self._index = None

    def submit(self, mesh, reading):
        self.clear()
        if self._index is not None and self._index.mesh is not mesh:
            self._index = None
        self._next = mesh, dict(reading)
        self._start()

    def _start(self):
        if self._next is not None and self._channel.token is None:
            mesh, result = self._next
            self._next = None
            self._channel.token = CancelToken(30000)
            QThreadPool.globalInstance().start(_Work(self._channel, mesh, result, self._ticket,
                                                    self._index, self._limit))

    def _receive(self, payload):
        self._channel.token = None
        ticket, result, index = payload
        if ticket == self._ticket:
            self._index = index
            self.ready.emit(result)
        else:
            self._start()
