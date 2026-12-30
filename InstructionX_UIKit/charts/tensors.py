# -*- coding: utf-8 -*-
"""对称矩阵分解。仅更新发生变化的位置，避免连续帧中主轴反向。"""

import numpy as np


def symmetric(values, dim):
    """独立分量按上三角行序或二维对称顺序传入。"""
    a = np.asarray(values, float)
    if a.ndim != 2 or a.shape[1] != dim*(dim+1)//2 or not np.isfinite(a).all():
        raise ValueError("对称张量的分量数或数值无效")
    m = np.empty((len(a), dim, dim))
    i, j = np.triu_indices(dim)
    m[:, i, j] = m[:, j, i] = a
    return m


class Axes:
    def update(self, ids, tensors, *, tolerance=.025):
        if not 0 <= tolerance <= 1:
            raise ValueError("anisotropy 必须位于 [0,1]")
        n, dim = tensors.shape[:2]
        ids = np.asarray(ids)
        reuse = (getattr(self, "matrices", None) is not None and self.matrices.shape == tensors.shape
                 and np.array_equal(self.indices, ids))
        dirty = ((tensors != self.matrices).any(axis=(1,2)) if reuse else np.ones(n, bool))
        if not reuse:
            self.indices = ids.copy()
            self.values = np.empty((n, dim))
            self.directions = np.empty_like(tensors, dtype=float)
            self.matrices = tensors.copy()
        self.changed = np.flatnonzero(dirty)
        if len(self.changed):
            values, vec = np.linalg.eigh(tensors[dirty])
            order = np.argsort(-np.abs(values), axis=1, kind="stable")
            values = np.take_along_axis(values, order, axis=1)
            vec = np.take_along_axis(vec, order[:, None, :], axis=2)
            if reuse:
                dot = (vec*self.directions[dirty]).sum(axis=1)
            else:
                dot = np.take_along_axis(vec, np.abs(vec).argmax(axis=1, keepdims=True), axis=1)[:,0]
            vec *= np.where(dot < 0, -1, 1)[:, None, :]
            vec[:, :, -1] *= np.sign(np.linalg.det(vec))[:, None]
            self.values[dirty] = values
            self.directions[dirty] = vec
            self.matrices[dirty] = tensors[dirty]
        delta = np.abs(self.values[:, :, None] - self.values[:, None, :])
        diag = np.arange(dim)
        delta[:, diag, diag] = np.inf
        scale = np.max(np.abs(self.values), axis=1)
        self.defined = np.min(delta, axis=2) > tolerance*scale[:, None]
        return self
