# -*- coding: utf-8 -*-
"""高斯合成使用 QRhi 计算遍次和真实深度附件。前景与外观共用一份相机。"""

from __future__ import annotations

import numpy as np
from PySide6.QtGui import (
    QRhi, QRhiColorAttachment, QRhiReadbackResult, QRhiSampler, QRhiTexture,
    QRhiTextureRenderTargetDescription, QRhiViewport,
)

from .device import Attribute, Binding, Pipeline, Resources, Stage, Stream, Usage, shader
from .splat import build_tiles

_Format = QRhiTexture.Format
_Flag = QRhiTexture.Flag
_Compute = Binding.StageFlag.ComputeStage


def capabilities(d):
    limit = QRhi.ResourceLimit
    return {
        "compute": d.isFeatureSupported(QRhi.Feature.Compute),
        "storage": hasattr(Binding, "bufferLoadStore") and hasattr(Usage, "StorageBuffer"),
        "readback": d.isFeatureSupported(QRhi.Feature.ReadBackNonUniformBuffer),
        "texel": d.isFeatureSupported(QRhi.Feature.TexelFetch),
        "rgba32f": d.isTextureFormatSupported(_Format.RGBA32F, _Flag.UsedWithLoadStore),
        "depth32f": d.isTextureFormatSupported(_Format.D32F, _Flag.RenderTarget),
        "threads": d.resourceLimit(limit.MaxThreadsPerThreadGroup),
        "group_x": d.resourceLimit(limit.MaxThreadGroupX),
        "group_y": d.resourceLimit(limit.MaxThreadGroupY),
        "groups": d.resourceLimit(limit.MaxThreadGroupsPerDimension),
    }


def compute_pipeline(owner, device, name, bindings):
    pipe = device.newComputePipeline()
    pipe.setShaderStage(Stage(Stage.Type.Compute, shader(name)))
    pipe.setShaderResourceBindings(bindings)
    return owner.create(pipe)


