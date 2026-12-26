# -*- coding: utf-8 -*-
"""QRhi 高斯投影、计数、前缀和、分桶与按深度排序。静态属性按不可变块驻留。"""

from __future__ import annotations

import numpy as np
from PySide6.QtGui import QRhi
from shiboken6 import isValid

from .device import Binding, Resources, Usage
from .gaussian import sh_basis
from .gaussian_gpu import _Compute, compute_pipeline


def _bind(owner, d, name, entries):
    srb = owner.bindings(d, [fn(n, _Compute, buf) for n, (fn, buf) in enumerate(entries)])
    return srb, compute_pipeline(owner, d, name+".comp", srb)


def _run(cb, srb, pipe, x, y=1):
    cb.beginComputePass()
    try:
        cb.setComputePipeline(pipe)
        cb.setShaderResources(srb)
        cb.dispatch(x, y, 1)
    finally:
        cb.endComputePass()


class _Source(Resources):
    """位姿与投影单独上传，球谐阶数决定静态原始步长。"""

    def __init__(self, d, batch, block):
        super().__init__()
        self.block = block
        self.srb = None
        n = len(block.centers)
        self.step = 11+3*block.sh.shape[1]
        self.projection = self.buffer(d, Usage.UniformBuffer, 160, dynamic=True)
        self.raw = self.buffer(d, Usage.StorageBuffer, block.nbytes)
        for start in range(0, n, 65536):
            sl = slice(start, start+65536)
            length = min(n-start, 65536)
            a = np.empty((length, self.step), np.float32)
            a[:, :3] = block.centers[sl]
            a[:, 3] = block.opacity[sl]
            a[:, 4:8] = block.rotations[sl]
            a[:, 8:11] = block.scales[sl]
            a[:, 11:] = block.sh[sl].reshape(length, -1)
            batch.uploadStaticBuffer(self.raw, start*self.step*4, a.tobytes())

    def update(self, batch, matrix, origin, basis, offset, size, tiles, policy):
        data = np.zeros((10, 4), dtype=np.float32)
        data[:3, :3] = matrix
        data[:3, 3] = matrix @ (self.block.origin-origin) + (size[0]*.5, size[1]*.5, 0)
        data[3:7] = basis
        data[7] = policy.support, policy.min_variance, policy.min_alpha, policy.opacity
        data.view(np.uint32)[8] = offset, len(self.block.centers), self.block.sh.shape[1], self.step
        data.view(np.uint32)[9] = *size, *tiles
        batch.updateDynamicBuffer(self.projection, 0, data.tobytes())


