# -*- coding: utf-8 -*-
"""高斯合成使用 QRhi 计算遍次和真实深度附件。前景与外观共用一份相机。"""

from __future__ import annotations

import numpy as np
from PySide6.QtGui import (
    QRhi, QRhiColorAttachment, QRhiReadbackResult, QRhiSampler, QRhiTexture,
    QRhiTextureRenderTargetDescription, QRhiViewport,
)

from .device import Attribute, Binding, Pipeline, Resources, Stage, Stream, Usage, shader

_Format = QRhiTexture.Format
_Flag = QRhiTexture.Flag
_Compute = Binding.StageFlag.ComputeStage
_HISTOGRAM_BINS = 33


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
    try:
        return owner.create(pipe)
    except RuntimeError as exc:
        raise RuntimeError(name) from exc


class GaussianPass(Resources):
    def __init__(self):
        super().__init__()
        from .bins_gpu import Bins
        self.bins = Bins()
        self.compute = Resources()
        self.key = self.signature = None
        self.readbacks = []
        self.status = {}
        self.caps = {}
        self._serial = 0
        self.observation = None
        self.failed = None

    def release(self, *, keep_sources=False):
        self._serial += 1
        self.compute.release()
        if keep_sources:
            self.bins._release_stages()
        else:
            self.bins.release()
        super().release()
        self.key = self.signature = None
        self.failed = self.observation = None
        self.status = {}

    def _resources(self, d, target, batch):
        size = target.pixelSize()
        w, h = size.toTuple()
        self.caps = capabilities(d)
        missing = [k for k in ("compute", "storage", "readback", "texel", "rgba32f", "depth32f") if not self.caps[k]]
        if (self.caps["threads"] < 256 or self.caps["group_x"] < 256 or self.caps["group_y"] < 16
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
        self.count_bytes = 16+4*(self.tiles[0]*self.tiles[1]+_HISTOGRAM_BINS)
        self.counters = self.buffer(d, Usage.StorageBuffer, self.count_bytes)
        self.zeros = bytes(self.count_bytes)

    def _bind(self, d):
        if self.signature == self.bins.bindings_generation:
            return
        self.compute.release()
        self.signature = self.bins.bindings_generation
        self.buffers = (self.bins.ellipses, self.bins.offsets, self.bins.scratch)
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
        for generation, version, result, size in self.readbacks:
            if result.data.size() != size:
                waiting.append((generation, version, result, size))
            elif generation == self._serial:
                data = np.frombuffer(result.data, np.uint32)
                self.observation = dict(contribution_version=version,
                                        contributions=int(data[4:-_HISTOGRAM_BINS].sum(dtype=np.uint64)),
                                        tile_histogram=tuple(map(int, data[-_HISTOGRAM_BINS:])),
                                        V=int(data[0]), K=int(data[1]), longest=int(data[2]),
                                        overflow=bool(data[3] & 1), invalid=bool(data[3] & 2))
        self.readbacks = waiting
        if self.observation:
            self.status.update(self.observation)

    def prepare(self, device, target, frame, batch):
        """原始块只上传一次，按相机快照更新投影、列表及合成参数。"""
        size = target.pixelSize()
        key = device, size.toTuple(), target.renderPassDescriptor()
        if key != self.key:
            self.release(keep_sources=self.key is not None and device is self.key[0])
            self.key = key
            try:
                self._resources(device, target, batch)
            except (RuntimeError, ValueError, AttributeError, TypeError) as exc:
                self.failed = str(exc)
        if self.failed:
            self.status = dict(path="unsupported", failure=self.failed, capabilities=self.caps)
            return False
        self._observe()
        self.bins.retain(frame.retained_gaussians)
        if not frame.gaussians:
            self.status = dict(path="idle", capabilities=self.caps, uploaded_bytes=self.bins.uploads,
                               device_bytes=self.nbytes+self.bins.stages.nbytes+self.bins.resident_bytes)
            self.observation = None
            self._serial += 1
            return False
        policy = frame.gaussian_policy
        try:
            self.bins.prepare(device, batch, frame, size.toTuple(), self.counters)
            self._bind(device)
        except (ValueError, RuntimeError, TypeError, AttributeError) as exc:
            self.failed = str(exc)
            self.status = dict(path="unsupported", failure=self.failed, capabilities=self.caps)
            return False
        self.status.update(path="compute", capabilities=self.caps, temporary_bytes=self.bins.stages.nbytes)
        first = np.array((*size.toTuple(), self.tiles[0], int(device.isYUpInFramebuffer())), np.int32)
        second = np.array((policy.support**2, policy.min_alpha, policy.min_transmittance, 0), np.float32)
        batch.updateDynamicBuffer(self.params, 0, first.tobytes()+second.tobytes())
        batch.uploadStaticBuffer(self.counters, 0, self.zeros)
        self.status.update(uploaded_bytes=self.bins.uploads, device_bytes=self.nbytes+self.compute.nbytes
                           +self.bins.stages.nbytes+self.bins.resident_bytes)
        return True

    def dispatch(self, device, cb, version):
        self.bins.dispatch(cb)
        cb.beginComputePass()
        batch = None
        try:
            cb.setComputePipeline(self.pipeline_compute)
            cb.setShaderResources(self.srb)
            cb.dispatch(*self.tiles, 1)
            if self.caps["readback"] and len(self.readbacks) < 3:
                result = QRhiReadbackResult()
                batch = device.nextResourceUpdateBatch()
                self.readbacks.append((self._serial, version, result, self.count_bytes))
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
