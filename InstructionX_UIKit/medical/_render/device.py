# -*- coding: utf-8 -*-
"""驻留的 QRhi 纹理和索引缓冲。设备、采样方法或形状改变才重建绑定。"""

from functools import lru_cache
from pathlib import Path
from struct import pack

import numpy as np
from PySide6.QtCore import QPoint, QSize, Signal
from PySide6.QtGui import (
    QRhi, QRhiBuffer, QRhiCommandBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline,
    QRhiSampler, QRhiScissor, QRhiShaderResourceBinding, QRhiShaderStage, QRhiTexture,
    QRhiTextureSubresourceUploadDescription, QRhiTextureUploadEntry, QRhiTextureUploadDescription,
    QRhiVertexInputAttribute, QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport, QShader,
)
from PySide6.QtWidgets import QRhiWidget
from shiboken6 import isValid

from ..._instruments.drawing import ink
from .layers import SurfaceMesh, normalized16
from .screen_spans import SPAN_BYTES, screen_spans


@lru_cache(maxsize=12)
def shader(name):
    data = Path(__file__).resolve().parent.parent / "shaders" / (name + ".qsb")
    stage = QShader.fromSerialized(data.read_bytes())
    if not stage.isValid():
        raise ValueError("shader")
    return stage


def capabilities(device):
    return dict(
        api=device.backendName(),
        texture_max=device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax),
        r16=device.isTextureFormatSupported(QRhiTexture.Format.R16),
        volume=device.isFeatureSupported(QRhi.Feature.ThreeDimensionalTextures),
        uint32=device.isFeatureSupported(QRhi.Feature.ElementIndexUint),
    )