class Bins(Resources):
    def __init__(self):
        super().__init__()
        self.sources = {}
        self.selected = []
        self.bindings_generation = 0
        self.stages = Resources()
        self.uploads = self.capacity = self.records = self.count = 0

    def release(self):
        self.selected.clear()
        self._release_stages()
        for handle in self.sources.values():
            handle.release()
        self.sources.clear()
        super().release()

    def _release_stages(self):
        for handle in self.sources.values():
            if handle.srb is not None and isValid(handle.srb):
                handle.srb.deleteLater()
                handle.srb = None
        self.stages.release()
        self.capacity = self.records = self.count = 0
        self.bindings_generation += 1

    def _allocate(self, d, total, max_records, size, stats):
        if total <= self.capacity and self.records == max_records:
            return
        self._release_stages()
        self.capacity = total
        self.records = max_records
        self.tiles = ((size[0]+15)//16, (size[1]+15)//16)
        count = self.tiles[0]*self.tiles[1]
        storage = Usage.StorageBuffer
        self.limits = self.stages.buffer(d, Usage.UniformBuffer, 16, dynamic=True)
        self.ellipses = self.stages.buffer(d, storage, self.capacity*48)
        self.bounds = self.stages.buffer(d, storage, self.capacity*16)
        self.counts = self.stages.buffer(d, storage, count*4)
        self.offsets = self.stages.buffer(d, storage, (count+1)*4)
        self.order = self.stages.buffer(d, storage, max(16, self.records*4))
        self.scratch = self.stages.buffer(d, storage, max(16, self.records*4))
        self.zeros = bytes(count*4)
        uniform, read, write, rw = (Binding.uniformBuffer, Binding.bufferLoad,
                                    Binding.bufferStore, Binding.bufferLoadStore)
        self.prefix = _bind(self.stages, d, "prefix", [
            (uniform, self.limits), (rw, self.counts), (write, self.offsets), (rw, stats)])
        self.scatter = _bind(self.stages, d, "scatter", [
            (uniform, self.limits), (read, self.bounds), (rw, self.counts), (read, self.offsets),
            (write, self.order), (rw, stats)])
        self.sort = _bind(self.stages, d, "order", [
            (uniform, self.limits), (read, self.ellipses), (read, self.offsets), (rw, self.order),
            (rw, self.scratch), (read, stats)])
        self.project = None

    def prepare(self, d, batch, frame, size, stats):
        blocks = tuple(sorted(frame.gaussians, key=lambda b: b.block_id))
        n = sum(len(b.centers) for b in blocks)
        policy = frame.gaussian_policy
        if (n+255)//256 > d.resourceLimit(QRhi.ResourceLimit.MaxThreadGroupsPerDimension):
            raise RuntimeError("dispatch")
        if policy.record_limit > 1 << 27:
            raise RuntimeError("capacity")
        # 不为小场景预留超过其物理上限的记录。每个基元最多覆盖整个目标各一次。
        limit = min(policy.record_limit, n*((size[0]+15)//16)*((size[1]+15)//16))
        self._allocate(d, n, limit, size, stats)
        self.count = n
        self.selected.clear()
        for block in self.sources.keys() - frame.retained_gaussians:
            old = self.sources.pop(block)
            if old.srb is not None:
                old.srb.deleteLater()
                old.srb = None
            old.release()
        proj = np.asarray(frame.camera.basis)
        basis = sh_basis(-proj[2], 3).reshape(4, 4)
        proj *= np.array((frame.camera.scale*size[0]/frame.camera.width,
                         -frame.camera.scale*size[1]/frame.camera.height, -1./frame.far))[:, None]
        origin = np.asarray(frame.camera.center)+np.asarray(frame.camera.basis[2])*frame.middle
        offset = 0
        for b in blocks:
            if b not in self.sources:
                self.sources[b] = _Source(d, batch, b)
                self.uploads += b.nbytes
            handle = self.sources[b]
            if handle.srb is None:
                # SRB 的寿命同时受资产和中间缓冲约束。
                srb = d.newShaderResourceBindings()
                srb.setBindings([
                    Binding.uniformBuffer(0, _Compute, handle.projection),
                    Binding.bufferLoad(1, _Compute, handle.raw),
                    Binding.bufferStore(2, _Compute, self.ellipses),
                    Binding.bufferStore(3, _Compute, self.bounds),
                    Binding.bufferLoadStore(4, _Compute, self.counts),
                    Binding.bufferLoadStore(5, _Compute, stats),
                ])
                if not srb.create():
                    srb.deleteLater()
                    raise RuntimeError("storage")
                handle.srb = srb
            if self.project is None:
                self.project = compute_pipeline(self.stages, d, "project.comp", handle.srb)
            handle.update(batch, proj, origin, basis, offset, size, self.tiles, policy)
            self.selected.append(handle)
            offset += len(b.centers)
        caps = np.array((self.tiles[0]*self.tiles[1], self.records, n, self.tiles[0]), np.uint32)
        batch.updateDynamicBuffer(self.limits, 0, caps.tobytes())
        batch.uploadStaticBuffer(self.counts, 0, self.zeros)

    def dispatch(self, cb):
        cb.beginComputePass()
        try:
            cb.setComputePipeline(self.project)
            for handle in self.selected:
                cb.setShaderResources(handle.srb)
                cb.dispatch((len(handle.block.centers)+255)//256, 1, 1)
        finally:
            cb.endComputePass()
        _run(cb, *self.prefix, 1)
        _run(cb, *self.scatter, (self.count+255)//256)
        _run(cb, *self.sort, *self.tiles)

    @property
    def resident_bytes(self):
        return sum(b.nbytes for b in self.sources.values())
