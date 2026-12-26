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

    def __init__(self, d, block):
        super().__init__()
        self.block = block
        self.srb = None
        self.step = 11+3*block.sh.shape[1]
        self.offset = 0
        try:
            self.projection = self.buffer(d, Usage.UniformBuffer, 160, dynamic=True)
            self.raw = self.buffer(d, Usage.StorageBuffer, block.nbytes)
        except Exception:
            self.release()
            raise

    def upload(self, batch, limit=None):
        """按四字节对齐，允许单个球谐基元横跨多个提交。不保留额外的整块副本。"""
        block = self.block
        stride = self.step*4
        begin = self.offset
        end = block.nbytes
        if limit is not None:
            end = min(end, begin + limit//4*4)
        while self.offset < end:
            start, skip = divmod(self.offset, stride)
            stop = min((end+stride-1)//stride, start+(4096 if limit is not None else 65536))
            sl = slice(start, stop)
            a = np.empty((stop-start, self.step), np.float32)
            a[:, :3] = block.centers[sl]
            a[:, 3] = block.opacity[sl]
            a[:, 4:8] = block.rotations[sl]
            a[:, 8:11] = block.scales[sl]
            a[:, 11:] = block.sh[sl].reshape(stop-start, -1)
            n = min(end-self.offset, a.nbytes-skip)
            batch.uploadStaticBuffer(self.raw, self.offset, memoryview(a).cast("B")[skip:skip+n].tobytes())
            self.offset += n
            if limit is not None:
                break
        return self.offset-begin

    def release(self):
        if self.srb is not None and isValid(self.srb):
            self.srb.deleteLater()
        self.srb = None
        super().release()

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

    def _allocate(self, d, total, record_limit, size, stats):
        tiles = ((size[0]+15)//16, (size[1]+15)//16)
        count = tiles[0]*tiles[1]
        required = min(record_limit, total*count)
        if (total <= self.capacity <= max(65536, 4*total) and required <= self.records <= record_limit
                and self.tiles == tiles):
            return
        # 连续到页时保留已有排序容量，投影槽按需增长。跨场景或大幅缩小时归还。
        grow = self.capacity < total
        slots = max(total, self.capacity+self.capacity//2) if grow else total
        capacity = min(slots, d.resourceLimit(QRhi.ResourceLimit.MaxThreadGroupsPerDimension)*256)
        self._release_stages()
        self.capacity = capacity
        self.records = min(record_limit, capacity*count)
        self.tiles = tiles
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
            (uniform, self.limits), (read, self.ellipses), (read, self.offsets), (read, self.order),
            (write, self.scratch), (read, stats)])
        self.groups = (count+(self.records+255)//256+255)//256
        if max(self.groups, 256) > d.resourceLimit(QRhi.ResourceLimit.MaxThreadGroupsPerDimension):
            raise RuntimeError("dispatch")
        # 奇数次归并写 order，偶数次回写 scratch。偶数遍只为未完成的短块收尾。
        self.merges = []
        self._merge_init = []
        step = 256
        while step < min(capacity, self.records) or len(self.merges) % 2:
            final = len(self.merges) % 2
            before, after = (self.order, self.scratch) if final else (self.scratch, self.order)
            params = self.stages.buffer(d, Usage.UniformBuffer, 16, dynamic=True)
            self._merge_init.append((params, np.asarray((step, final, self.tiles[0], 0), np.uint32).tobytes()))
            srb = self.stages.bindings(d, [
                uniform(0, _Compute, params), read(1, _Compute, self.ellipses),
                read(2, _Compute, self.offsets), read(3, _Compute, before),
                write(4, _Compute, after), read(5, _Compute, stats)])
            if not self.merges:
                self.merge = compute_pipeline(self.stages, d, "merge.comp", srb)
            self.merges.append(srb)
            step *= 2
        self.project = None

    def retain(self, blocks):
        for block in self.sources.keys() - blocks:
            self.sources.pop(block).release()

    def upload(self, d, batch, block, limit=None):
        if block not in self.sources:
            self.sources[block] = _Source(d, block)
        source = self.sources[block]
        sent = source.upload(batch, limit)
        self.uploads += sent
        return sent, source.offset == block.nbytes

    def prepare(self, d, batch, frame, size, stats):
        blocks = tuple(sorted(frame.gaussians, key=lambda b: b.block_id))
        n = sum(len(b.centers) for b in blocks)
        policy = frame.gaussian_policy
        if (n+255)//256 > d.resourceLimit(QRhi.ResourceLimit.MaxThreadGroupsPerDimension):
            raise RuntimeError("dispatch")
        if policy.record_limit > 1 << 27:
            raise RuntimeError("capacity")
        # 不为小场景预留超过其物理上限的记录。每个基元最多覆盖整个目标各一次。
        self._allocate(d, n, policy.record_limit, size, stats)
        self.count = n
        for params, data in self._merge_init:
            batch.updateDynamicBuffer(params, 0, data)
        self._merge_init.clear()
        self.selected.clear()
        proj = np.asarray(frame.camera.basis)
        basis = sh_basis(-proj[2], 3).reshape(4, 4)
        proj *= np.array((frame.camera.scale*size[0]/frame.camera.width,
                         -frame.camera.scale*size[1]/frame.camera.height, -1./frame.far))[:, None]
        origin = np.asarray(frame.camera.center)+np.asarray(frame.camera.basis[2])*frame.middle
        offset = 0
        for b in blocks:
            self.upload(d, batch, b)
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
        _run(cb, *self.sort, 256, self.groups)
        for srb in self.merges:
            _run(cb, srb, self.merge, *self.tiles)

    @property
    def resident_bytes(self):
        return sum(b.nbytes for b in self.sources.values())