class GaussianPass(Resources):
    def __init__(self):
        super().__init__()
        self.compute = Resources()
        self.key = self.last = self.signature = None
        self.readbacks = []
        self.status = {}
        self.uploads = 0
        self.observation = None
        self.failed = None

    def release(self):
        self.compute.release()
        super().release()
        self.key = self.last = self.signature = None
        self.failed = self.observation = None
        self.status = {}

    def _resources(self, d, target, batch):
        size = target.pixelSize()
        w, h = size.toTuple()
        self.caps = capabilities(d)
        missing = [k for k in ("compute", "storage", "texel", "rgba32f", "depth32f") if not self.caps[k]]
        if (self.caps["threads"] < 256 or min(self.caps["group_x"], self.caps["group_y"]) < 16
                or self.caps["groups"]*16 < max(w, h)):
            missing.append("workgroup")
        if missing:
            raise RuntimeError(",".join(missing))
        self.color = self.create(d.newTexture(_Format.RGBA8, size, 1, _Flag.RenderTarget), 4*w*h)
        self.depth = self.create(d.newTexture(_Format.D32F, size, 1, _Flag.RenderTarget), 4*w*h)
        self.texture = self.create(d.newTexture(_Format.RGBA32F, size, 1, _Flag.UsedWithLoadStore), 16*w*h)
        desc = QRhiTextureRenderTargetDescription(QRhiColorAttachment(self.color), self.depth)
        offscreen = d.newTextureRenderTarget(desc)
        self.render_pass = offscreen.newCompatibleRenderPassDescriptor()
        self.items.append(self.render_pass)
        offscreen.setRenderPassDescriptor(self.render_pass)
        self.target = self.create(offscreen)
        f, m = QRhiSampler.Filter, QRhiSampler.AddressMode.ClampToEdge
        self.sampler = self.create(d.newSampler(f.Nearest, f.Nearest, f.None_, m, m))
        self.display_srb = self.bindings(d, [Binding.sampledTexture(
            0, Binding.StageFlag.FragmentStage, self.texture, self.sampler)])
        self.pipe = self.pipeline(d, target, self.display_srb, ("resolve.vert", "resolve.frag"), [Stream(12)],
                                  [Attribute(0, 0, Attribute.Format.Float3, 0)], Pipeline.Topology.Triangles, depth=False)
        self.vertices = self.buffer(d, Usage.VertexBuffer, 36)
        y = 1. if d.isYUpInNDC() else -1.
        batch.uploadStaticBuffer(self.vertices, 0, np.array([0., 0., y, 2., 0., y, 0., 2., y], np.float32).tobytes())
        self.params = self.buffer(d, Usage.UniformBuffer, 32, dynamic=True)
        self.tiles = ((w+15)//16, (h+15)//16)
        self.count_bytes = 4*self.tiles[0]*self.tiles[1]
        self.counters = self.buffer(d, Usage.StorageBuffer, self.count_bytes)
        self.zeros = bytes(self.count_bytes)

    def _bind(self, d, rows, offsets, order):
        sizes = tuple(max(16, 1 << (int(a.nbytes)-1).bit_length()) for a in (rows, offsets, order))
        if self.signature is not None and all(x <= y for x, y in zip(sizes, self.signature)):
            return
        self.compute.release()
        self.signature = sizes
        self.buffers = [self.compute.buffer(d, Usage.StorageBuffer, n) for n in sizes]
        self.srb = self.compute.bindings(d, [
            Binding.uniformBuffer(0, _Compute, self.params),
            *(Binding.bufferLoad(i+1, _Compute, b) for i, b in enumerate(self.buffers)),
            Binding.sampledTexture(4, _Compute, self.color, self.sampler),
            Binding.sampledTexture(5, _Compute, self.depth, self.sampler),
            Binding.imageStore(6, _Compute, self.texture, 0),
            Binding.bufferLoadStore(7, _Compute, self.counters),
        ])
        self.pipeline_compute = compute_pipeline(self.compute, d, "splat.comp", self.srb)

    def _observe(self):
        waiting = []
        for version, result, size in self.readbacks:
            if result.data.size() != size:
                waiting.append((version, result, size))
            else:
                value = int(np.frombuffer(result.data, np.uint32).sum(dtype=np.uint64))
                self.observation = (version, value)
        self.readbacks = waiting
        if self.observation:
            self.status["contribution_version"], self.status["contributions"] = self.observation

    def prepare(self, device, target, frame, batch):
        """预投影与分桶使用同一套参考数学，QRhi 接管每像素累加。"""
        size = target.pixelSize()
        key = device, size.toTuple(), target.renderPassDescriptor()
        if key != self.key:
            self.release()
            self.key = key
            try:
                self._resources(device, target, batch)
            except (RuntimeError, ValueError, AttributeError, TypeError) as exc:
                self.failed = str(exc)
        if self.failed:
            self.status = dict(path="unsupported", failure=self.failed, capabilities=self.caps)
            return False
        self._observe()
        policy = frame.gaussian_policy
        version = frame.camera, frame.gaussians, policy, frame.far
        if self.last != version:
            lists = build_tiles(frame.camera, frame.gaussians, size.toTuple(), frame.far, policy)
            self.status = lists.stats()
            self.status.update(path="compute", capabilities=self.caps)
            if lists.overflow:
                self.last = None
                return False
            arrays = lists.ellipses, lists.offsets, lists.indices
            self._bind(device, *arrays)
            for buf, data in zip(self.buffers, arrays):
                if data.nbytes:
                    batch.uploadStaticBuffer(buf, 0, data.tobytes())
                    self.uploads += data.nbytes
            self.last = version
        first = np.array((*size.toTuple(), self.tiles[0], int(device.isYUpInFramebuffer())), np.int32)
        second = np.array((policy.support**2, policy.min_alpha, policy.min_transmittance, 0), np.float32)
        batch.updateDynamicBuffer(self.params, 0, first.tobytes()+second.tobytes())
        batch.uploadStaticBuffer(self.counters, 0, self.zeros)
        self.status.update(uploaded_bytes=self.uploads, device_bytes=self.nbytes+self.compute.nbytes)
        return True

    def dispatch(self, device, cb, version):
        cb.beginComputePass()
        batch = None
        try:
            cb.setComputePipeline(self.pipeline_compute)
            cb.setShaderResources(self.srb)
            cb.dispatch(*self.tiles, 1)
            if self.caps["readback"] and len(self.readbacks) < 3:
                result = QRhiReadbackResult()
                batch = device.nextResourceUpdateBatch()
                self.readbacks.append((version, result, self.count_bytes))
                batch.readBackBuffer(self.counters, 0, self.count_bytes, result)
        finally:
            cb.endComputePass(batch)
        self._observe()

    def resolve(self, cb, size):
        cb.setGraphicsPipeline(self.pipe)
        cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
        cb.setShaderResources(self.display_srb)
        cb.setVertexInput(0, [(self.vertices, 0)])
        cb.draw(3)
