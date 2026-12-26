# -*- coding: utf-8 -*-
"""三维射线的保守极值分块。每块包括三线性插值需要的相邻边界。"""

from threading import Event
from weakref import ref

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QThreadPool

from .._reply import ui_reply


EDGE = 8
MAX_BYTES = 4 << 20
_BATCH_BYTES = 8 << 20


def edge_for(data):
    """优先用八体素细块，体积过大时保持粗块的固定预算。"""
    if data.dtype.kind == 'f':
        # 浮点体只用屏幕分区，粗块减少每次相机变化的投影负担。
        return 16
    cells = 1
    for n in data.shape:
        cells *= (n+EDGE-1)//EDGE
    return EDGE if cells*4 <= MAX_BYTES else EDGE*2


def shape_for(data):
    """只处理可直接使用原码值的规则体，过大或过小都沿用逐点采样。"""
    integer = data.dtype.kind in 'iu' and data.itemsize <= 2
    floating = data.dtype == np.float32
    if data.ndim != 3 or not (integer or floating) or data.size < 1 << 20:
        return None
    edge = edge_for(data)
    shape = tuple((n+edge-1)//edge for n in data.shape)
    return shape if np.prod(shape)*(8 if floating else 4) <= MAX_BYTES else None


def _adjacent(op, blocks, data, edge):
    """每个核心区间两端各外扩一个体素，数据边缘不越界。"""
    left = data[edge-1:len(data)-1:edge]
    right = data[edge::edge]
    op(blocks[1:], left, out=blocks[1:])
    op(blocks[:len(right)], right, out=blocks[:len(right)])


def build(data, stop):
    """在有界临时空间内分批归并深度，减少连续绘制时工作线程等待解释器的次数。"""
    shape = shape_for(data)
    if shape is None or stop.is_set():
        return None
    edge = edge_for(data)
    bounds = np.empty((*shape, 2), dtype=data.dtype)
    # 最多暂存 16 张归并结果。大切片保留逐组处理，不复制原始体。
    plane_bytes = data.shape[1]*data.shape[2]*data.itemsize
    batch = max(1, min(16, _BATCH_BYTES//plane_bytes))
    rows, columns = (np.arange(0, n, edge) for n in data.shape[1:])
    for k in range(0, shape[0], batch):
        count = min(batch, shape[0]-k)
        z = k*edge
        planes = data[z:z+count*edge]
        for side, op in enumerate((np.minimum, np.maximum)):
            if stop.is_set():
                return None
            if len(planes) == count*edge:
                values = op.reduce(planes.reshape(count, edge, *data.shape[1:]), axis=1)
            else:
                values = op.reduceat(planes, np.arange(0, len(planes), edge), axis=0)
            _adjacent(op, values, planes, edge)
            if z:
                op(values[0], data[z-1], out=values[0])
            if z+len(planes) < len(data):
                op(values[-1], data[z+len(planes)], out=values[-1])
            for axis, indices in enumerate((rows, columns), 1):
                if axis == 1 and values.shape[1] % edge == 0:
                    sub = op.reduce(values.reshape(count, -1, edge, values.shape[2]), axis=2)
                else:
                    sub = op.reduceat(values, indices, axis=axis)
                _adjacent(op, sub.swapaxes(0, axis), values.swapaxes(0, axis), edge)
                values = sub
            bounds[k:k+count, :, :, side] = values
    if stop.is_set() or (data.dtype.kind == 'f' and not np.isfinite(bounds).all()):
        return None
    bounds.flags.writeable = False
    return bounds


class _Work(QRunnable):
    def __init__(self, grid, stop, reply):
        super().__init__()
        # 等待全局线程池调度时不延长旧来源的寿命。
        self.data = ref(grid.volume.voxels)
        self.stop, self.reply = stop, reply

    def run(self):
        try:
            data = self.data()
            result = None if self.stop.is_set() or data is None else build(data, self.stop)
        except (MemoryError, ArithmeticError, ValueError):
            result = None
        self.reply(self.stop, None if self.stop.is_set() else result)


class BlockIndex(QObject):
    """每视口至多一个在途计算和一个待替换请求。老任务完成后才启动新任务。"""

    def __init__(self, owner):
        super().__init__(owner)
        self._pending = self._active = None
        self._reply = ui_reply(self._done)
        owner.destroyed.connect(self.cancel)

    def cancel(self):
        self._pending = None
        self.suspend()

    def suspend(self):
        """保留当前网格的需求，停止后台计算。"""
        if self._active is not None:
            self._active.set()

    def request(self, grid, allowance=MAX_BYTES):
        self.cancel()
        if grid is None or self.parent().backend != "rhi":
            return
        shape = shape_for(grid.volume.voxels)
        block_bytes = 8 if grid.volume.voxels.dtype.kind == 'f' else 4
        if shape and np.prod(shape)*block_bytes <= allowance:
            self._pending = grid
            self.resume()

    def resume(self):
        """只在需要呈现三维视口时计算，取消中的任务交由完成通知串行接续。"""
        if (self._pending is not None and self._active is None
                and self.parent().backend == "rhi" and self.parent()._running()):
            self._active = Event()
            QThreadPool.globalInstance().start(_Work(self._pending, self._active, self._reply))

    def _done(self, stop, bounds):
        owner = self.parent()
        self._active = None
        if not stop.is_set():
            if self._pending is owner._grid and bounds is not None:
                self._pending.bounds = bounds
                owner._refresh()
            self._pending = None
        self.resume()
