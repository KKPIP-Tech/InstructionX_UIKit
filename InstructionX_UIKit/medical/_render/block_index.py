# -*- coding: utf-8 -*-
"""三维射线的保守极值分块。每块包括三线性插值需要的相邻边界。"""

from threading import Event
from weakref import ref

import numpy as np
from PySide6.QtCore import QObject, QRunnable, QThreadPool

from .._reply import ui_reply


EDGE = 8
MAX_BYTES = 4 << 20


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


def build(data, stop):
    """按层组提取各块的上下界，不生成体数据副本。原始上下界保留输入精度。"""
    shape = shape_for(data)
    if shape is None:
        return None
    edge = edge_for(data)
    bounds = np.empty((*shape, 2), dtype=data.dtype)
    for k in range(shape[0]):
        if stop.is_set():
            return None
        planes = data[max(0, k*edge-1):(k+1)*edge+1]
        for side, op in enumerate((np.minimum, np.maximum)):
            values = op.reduce(planes, axis=0)
            for axis in (0, 1):
                # 半开核心区间加左右各一列。首末块限制在原件内。
                indices = np.arange(0, values.shape[axis], edge)
                sub = op.reduceat(values, indices, axis=axis)
                sub = op(sub, values.take((indices-1).clip(min=0), axis=axis))
                values = op(sub, values.take((indices+edge).clip(max=values.shape[axis]-1), axis=axis))
            bounds[k, :, :, side] = values
    if data.dtype.kind == 'f' and not np.isfinite(bounds).all():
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
