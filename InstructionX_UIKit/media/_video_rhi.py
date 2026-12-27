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

from ..components.dialog import overlay_color
from ..theme import T
from ._composition import MediaComposition
from ._frame_layer import FrameLayer
from ._mask_handles import Handles
from ._mask_pixels import Coverage
from .planes import NV12
from ._grade_rhi import GradeAtlas, PARAM_BYTES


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
        self.layers = FrameLayer()
        self.handles = Handles()
        self.coverage = Coverage()
        self.atlas_key = None
        self.uploaded_b = None

    def clear(self):
        for item in reversed(tuple(self.objects.values())):
            if isValid(item):
                item.deleteLater()
        self.objects.clear()
        self.layers = FrameLayer()
        self.handles = Handles()
        self.coverage = Coverage()
        self.atlas_key = None
        self.uploaded_b = None
        self.device = self.key = self.uploaded = None

    def add(self, name, obj):
        self.objects[name] = obj
        return obj

    def prepare(self, device, target, image, second, atlas, mask_size):
        def descriptor(src):
            if isinstance(src, NV12):
                return src.width, src.height, True
            return (*src.size().toTuple(), False)

        key = (descriptor(image), descriptor(second) if second is not None else None, target.sampleCount(),
               atlas.width, atlas.height, mask_size)
        if self.device is device and self.key == key:
            return False
        self.clear()
        self.device = device

        def textures(data, suffix):
            w, h, nv = data
            fmt = QRhiTexture.Format
            frmt = fmt.R8 if nv else fmt.RGBA8
            if not device.isTextureFormatSupported(frmt) or (nv and not device.isTextureFormatSupported(fmt.RG8)):
                raise RuntimeError("media.format")
            picture = _created(self.add("image"+suffix, device.newTexture(frmt, QSize(w, h))))
            chroma = (_created(self.add("uv"+suffix, device.newTexture(fmt.RG8, QSize(w//2, h//2))))
                      if nv else picture)
            return picture, chroma

        picture, chroma = textures(key[0], "")
        other, other_uv = textures(key[1], "B") if key[1] else (picture, chroma)
        table = picture
        if atlas.width:
            table = _created(self.add("atlas", device.newTexture(QRhiTexture.Format.RGBA16F,
                                                                   QSize(atlas.width, atlas.height))))
        mask = picture
        if mask_size:
            mask = _created(self.add("mask", device.newTexture(QRhiTexture.Format.R8, QSize(*mask_size))))
        linear = QRhiSampler.Filter.Linear
        mode = QRhiSampler.AddressMode.ClampToEdge
        sampler = _created(self.add("sampler", device.newSampler(
            linear, linear, QRhiSampler.Filter.None_, mode, mode, mode)))
        uniform = _created(self.add("uniform", device.newBuffer(
            QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, 208+PARAM_BYTES)))
        _created(self.add("vertex", device.newBuffer(
            QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag.VertexBuffer, 24)))
        bindings = self.add("bindings", device.newShaderResourceBindings())
        b = QRhiShaderResourceBinding
        frag = b.StageFlag.FragmentStage
        bindings.setBindings([b.uniformBuffer(0, b.StageFlag.VertexStage | frag, uniform),
                              b.sampledTexture(1, frag, picture, sampler),
                              b.sampledTexture(2, frag, chroma, sampler),
                              b.sampledTexture(3, frag, other, sampler),
                              b.sampledTexture(4, frag, other_uv, sampler),
                              b.sampledTexture(5, frag, table, sampler),
                              b.sampledTexture(6, frag, mask, sampler)])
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

    def upload_mask(self, batch, paths, size):
        patch = self.coverage.update(paths, size)
        if patch is None:
            return 0
        part = QRhiTextureSubresourceUploadDescription(patch.pixels)
        part.setSourceSize(patch.area.size())
        part.setDataStride(patch.area.width())
        part.setDestinationTopLeft(patch.area.topLeft())
        batch.uploadTexture(self.objects["mask"],
                            QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
        return len(patch.pixels)

    def upload(self, batch, image, suffix=""):
        prev = self.uploaded_b if suffix else self.uploaded
        if image is prev or (isinstance(image, QImage) and isinstance(prev, QImage)
                             and image.cacheKey() == prev.cacheKey()):
            return 0
        if isinstance(image, NV12):
            # 两种格式都按原始字节上传。16 位色度平面只是 UV 两字节的容器，不做灰度转换。
            # 保留 NV12 的不可变缓冲至本帧结束。未对齐的行仍用带显式跨度的复制路径。
            for name, data, stride, fmt in (
                    ("image", image.y, image.y_stride, QImage.Format_Grayscale8),
                    ("uv", image.uv, image.uv_stride, QImage.Format_Grayscale16)):
                texture = self.objects[name+suffix]
                size = texture.pixelSize()
                if isinstance(data, QImage):
                    batch.uploadTexture(texture, data)
                    continue
                if stride % 4 == 0:
                    plane = QImage(data, size.width(), size.height(), stride, fmt)
                    if not plane.isNull():
                        batch.uploadTexture(texture, plane)
                        continue
                part = QRhiTextureSubresourceUploadDescription(data)
                part.setSourceSize(size)
                part.setDataStride(stride)
                batch.uploadTexture(texture, QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, part)))
            return image.y_stride*image.height+image.uv_stride*(image.height//2)
        rgba = image if image.format() == QImage.Format_RGBA8888 else image.convertToFormat(QImage.Format_RGBA8888)
        batch.uploadTexture(self.objects["image"+suffix], rgba)
        return rgba.sizeInBytes()


def _side(mapping, device):
    if mapping is None:
        return (0, 0, 1 if device.isYUpInNDC() else -1, 0)+(0,)*16
    frame = mapping.frame
    yuv = frame.image if isinstance(frame.image, NV12) else None
    w, h = frame.source_size
    l, t, cw, ch = mapping.crop
    vw, vh = mapping.viewport
    ox, oy = mapping.source_at(0, 0)
    xx, xy = mapping.source_at(vw, 0)
    yx, yy = mapping.source_at(0, vh)
    limited = yuv and yuv.limited
    return (ox/w, oy/h, 1 if device.isYUpInNDC() else -1, int(bool(yuv)),
            (xx-ox)/w, (xy-oy)/h, (yx-ox)/w, (yy-oy)/h, l/w, t/h, (l+cw)/w, (t+ch)/h,
            16/255 if limited else 0, 255/219 if limited else 1,
            128/255, 255/224 if limited else 1,
            *(yuv.coefficients() if yuv else (0, 0, 0, 0)))


def _constants(mapping, device, bg):
    sides = getattr(mapping, "maps", (mapping, None))
    params = (1, 0, 0, 0)
    if hasattr(mapping, "pair"):
        params = (mapping.cut/mapping.viewport[0], 2 if mapping.mode == "difference" else 1,
                  *({"srgb": 1, "bt709": 2}.get(s.transfer, 0) if s else 0 for s in mapping.pair))
    return pack("=48f", *_side(sides[0], device), *bg.getRgbF(), *_side(sides[1], device), *params)


class VideoSurface(MediaComposition, QRhiWidget):
    """一张全屏三角形完成采样和坐标映射。录入命令与提交回调分开记录。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._init_composition()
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
        self._composition.invalidate()
        self.resources.clear()
        self.stats["resources"] = 0

    def _submitted(self):
        self.stats["submitted"] += 1
        mapping, self._recorded = self._recorded, None
        parent = self.parentWidget()
        if parent and mapping and parent.surface is self:
            parent.owner._painted(mapping)
        if parent and parent.surface is self and parent.retrying and not self._broken:
            parent.recovered()

    def render(self, cb):
        if self._broken:
            return
        try:
            self._draw(cb)
        except Exception as exc:
            self._fail(exc)

    def _draw(self, cb):
        target, device = self.renderTarget(), self.rhi()
        owner = self.parentWidget().owner
        mapping = owner._mapping()
        bg = QColor(T("color.bg.muted"))
        self.stats["api"] = device.backend().name
        state = self.resources
        ready = mapping is not None and mapping.valid
        if ready:
            image = mapping.frame.image
            maps = getattr(mapping, "maps", ())
            second = maps[1].frame.image if maps and all(maps) else None
            atlas = GradeAtlas(getattr(mapping, "grade", None))
            paths = (owner._masks.current() if owner._masks.gpu(mapping) and owner._state == "ready" else ())
            mask_size = mapping.frame.source_size if any(m.closed for m in paths) else None
            created = state.prepare(device, target, image, second, atlas, mask_size)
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
                other_size = state.upload(batch, second, "B") if second is not None else 0
                table_bytes = atlas.upload(state, batch)
                handle_bytes = state.handles.update(state, target, batch, mapping, owner._masks, paths)
                layer_bytes = state.layers.update(state, target, batch, mapping, owner)
                self.stats["resources"] = len(state.objects)
                mask_bytes = state.upload_mask(batch, paths, mask_size) if mask_size else 0
                tone = overlay_color().getRgbF() if mask_size else (0, 0, 0, 0)
                constants = _constants(mapping, device, bg)+atlas.constants+pack("=4f", *tone)
                batch.updateDynamicBuffer(resources["uniform"], 0, constants)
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
                state.layers.draw(resources, cb)
                state.handles.draw(resources, cb)
                self.stats["layer_bytes"] = self.stats.get("layer_bytes", 0)+layer_bytes
                self.stats["upload_bytes"] += size+other_size+table_bytes+mask_bytes+handle_bytes+layer_bytes
                self.stats["handle_bytes"] = self.stats.get("handle_bytes", 0)+handle_bytes
                self.stats["mask_bytes"] = self.stats.get("mask_bytes", 0)+mask_bytes
                self.stats["atlas_uploads"] = self.stats.get("atlas_uploads", 0)+int(table_bytes > 0)
                self.stats["uploads"] += int(size > 0)+int(other_size > 0)
                state.uploaded, state.uploaded_b = image, second
        finally:
            cb.endPass()
        self._recorded = mapping
        self._composition.painted(self)
