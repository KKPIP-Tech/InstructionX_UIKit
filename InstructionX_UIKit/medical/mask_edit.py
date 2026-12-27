# -*- coding: utf-8 -*-
"""局部标签差异、源修订和有界撤销。未触及的体素不进入补丁。"""

from collections import deque
from dataclasses import dataclass, replace

import numpy as np

from .documents import FrameRef
from .masks import Segmentation
from .models import DocumentRef, readonly
from .source import MedicalError


@dataclass(frozen=True, slots=True, eq=False)
class MaskPatch:
    """半开范围按列、行、层；索引按原掩膜 C 连续顺序展平。"""

    ref: DocumentRef
    revision: int
    segment: int
    bounds: tuple
    indices: np.ndarray
    before: np.ndarray
    after: np.ndarray
    action: str = "paint"

    def __post_init__(self):
        indices = readonly(self.indices, dtype=np.int64, ndim=1)
        before, after = (readonly(a, ndim=1) for a in (self.before, self.after))
        if (not isinstance(self.ref, DocumentRef) or type(self.revision) is not int or self.revision <= 0
                or not len(indices) or before.shape != after.shape or indices.shape != before.shape
                or before.dtype != after.dtype or indices[0] < 0 or np.any(np.diff(indices) <= 0)):
            raise MedicalError("mask.patch")
        object.__setattr__(self, "indices", indices)
        object.__setattr__(self, "before", before)
        object.__setattr__(self, "after", after)
        object.__setattr__(self, "bounds", tuple(tuple(p) for p in self.bounds))

    @property
    def nbytes(self):
        """差异数组字节数。"""
        return self.indices.nbytes+self.before.nbytes+self.after.nbytes


class MaskEdits:
    """仅对一个不可变掩膜建立编辑副本。工作集和历史分别限额。"""

    def __init__(self, mask, *, capacity=512 << 20, history_bytes=32 << 20, history=128):
        if (not isinstance(mask, Segmentation) or any(type(x) is not int or x < 1 for x in
                (capacity, history_bytes, history)) or history > 4096):
            raise MedicalError("mask.capacity")
        codes = {s.number for s in mask.segments}
        if mask.background is not None:
            codes.discard(mask.background)
        if not codes:
            raise MedicalError("mask.segment")
        highest = (max(*codes, mask.background or 0) if mask.kind == "label" else mask.maximum)
        dtype = np.uint16 if highest > 255 else np.uint8
        if mask.samples.size*np.dtype(dtype).itemsize > capacity:
            raise MedicalError("mask.capacity")
        self._mask, self._codes = mask, frozenset(codes)
        self._data = np.array(mask.samples, dtype=dtype, copy=True, order="C")
        if self._data.ndim == 2:
            self._data = self._data[None]
        self._revision = mask.grid.ref.revision
        self._before, self._after = deque(), deque()
        self._history, self._bytes, self._limit = history, 0, history_bytes
        self._dirty = deque(maxlen=128)

    @property
    def mask(self):
        """未修改的只读来源。"""
        return self._mask

    @property
    def revision(self):
        """包含撤销和重做的单调修订。"""
        return self._revision

    @property
    def segments(self):
        """可编辑编号，不含背景。"""
        return self._codes

    def state(self):
        """报告历史、数据和字节预算。"""
        return dict(revision=self._revision, undo=len(self._before), redo=len(self._after),
                    bytes=self._bytes, capacity=self._limit, working_bytes=self._data.nbytes)

    def snapshot(self):
        """生成本次编辑的不可变快照，保留原始标定、来源帧和分数上限。"""
        source = self.mask.grid
        ref = replace(source.ref, revision=self._revision)
        if isinstance(source, FrameRef):
            grid = replace(source, ref=ref, pixels=self._data[0], bits=self._data.itemsize*8)
        else:
            grid = replace(source, ref=ref, voxels=self._data)
        return replace(self.mask, grid=grid)

    def statistics(self, segment):
        """在当前整份编辑网格而非显示采样上计算。"""
        result = self.mask._statistics(segment, self._data)
        result["revision"] = self._revision
        return result

    def value(self, xyz):
        """读取当前掩膜的零基整数坐标。"""
        x, y, z = xyz
        if any(type(i) is not int or not 0 <= i < n for i, n in zip((x, y, z), self._data.shape[::-1])):
            raise MedicalError("mask.bounds")
        return int(self._data[z, y, x])

    def _modify(self, indices, segment, code, erase, expected):
        if type(expected) is not int or expected != self._revision:
            raise MedicalError("mask.stale")
        if type(segment) is not int or segment not in self._codes:
            raise MedicalError("mask.segment")
        if erase:
            write = self.mask.background
            if write is None:
                raise MedicalError("mask.background")
        elif self.mask.kind == "label":
            write = segment
        elif self.mask.kind == "binary":
            write = 1
        else:
            write = self.mask.maximum if code is None else code
        if (not erase and code is not None and
                (self.mask.kind != "fractional" or type(code) is not int or not 0 <= code <= self.mask.maximum)):
            raise MedicalError("mask.value")
        keys = np.unique(indices)
        if not keys.size:
            return None
        if keys[0] < 0 or keys[-1] >= self._data.size:
            raise MedicalError("mask.bounds")
        old = self._data.reshape(-1)[keys]
        selection = old == segment if self.mask.kind == "label" and erase else old != write
        old, keys = old[selection], keys[selection]
        if not keys.size:
            return None
        if keys.nbytes + 2*old.nbytes > self._limit:
            raise MedicalError("mask.history")
        xyz = np.unravel_index(keys, self._data.shape)[::-1]
        bounds = tuple((int(v.min()), int(v.max())+1) for v in xyz)
        patch = MaskPatch(self.mask.grid.ref, self._revision+1, segment, bounds,
                          keys, old, np.full_like(old, write), "erase" if erase else "paint")
        self._bytes -= sum(p.nbytes for p in self._after)
        self._after.clear()
        while self._before and (self._bytes+patch.nbytes > self._limit or len(self._before) >= self._history):
            self._bytes -= self._before.popleft().nbytes
        self._before.append(patch)
        self._bytes += patch.nbytes
        return self._apply(patch)

    def paint(self, coordinates, segment, *, expected, erase=False, code=None):
        """提交零基整数列行层数组。expected 必须匹配当前修订，擦除只影响指定标签。"""
        xyz = np.asarray(coordinates)
        if xyz.ndim == 2 and len(xyz) > self._limit//8:
            raise MedicalError("mask.history")
        if (xyz.ndim != 2 or xyz.shape[-1] != 3 or xyz.dtype.kind not in "iu"
                or np.any(xyz < 0) or np.any(xyz >= self._data.shape[::-1])):
            raise MedicalError("mask.bounds")
        keys = np.ravel_multi_index(xyz.T[::-1], self._data.shape)
        return self._modify(keys, segment, code, erase, expected)

    def _apply(self, patch):
        self._data.reshape(-1)[patch.indices] = patch.after
        self._revision = patch.revision
        self._dirty.append((patch.revision, patch.bounds))
        return patch

    def undo(self):
        """撤销并返回反向差异。"""
        if self._before:
            source = self._before.pop()
            self._after.append(source)
            return self._apply(replace(source, before=source.after, after=source.before,
                                       revision=self._revision+1, action="undo"))

    def redo(self):
        """重做并返回带新修订的差异。"""
        if self._after:
            source = self._after.pop()
            self._before.append(source)
            return self._apply(replace(source, revision=self._revision+1, action="redo"))
