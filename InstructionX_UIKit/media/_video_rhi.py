# -*- coding: utf-8 -*-
"""跨后端视频纹理。资源只属于当前设备，不保留宿主可写缓冲。"""

from functools import lru_cache
from pathlib import Path
from struct import pack

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import (
    QColor, QImage, QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline, QRhiSampler,
    QRhiShaderResourceBinding, QRhiShaderStage, QRhiTexture, QRhiTextureSubresourceUploadDescription,
    QRhiTextureUploadDescription, QRhiTextureUploadEntry, QRhiVertexInputAttribute,
    QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport, QShader,
)
from PySide6.QtWidgets import QRhiWidget
from shiboken6 import isValid

from ..theme import T
from .planes import NV12


@lru_cache(maxsize=2)
def _shader(stage):
    data = (Path(__file__).with_name("shaders") / f"media.{stage}.qsb").read_bytes()
    value = QShader.fromSerialized(data)
    if not value.isValid():
        raise RuntimeError("media.shader")
    return value


def _created(resource):
    if not resource.create():
        raise RuntimeError(type(resource).__name__)
    return resource


class _TextureSet:
    """持有最近成功上传的图像。QRhi 的更新批次复制或共享数据直到消费完毕。"""

    def __init__(self):
        self.device = self.key = self.uploaded = None
        self.objects = {}

    def clear(self):
        for item in reversed(tuple(self.objects.values())):
            if isValid(item):
                item.deleteLater()
        self.objects.clear()
        self.device = self.key = self.uploaded = None

    def add(self, name, obj):
        self.objects[name] = obj
        return obj

    def prepare(self, device, target, image):
        nv = isinstance(image, NV12)
        w, h = (image.width, image.height) if nv else image.size().toTuple()
        key = (w, h, nv, target.sampleCount())
        if self.device is device and self.key == key:
            return False
        self.clear()
        self.device = device
        fmt = QRhiTexture.Format
        frmt = fmt.R8 if nv else fmt.RGBA8
        if not device.isTextureFormatSupported(frmt) or (nv and not device.isTextureFormatSupported(fmt.RG8)):
            raise RuntimeError("media.format")
        picture = _created(self.add("image", device.newTexture(frmt, QSize(w, h))))
        chroma = (_created(self.add("uv", device.newTexture(fmt.RG8, QSize(w//2, h//2))))
                  if nv else picture)
        linear = QRhiSampler.Filter.Linear
        mode = QRhiSampler.AddressMode.ClampToEdge
        sampler = _created(self.add("sampler", device.newSampler(
            linear, linear, QRhiSampler.Filter.None_, mode, mode, mode)))
        uniform = _created(self.add("uniform", device.newBuffer(
            QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, 96)))
        _created(self.add("vertex", device.newBuffer(
            QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag.VertexBuffer, 24)))
        bindings = self.add("bindings", device.newShaderResourceBindings())
        b = QRhiShaderResourceBinding
        frag = b.StageFlag.FragmentStage
        bindings.setBindings([b.uniformBuffer(0, b.StageFlag.VertexStage | frag, uniform),
                              b.sampledTexture(1, frag, picture, sampler),
                              b.sampledTexture(2, frag, chroma, sampler)])
        _created(bindings)
        p = self.add("pipeline", device.newGraphicsPipeline())
        stage = QRhiShaderStage
        p.setShaderStages([stage(stage.Type.Vertex, _shader("vert")),
                           stage(stage.Type.Fragment, _shader("frag"))])
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(8)])
        attr = QRhiVertexInputAttribute
        layout.setAttributes([attr(0, 0, attr.Format.Float2, 0)])
        p.setVertexInputLayout(layout)
        p.setTopology(QRhiGraphicsPipeline.Topology.Triangles)
        p.setShaderResourceBindings(bindings)
        p.setSampleCount(target.sampleCount())
        p.setRenderPassDescriptor(target.renderPassDescriptor())
        _created(p)
        self.key = key
        return True

    def upload(self, batch, image):
        if image is self.uploaded:
            return 0
        if isinstance(image, NV12):
            for name, data, stride in (("image", image.y, image.y_stride), ("uv", image.uv, image.uv_stride)):
                part = QRhiTextureSubresourceUploadDescription(data)
                part.setSourceSize(self.objects[name].pixelSize())
                part.setDataStride(stride)
                batch.uploadTexture(self.objects[name],
                                    QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
            return len(image.y)+len(image.uv)
        rgba = image if image.format() == QImage.Format_RGBA8888 else image.convertToFormat(QImage.Format_RGBA8888)
        batch.uploadTexture(self.objects["image"], rgba)
        return rgba.sizeInBytes()


def _constants(mapping, device, bg):
    frame = mapping.frame
    yuv = frame.image if isinstance(frame.image, NV12) else None
    w, h = frame.source_size
    l, t, cw, ch = mapping.crop
    vw, vh = mapping.viewport
    ox, oy = mapping.source_at(0, 0)
    xx, xy = mapping.source_at(vw, 0)
    yx, yy = mapping.source_at(0, vh)
    limited = yuv and yuv.limited
    return pack("=24f", ox/w, oy/h, 1 if device.isYUpInNDC() else -1, int(bool(yuv)),
                (xx-ox)/w, (xy-oy)/h, (yx-ox)/w, (yy-oy)/h, l/w, t/h, (l+cw)/w, (t+ch)/h,
                16/255 if limited else 0, 255/219 if limited else 1,
                128/255, 255/224 if limited else 1,
                *(yuv.coefficients() if yuv else (0, 0, 0, 0)), *bg.getRgbF())


class VideoSurface(QRhiWidget):
    """一张全屏三角形完成采样和坐标映射。录入命令与提交回调分开记录。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.resources = _TextureSet()
        self.destroyed.connect(self.resources.clear)
        self.renderFailed.connect(self._fail)
        self.frameSubmitted.connect(self._submitted)
        self._broken = False
        self._recorded = None
        self.stats = dict(api="", uploads=0, upload_bytes=0, submitted=0, resources=0)

    def _fail(self, error="media.rhi"):
        if not self._broken:
            self._broken = True
            self.failed.emit(str(error))

    def initialize(self, cb):
        if self.rhi() is not self.resources.device:
            self.releaseResources()

    def releaseResources(self):
        self._recorded = None
        self.resources.clear()
        self.stats["resources"] = 0

    def _submitted(self):
        self.stats["submitted"] += 1
        mapping, self._recorded = self._recorded, None
        parent = self.parentWidget()
        if parent and mapping and parent.surface is self:
            parent.owner._painted(mapping)

    def render(self, cb):
        if self._broken:
            return
        try:
            self._draw(cb)
        except Exception as exc:
            self._fail(exc)

    def _draw(self, cb):
        target, device = self.renderTarget(), self.rhi()
        mapping = self.parentWidget().owner._mapping()
        bg = QColor(T("color.bg.muted"))
        self.stats["api"] = device.backend().name
        state = self.resources
        ready = mapping is not None and mapping.valid
        if ready:
            image = mapping.frame.image
            created = state.prepare(device, target, image)
            self.stats["resources"] = len(state.objects)
            self.stats["format"] = "NV12" if isinstance(image, NV12) else "RGBA8"
        elif mapping is None:
            state.clear()
            self.stats["resources"] = 0
        batch = device.nextResourceUpdateBatch()
        resources = state.objects
        try:
            if ready:
                if created:
                    batch.uploadStaticBuffer(resources["vertex"], 0, pack("=6f", 0, 0, 2, 0, 0, 2))
                size = state.upload(batch, image)
                batch.updateDynamicBuffer(resources["uniform"], 0, _constants(mapping, device, bg))
        except Exception:
            batch.release()
            raise
        cb.beginPass(target, bg, QRhiDepthStencilClearValue(1, 0), batch)
        try:
            if ready:
                width, height = target.pixelSize().toTuple()
                cb.setGraphicsPipeline(resources["pipeline"])
                cb.setViewport(QRhiViewport(0, 0, width, height))
                cb.setShaderResources(resources["bindings"])
                cb.setVertexInput(0, [(resources["vertex"], 0)])
                cb.draw(3)
                self.stats["upload_bytes"] += size
                self.stats["uploads"] += int(size > 0)
                state.uploaded = image
        finally:
            cb.endPass()
        self._recorded = mapping