class Resources:
    """窗口销毁回调只保留设备资源，不反向捕获控件。"""

    def __init__(self):
        self.group = None
        self.vertex = self.indices = self.texture = self.sampler = self.uniform = None
        self.bindings = self.pipeline = self.uploaded = self.key = None
        self.block_data = self.block_bindings = self.block_texture = self.block_sampler = None
        self.block_pipeline = self.span_buffer = None
        self.blocks_active = self.blocks_unavailable = False
        self.block_bytes = 0
        self.upload_count = self.upload_bytes = self.resident_bytes = 0

    def release(self):
        if self.group is not None:
            self.group.release()
            self.group = None
        self.blocks_active = self.blocks_unavailable = False
        self.block_data = None
        for name in ("pipeline", "block_pipeline", "block_bindings", "block_texture", "block_sampler", "span_buffer",
                     "bindings", "texture", "sampler", "vertex", "indices", "uniform"):
            item = getattr(self, name)
            if item is not None and isValid(item):
                item.deleteLater()
            setattr(self, name, None)
        self.resident_bytes = 0
        self.key = self.uploaded = self.data_revision = None
        self.encoding = None

    def _buffer(self, d, usage, size, dynamic=False):
        kind = QRhiBuffer.Type.Dynamic if dynamic else QRhiBuffer.Type.Static
        buf = d.newBuffer(kind, usage, size)
        if not buf.create():
            buf.deleteLater()
            raise RuntimeError("buffer")
        self.resident_bytes += size
        return buf

    def setup(self, d, target, layer, *, clipped=False):
        mesh = isinstance(layer, SurfaceMesh)
        source = layer.source
        if mesh:
            shape = (len(source.vertices), source.faces.size)
            key = ("mesh", shape)
        else:
            shape = layer.samples.shape[:2] if layer.color else layer.samples.shape
            if len(shape) == 2 and getattr(layer, "as_volume", False):
                shape = (1, *shape)
            encoding = self.encoding if self.uploaded is source else self._encoding(layer)
            key = (getattr(layer, "shader", "plane"), shape, layer.linear, encoding)
        key += (d, target.sampleCount(), clipped)
        if self.key == key:
            return False
        self.release()
        caps = capabilities(d)
        usage = QRhiBuffer.UsageFlag
        attr = QRhiVertexInputAttribute
        binding = QRhiShaderResourceBinding
        stages = binding.StageFlag
        fragment = stages.FragmentStage
        self.uniform = self._buffer(d, usage.UniformBuffer, 80 if mesh else getattr(layer, "uniform_size", 96), True)
        bindings = [binding.uniformBuffer(0, stages.VertexStage | fragment, self.uniform)]
        if mesh:
            if not caps["uint32"]:
                raise RuntimeError("mesh.index")
            self.vertex = self._buffer(d, usage.VertexBuffer, shape[0] * 24)
            self.indices = self._buffer(d, usage.IndexBuffer, shape[1] * 4)
            attributes = [attr(0, i, attr.Format.Float3, i * 12) for i in range(2)]
            vert, frag = "mesh.vert", "mesh.frag"
        else:
            volume = len(shape) == 3
            fmt, bpp = ((QRhiTexture.Format.R16, 2), (QRhiTexture.Format.RG16, 4),
                        (QRhiTexture.Format.RGBA8, 4), (QRhiTexture.Format.R32F, 4),
                        (QRhiTexture.Format.RGBA32F, 16), (QRhiTexture.Format.R8, 1))[encoding]
            if (not d.isTextureFormatSupported(fmt) or max(shape) > caps["texture_max"]
                    or volume and not caps["volume"]):
                raise RuntimeError("plane.texture")
            self.vertex = self._buffer(d, usage.VertexBuffer, 24)
            if volume:
                self.texture = d.newTexture(fmt, *shape[::-1], 1, QRhiTexture.Flag.ThreeDimensional)
            else:
                self.texture = d.newTexture(fmt, QSize(*shape[::-1]))
            mode = QRhiSampler.AddressMode.ClampToEdge
            sample = QRhiSampler.Filter.Linear if layer.linear else QRhiSampler.Filter.Nearest
            self.sampler = d.newSampler(sample, sample, QRhiSampler.Filter.None_, mode, mode, mode)
            if not self.texture.create() or not self.sampler.create():
                raise RuntimeError("texture")
            self.resident_bytes += int(bpp * np.prod(shape))
            bindings.append(binding.sampledTexture(1, fragment, self.texture, self.sampler))
            attributes = [attr(0, 0, attr.Format.Float2, 0)]
            vert, frag = "plane.vert", "volume.frag" if volume else "plane.frag"
            if key[0] != "plane":
                vert, frag = key[0]+".vert", key[0]+".frag"
        self.bindings = d.newShaderResourceBindings()
        self.bindings.setBindings(bindings)
        if not self.bindings.create():
            raise RuntimeError("bindings")
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(24 if mesh else 8)])
        layout.setAttributes(attributes)
        pipeline = self.pipeline = d.newGraphicsPipeline()
        pipeline.setShaderStages([
            QRhiShaderStage(QRhiShaderStage.Type.Vertex, shader(vert)),
            QRhiShaderStage(QRhiShaderStage.Type.Fragment, shader(frag)),
        ])
        pipeline.setVertexInputLayout(layout)
        pipeline.setTopology(QRhiGraphicsPipeline.Topology.Triangles)
        pipeline.setShaderResourceBindings(self.bindings)
        pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
        pipeline.setSampleCount(target.sampleCount())
        if clipped:
            pipeline.setFlags(QRhiGraphicsPipeline.Flag.UsesScissor)
        if getattr(layer, "composite", False):
            blend = QRhiGraphicsPipeline.TargetBlend()
            blend.enable = True
            pipeline.setTargetBlends([blend])
        if mesh:
            pipeline.setDepthTest(True)
            pipeline.setDepthWrite(True)
        if not pipeline.create():
            raise RuntimeError("pipeline")
        self.key = key
        return True

    def _mesh(self, d, batch, layer):
        source = layer.source
        transform = layer.transform.copy().astype(float)
        if not d.isYUpInNDC():
            transform[1] *= -1
        if d.isClipDepthZeroToOne():
            transform[2] = .5 * (transform[2] + transform[3])
        params = pack("=20f", *transform.T.ravel(), *ink(layer.tint).getRgbF())
        batch.updateDynamicBuffer(self.uniform, 0, params)
        if self.uploaded is not source:
            vertices = np.ones((len(source.vertices), 6), np.float32)
            vertices[:, :3] = source.vertices
            if source.colors is not None:
                vertices[:, 3:] = source.colors[:, :3]
            batch.uploadStaticBuffer(self.vertex, 0, vertices.tobytes())
            batch.uploadStaticBuffer(self.indices, 0, source.faces.astype(np.uint32, copy=False).tobytes())
            self.upload_bytes += vertices.nbytes + source.faces.size * 4

    @staticmethod
    def _encoding(layer):
        a = layer.samples
        if getattr(layer, "discrete", False):
            return 5 if a.dtype == np.uint8 else 0
        if layer.color:
            if a.dtype != np.uint8:
                raise ValueError("image.color")
            return 2
        if a.dtype.kind == 'f':
            if a.dtype.itemsize > 4:
                raise ValueError("image.precision")
            if getattr(layer.source, "valid", None) is not None:
                return 4
            finite = layer.finite_samples() if hasattr(layer, "finite_samples") else np.isfinite(a).all()
            return 3 if finite else 4
        return int(getattr(layer.source, "valid", None) is not None)

    def _block_bindings(self, d, values):
        """按需建立带索引的着色管线，保留原始逐点管线和同一份源纹理。"""
        if self.block_pipeline is not None:
            return True
        floating = values.dtype.kind == 'f'
        fmt = QRhiTexture.Format.RG16
        if not floating and not d.isTextureFormatSupported(fmt):
            return False
        filt = QRhiSampler.Filter.Nearest
        mode = QRhiSampler.AddressMode.ClampToEdge
        shape = values.shape[:-1]
        tex = sampler = None
        if not floating:
            tex = d.newTexture(fmt, *shape[::-1], 1, QRhiTexture.Flag.ThreeDimensional)
            sampler = d.newSampler(filt, filt, QRhiSampler.Filter.None_, mode, mode, mode)
        srb = d.newShaderResourceBindings()
        pipeline = d.newGraphicsPipeline()
        spans = d.newBuffer(QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, SPAN_BYTES)
        try:
            if not spans.create() or (not floating and (not tex.create() or not sampler.create())):
                return False
            b = QRhiShaderResourceBinding
            frag = b.StageFlag.FragmentStage
            bindings = [b.uniformBuffer(0, b.StageFlag.VertexStage | frag, self.uniform),
                        b.sampledTexture(1, frag, self.texture, self.sampler)]
            if not floating:
                bindings.append(b.sampledTexture(2, frag, tex, sampler))
            bindings.append(b.uniformBuffer(3, frag, spans))
            srb.setBindings(bindings)
            if not srb.create():
                return False
            pipeline.setShaderStages([
                QRhiShaderStage(QRhiShaderStage.Type.Vertex, shader("sections.vert")),
                QRhiShaderStage(QRhiShaderStage.Type.Fragment, shader(
                    "sections_spans.frag" if floating else "sections_blocks.frag")),
            ])
            pipeline.setVertexInputLayout(self.pipeline.vertexInputLayout())
            pipeline.setTopology(self.pipeline.topology())
            pipeline.setShaderResourceBindings(srb)
            pipeline.setRenderPassDescriptor(self.pipeline.renderPassDescriptor())
            pipeline.setSampleCount(self.pipeline.sampleCount())
            pipeline.setFlags(self.pipeline.flags())
            if not pipeline.create():
                return False
            self.block_pipeline = pipeline
            self.block_bindings = srb
            self.block_texture, self.block_sampler = tex, sampler
            self.span_buffer = spans
            self.resident_bytes += SPAN_BYTES+(0 if floating else values.size*2)
            return True
        finally:
            if self.block_pipeline is None:
                pipeline.deleteLater()
                srb.deleteLater()
                if tex is not None:
                    tex.deleteLater()
                    sampler.deleteLater()
                spans.deleteLater()

    def _blocks(self, d, batch, values):
        self.blocks_active = False
        if values is None or self.blocks_unavailable:
            return
        try:
            available = self._block_bindings(d, values)
        except (OSError, ValueError, RuntimeError, MemoryError):
            # 缺少可选的着色器包、设备不支持或分配失败时仍使用原始三维纹理。
            available = False
        if not available:
            self.blocks_unavailable = True
            return
        if self.block_texture is not None and self.block_data is not values:
            entries = []
            for z, plane in enumerate(normalized16(values)):
                part = QRhiTextureSubresourceUploadDescription(plane.tobytes())
                part.setSourceSize(QSize(plane.shape[1], plane.shape[0]))
                part.setDataStride(plane.strides[0])
                entries.append(QRhiTextureUploadEntry(z, 0, part))
            upload = QRhiTextureUploadDescription()
            upload.setEntries(entries)
            batch.uploadTexture(self.block_texture, upload)
            self.block_bytes += values.size*2
            self.upload_bytes += values.size*2
            self.block_data = values
        self.blocks_active = True

    def _plane(self, d, batch, layer, created):
        source = layer.source
        data = layer.samples
        if created:
            batch.uploadStaticBuffer(self.vertex, 0, pack("=6f", 0, 0, 2, 0, 0, 2))
        encoding = self.encoding = self.key[3]
        if self.key[0] == "sections":
            if self.uploaded is not source:
                self.block_data = None
            values = layer.block_values()
            spans = None
            if values is not None and values.dtype.kind == 'f':
                # 浮点体的上下界只在 CPU 上投影，禁止上传到十六位整数纹理。
                spans = screen_spans(layer) if encoding == 3 else None
                if spans is None:
                    values = None
            self._blocks(d, batch, values)
            if self.blocks_active and spans is None:
                spans = screen_spans(layer)
            if not self.blocks_active:
                spans = None
            if spans is not None:
                batch.updateDynamicBuffer(self.span_buffer, 0, spans.tobytes())
            params = layer.uniforms(d, encoding, blocks=self.blocks_active, spans=spans is not None)
        elif hasattr(layer, "uniforms"):
            params = layer.uniforms(d, encoding)
        else:
            params = pack("=24f", 1 if d.isYUpInNDC() else -1, 32768 if data.dtype.kind == 'i' else 0,
                          source.slope, source.intercept, layer.center, layer.width, layer.invert, layer.linear,
                          *layer.origin, encoding, *layer.dx, 0, *layer.dy, 0,
                          *ink(layer.background).getRgbF())
        batch.updateDynamicBuffer(self.uniform, 0, params)
        if getattr(layer, "discrete", False):
            revision = self.data_revision if self.uploaded is source else None
            self._update_labels(batch, layer, revision)
            return
        if self.uploaded is source:
            return
        mask = getattr(source, "valid", None)
        if encoding == 2:
            h, w = data.shape[:2]
            rgba = np.empty((h, w, 4), np.uint8)
            rgba[..., :3] = data[..., :3]
            rgba[..., 3] = data[..., 3] if data.shape[2] == 4 else 255
            if mask is not None:
                rgba[~mask, 3] = 0
            planes = (rgba,)
        else:
            h, w = data.shape[-2:]
            planes = data.reshape(-1, h, w)
        entries = []
        transferred = 0
        for z, plane in enumerate(planes):
            if encoding == 4:
                valid = np.isfinite(plane)
                if mask is not None:
                    valid &= mask
                rgba = np.zeros((h, w, 4), np.float32)
                rgba[..., 0] = np.where(valid, plane, 0)
                rgba[..., 1] = valid
                plane = rgba
            elif encoding == 3:
                plane = plane.astype(np.float32, copy=False)
            elif encoding != 2:
                plane = normalized16(plane)
                if encoding == 1:
                    plane = np.stack((plane, mask.astype(np.uint16)*65535), axis=-1)
            part = QRhiTextureSubresourceUploadDescription(plane.tobytes())
            part.setSourceSize(QSize(w, h))
            part.setDataStride(plane.nbytes // h)
            transferred += plane.nbytes
            entries.append(QRhiTextureUploadEntry(z, 0, part))
        upload = QRhiTextureUploadDescription()
        upload.setEntries(entries)
        batch.uploadTexture(self.texture, upload)
        self.upload_bytes += transferred

    def _update_labels(self, batch, layer, revision):
        entries = []
        size = 0
        for z, x, y, data in layer.changed_regions(revision):
            h, w = data.shape
            plane = QRhiTextureSubresourceUploadDescription(data.tobytes())
            plane.setSourceSize(QSize(w, h))
            plane.setDestinationTopLeft(QPoint(x, y))
            plane.setDataStride(data.nbytes//h)
            entries.append(QRhiTextureUploadEntry(z, 0, plane))
            size += data.nbytes
        if entries:
            upload = QRhiTextureUploadDescription()
            upload.setEntries(entries)
            batch.uploadTexture(self.texture, upload)
            self.upload_bytes += size
            if revision is not None:
                self.upload_count += 1
        self.data_revision = layer.source.revision

    def prepare(self, device, target, layer):
        if getattr(layer, "multiple_planes", False):
            key = ("planes", device, target.sampleCount())
            if self.key != key:
                self.release()
                self.group = PlaneResources()
                self.key = key
            before = self.group.upload_count, self.group.upload_bytes
            result = self.group.prepare(device, target, layer)
            self.upload_count += self.group.upload_count-before[0]
            self.upload_bytes += self.group.upload_bytes-before[1]
            self.resident_bytes = self.group.resident_bytes
            return result
        if getattr(layer, "multi_mesh", False):
            from .mesh_device import MeshResources
            key = ("parts", device, target.sampleCount())
            if self.key != key:
                self.release()
                self.group = MeshResources(device, target.sampleCount())
                self.key = key
            before = self.group.upload_count, self.group.upload_bytes
            batch = self.group.prepare(target, layer)
            self.upload_count += self.group.upload_count-before[0]
            self.upload_bytes += self.group.upload_bytes-before[1]
            self.resident_bytes = self.group.resident_bytes
            return batch
        batch = device.nextResourceUpdateBatch()
        try:
            self.enqueue(device, target, layer, batch)
            return batch
        except Exception:
            batch.release()
            raise

    def enqueue(self, device, target, layer, batch, *, clipped=False):
        created = self.setup(device, target, layer, clipped=clipped)
        if isinstance(layer, SurfaceMesh):
            self._mesh(device, batch, layer)
        else:
            self._plane(device, batch, layer, created)
        if self.uploaded is not layer.source:
            self.uploaded = layer.source
            self.upload_count += 1

    def draw(self, cb, size, region=None):
        if self.group is not None:
            self.group.draw(cb, size)
            return
        cb.setGraphicsPipeline(self.block_pipeline if self.blocks_active else self.pipeline)
        if region is not None:
            cb.setViewport(QRhiViewport(*region))
            cb.setScissor(QRhiScissor(*region))
        else:
            cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
        cb.setShaderResources(self.block_bindings if self.blocks_active else self.bindings)
        if self.indices is None:
            cb.setVertexInput(0, [(self.vertex, 0)])
            cb.draw(3)
        else:
            cb.setVertexInput(0, [(self.vertex, 0)], self.indices, 0,
                              QRhiCommandBuffer.IndexFormat.IndexUInt32)
            cb.drawIndexed(self.uploaded.faces.size)


class PlaneResources:
    """同一渲染通道中按物理客户区分片。仅当前可见的源帧拥有独立纹理。"""

    def __init__(self):
        self.states = {}
        self.order = []
        self.upload_count = self.upload_bytes = self.resident_bytes = 0

    def release(self):
        for item in self.states.values():
            item.release()
        self.states.clear()
        self.order.clear()
        self.resident_bytes = 0

    def prepare(self, device, target, layer):
        self.order.clear()
        wanted = {k for k, _, _ in layer.parts}
        if len(wanted) != len(layer.parts) or len(wanted) > 32:
            raise ValueError("plane.slots")
        for k in tuple(self.states):
            if k not in wanted:
                self.states.pop(k).release()
        batch = device.nextResourceUpdateBatch()
        try:
            width, height = target.pixelSize().toTuple()
            for k, (left, top, right, bottom), part in layer.parts:
                x, y = round(left*width), round(top*height)
                end, base = round(right*width), round(bottom*height)
                if not 0 <= x < end <= width or not 0 <= y < base <= height:
                    continue
                item = self.states.get(k)
                if item is None:
                    item = self.states[k] = Resources()
                before = item.upload_count, item.upload_bytes
                item.enqueue(device, target, part, batch, clipped=True)
                self.upload_count += item.upload_count-before[0]
                self.upload_bytes += item.upload_bytes-before[1]
                self.order.append((item, (x, height-base, end-x, base-y)))
            self.resident_bytes = sum(child.resident_bytes for child in self.states.values())
            return batch
        except Exception:
            batch.release()
            raise

    def draw(self, cb, size):
        for item, region in self.order:
            item.draw(cb, size, region)


class AttachmentResources(dict):
    """由宿主在同一渲染通道调度的有界影像层，不保留层对象或旧设备的资源。"""

    upload_count = upload_bytes = 0

    def release(self):
        for state in self.values():
            state.release()
        self.clear()

    def prepare(self, owner, device, target, base, batch):
        current = {}
        for unit in getattr(owner, "_layers", ()):
            if not unit.visible or not hasattr(unit, "_attachment"):
                continue
            layer = unit._attachment(base)
            if layer is None:
                continue
            key = unit._slot
            state = current[key] = self.get(key) or Resources()
            if key not in self:
                self[key] = state
            before = state.upload_count, state.upload_bytes
            state.enqueue(device, target, layer, batch)
            self.upload_count += state.upload_count-before[0]
            self.upload_bytes += state.upload_bytes-before[1]
        for key in tuple(self):
            if key not in current:
                self.pop(key).release()
        return tuple(current.values())


class DeviceSurface(QRhiWidget):
    """单个设备目标。标注和图像在同一遍内提交，避免父子重复绘制。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.state = Resources()
        self.attachments = AttachmentResources()
        self.destroyed.connect(self.attachments.release)
        self.painted = self.error_type = None
        self.renderFailed.connect(self._fail)
        self.destroyed.connect(self.state.release)

    def _fail(self, error=None):
        if self.error_type is None:
            self.error_type = type(error).__name__
            self.failed.emit("rhi.failed")

    def releaseResources(self):
        self.painted = None
        self.state.release()
        self.attachments.release()
        if (owner := self.parentWidget()) is not None and owner._surface is self:
            owner._generation += 1

    def _overlay(self, cb, target, draw):
        from PySide6.QtCanvasPainter import QCanvasPainterFactory, QCanvasRhiPaintDriver
        from ..._instruments.panel_canvas import _DialPainter

        factory = QCanvasPainterFactory.sharedInstance(self.rhi())
        if factory is None or not factory.isValid():
            raise RuntimeError("overlay")
        driver = factory.paintDriver()
        driver.resetForNewFrame()
        driver.beginPaint(cb, target, ink("bg.base"), self.size(), self.devicePixelRatioF())
        try:
            p = _DialPainter(self, factory.painter())
            draw(p)
            p.flush()
        finally:
            driver.endPaint(QCanvasRhiPaintDriver.EndPaintFlag.DoNotRecordRenderPass)
        return driver

    def render(self, cb):
        if self.error_type is not None:
            return
        self.painted = None
        try:
            owner = self.parentWidget()
            version = owner._version
            target = self.renderTarget()
            size = target.pixelSize()
            if size.isEmpty():
                return
            layer = owner._layer()
            overlay = getattr(owner, "_overlay", None)
            driver = self._overlay(cb, target, overlay) if overlay is not None else None
            attached = ()
            if layer is None:
                self.state.release()
                self.attachments.release()
                batch = None
            else:
                batch = self.state.prepare(self.rhi(), target, layer)
                try:
                    attached = self.attachments.prepare(owner, self.rhi(), target, layer, batch)
                except Exception:
                    batch.release()
                    raise
            cb.beginPass(target, ink(getattr(layer, "background", "bg.base")),
                         QRhiDepthStencilClearValue(1., 0), batch)
            try:
                if layer is not None:
                    self.state.draw(cb, size)
                    for state in attached:
                        state.draw(cb, size)
                if driver is not None:
                    driver.renderPaint()
            finally:
                cb.endPass()
            self.painted = version
        except Exception as error:
            self._fail(error)
