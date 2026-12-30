# -*- coding: utf-8 -*-
"""示波器的原生 QRhi 整数统计。每次提交只传选中平面，只回读请求的计数桶。"""

from dataclasses import dataclass, replace
from math import prod
from pathlib import Path
from struct import pack
from sys import byteorder

import numpy as np
from PySide6.QtGui import (
    QRhi, QRhiBuffer, QRhiReadbackResult, QRhiShaderResourceBinding, QRhiShaderStage, QShader,
)
from shiboken6 import isValid

from .scopes import ScopeFrame, _Samples

_INPUT_LIMIT = 64 << 20
_OUTPUT_LIMIT = 32 << 20


@dataclass(frozen=True, slots=True, eq=False)
class _Job:
    """一份紧凑且独立于生产者的快照。设备丢失时可直接从同一份数据恢复。"""

    samples: _Samples
    data: bytes
    params: bytes
    size: int
    groups: tuple

    @classmethod
    def prepare(cls, samples):
        height, width = samples.values[0].shape
        bits = 8 if samples.codes <= 256 else 16
        per_word = 32//bits
        stride = (width*height+per_word-1)//per_word
        offsets = []
        total = 0
        for shape in samples.shapes:
            offsets.append(total if shape else 0)
            if shape:
                total += prod(shape)
        if (byteorder != "little" or samples.span*samples.columns > 0xffffffff
                or stride*len(samples.values)*4 > _INPUT_LIMIT or total*4 > _OUTPUT_LIMIT):
            return None
        storage = np.empty((len(samples.values), stride*per_word), dtype=np.uint8 if bits == 8 else np.uint16)
        for dest, src in zip(storage, samples.values):
            dest[:height*width].reshape(height, width)[:] = src
            dest[height*width:] = 0
        data = storage.tobytes()
        values = tuple(row[:height*width].reshape(height, width)
                       for row in np.frombuffer(data, dtype=storage.dtype).reshape(storage.shape))
        params = pack("=12I", width, height, samples.span, min(samples.span, samples.key.step),
                      samples.codes, samples.columns, samples.bins, stride, *offsets[1:], bits)
        return cls(replace(samples, values=values), data, params, total*4, ((width+15)//16, (height+63)//64, 1))

    def frame(self, data):
        if len(data) != self.size:
            raise ValueError("统计回读不完整")
        values = np.frombuffer(data, dtype=np.uint32)
        parts = []
        start = 0
        for shape in self.samples.shapes:
            if shape:
                end = start+prod(shape)
                parts.append(values[start:end].reshape(shape))
                start = end
            else:
                parts.append(None)
        frame = ScopeFrame(self.samples.key, *parts, proxy_size=self.samples.proxy_size)
        if frame.count != self.samples.values[0].size:
            raise ValueError("统计样本数量与请求不符")
        return frame


class ScopeCompute:
    """与单一视口共存的计算管线。只保留一个回读槽和有界的设备缓冲区。"""

    def __init__(self):
        self._objects = []
        self._device = self._result = None
        self._input_capacity = self._output_capacity = 0
        self._zero = b""
        self.allocations = 0

    @staticmethod
    def supported(device, groups):
        limit = QRhi.ResourceLimit
        return (device.isFeatureSupported(QRhi.Feature.Compute)
                and device.isFeatureSupported(QRhi.Feature.ReadBackNonUniformBuffer)
                and device.resourceLimit(limit.MaxThreadsPerThreadGroup) >= 128
                and device.resourceLimit(limit.MaxThreadGroupX) >= 16
                and device.resourceLimit(limit.MaxThreadGroupY) >= 8
                and device.resourceLimit(limit.MaxThreadGroupsPerDimension) >= max(groups))

    def release(self):
        for obj in reversed(self._objects):
            if isValid(obj):
                obj.deleteLater()
        self._objects.clear()
        # QRhiResource 不是 QObject。deleteLater 后不能在 Python 成员里继续引用旧地址。
        self._pipeline = self._bindings = None
        self._params = self._source = self._buckets = None
        self._device = self._result = None
        self._input_capacity = self._output_capacity = 0
        self._zero = b""

    def _new(self, resource):
        self._objects.append(resource)
        if not resource.create():
            raise RuntimeError("media.scopeResource")
        return resource

    def _allocate(self, device, job):
        if (self._device is device and self._input_capacity >= len(job.data)
                and self._output_capacity >= job.size):
            return
        # 拖动区域时只跨容量等级扩展，缩小时复用同一组绑定。
        input_size = max(self._input_capacity, 1 << (len(job.data)-1).bit_length())
        output_size = max(self._output_capacity, 1 << (job.size-1).bit_length())
        self.release()
        stage = QRhiShaderStage
        binding = QRhiShaderResourceBinding
        typ, use = QRhiBuffer.Type, QRhiBuffer.UsageFlag
        compute = binding.StageFlag.ComputeStage
        shader = QShader.fromSerialized(Path(__file__).with_name("shaders").joinpath("scopes.comp.qsb").read_bytes())
        if not shader.isValid():
            raise RuntimeError("media.scopeShader")
        try:
            self._params = self._new(device.newBuffer(typ.Dynamic, use.UniformBuffer, len(job.params)))
            self._source = self._new(device.newBuffer(typ.Static, use.StorageBuffer, input_size))
            self._buckets = self._new(device.newBuffer(typ.Static, use.StorageBuffer, output_size))
            bindings = device.newShaderResourceBindings()
            bindings.setBindings([binding.uniformBuffer(0, compute, self._params),
                                  binding.bufferLoad(1, compute, self._source),
                                  binding.bufferLoadStore(2, compute, self._buckets)])
            self._bindings = self._new(bindings)
            pipeline = device.newComputePipeline()
            pipeline.setShaderStage(stage(stage.Type.Compute, shader))
            pipeline.setShaderResourceBindings(bindings)
            self._pipeline = self._new(pipeline)
        except Exception:
            self.release()
            raise
        self.allocations += 1
        self._device = device
        self._input_capacity, self._output_capacity = input_size, output_size

    def submit(self, device, cb, job):
        if self._result is not None or not self.supported(device, job.groups):
            return False
        self._allocate(device, job)
        if len(self._zero) != job.size:
            self._zero = bytes(job.size)
        batch = device.nextResourceUpdateBatch()
        batch.updateDynamicBuffer(self._params, 0, job.params)
        batch.uploadStaticBuffer(self._source, 0, job.data)
        batch.uploadStaticBuffer(self._buckets, 0, self._zero)
        cb.beginComputePass(batch)
        read = None
        try:
            cb.setComputePipeline(self._pipeline)
            cb.setShaderResources(self._bindings)
            cb.dispatch(*job.groups)
            self._result = QRhiReadbackResult()
            read = device.nextResourceUpdateBatch()
            read.readBackBuffer(self._buckets, 0, job.size, self._result)
        finally:
            cb.endComputePass(read)
        return True

    def take(self, job):
        """仅在视口提交后调用，防止命令记录期间强制同步。"""
        result, self._result = self._result, None
        if result is None or result.data.size() != job.size:
            return None
        return job.frame(result.data)
