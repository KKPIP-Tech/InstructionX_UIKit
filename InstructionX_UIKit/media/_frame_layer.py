# -*- coding: utf-8 -*-
"""与视频同帧的只读图层。按逻辑裁剪范围绘制，合成只传递该区域的真实物理像素。"""

from functools import lru_cache
from pathlib import Path
from struct import pack

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QImage, QPainter, QRhiBuffer, QRhiGraphicsPipeline, QRhiShaderResourceBinding, QRhiShaderStage,
    QRhiTexture, QRhiVertexInputAttribute, QRhiVertexInputBinding, QRhiVertexInputLayout, QShader,
)


@lru_cache(maxsize=2)
def _shader(stage):
    name = Path(__file__).with_name("shaders") / f"overlay.{stage}.qsb"
    shader = QShader.fromSerialized(name.read_bytes())
    if not shader.isValid():
        raise RuntimeError("media.overlay")
    return shader


class FrameLayer:
    """只保留当前设备上一套纹理、绑定和管线。隐藏或更改尺寸后不引用上一帧图像。"""

    _keys = ("layerPipe", "layerBindings", "layerArea", "layerQuad", "layerPixels")

    def __init__(self):
        self.size = self.key = None
        self.visible = False

    def _release(self, state):
        for key in self._keys:
            if item := state.objects.pop(key, None):
                item.deleteLater()
        self.size = self.key = None
        self.visible = False

    def _prepare(self, state, target, batch, size):
        if self.size == size:
            return
        self._release(state)

        def new(name, obj):
            state.add(name, obj)
            if not obj.create():
                raise RuntimeError("media."+name)
            return obj

        device = state.device
        pixels = new("layerPixels", device.newTexture(QRhiTexture.Format.RGBA8, size))
        b = QRhiBuffer
        quad = new("layerQuad", device.newBuffer(b.Type.Immutable, b.UsageFlag.VertexBuffer, 32))
        batch.uploadStaticBuffer(quad, 0, pack("=8f", 0, 0, 1, 0, 0, 1, 1, 1))
        params = new("layerArea", device.newBuffer(b.Type.Dynamic, b.UsageFlag.UniformBuffer, 16))
        s = QRhiShaderResourceBinding
        bundle = device.newShaderResourceBindings()
        bundle.setBindings([s.uniformBuffer(0, s.StageFlag.VertexStage, params),
                            s.sampledTexture(1, s.StageFlag.FragmentStage, pixels, state.objects["sampler"])])
        new("layerBindings", bundle)
        pipeline = device.newGraphicsPipeline()
        stage = QRhiShaderStage
        pipeline.setShaderStages([stage(stage.Type.Vertex, _shader("vert")),
                                  stage(stage.Type.Fragment, _shader("frag"))])
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(8)])
        attr = QRhiVertexInputAttribute
        layout.setAttributes([attr(0, 0, attr.Format.Float2, 0)])
        pipeline.setVertexInputLayout(layout)
        pipeline.setShaderResourceBindings(bundle)
        pipeline.setSampleCount(target.sampleCount())
        pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
        pipeline.setTopology(QRhiGraphicsPipeline.Topology.TriangleStrip)
        blend = QRhiGraphicsPipeline.TargetBlend()
        blend.enable = True
        pipeline.setTargetBlends([blend])
        new("layerPipe", pipeline)
        self.size = size

    def update(self, state, target, batch, mapping, owner):
        entries = owner._frame_entries(mapping)
        if not entries:
            if self.size:
                self._release(state)
            return 0
        width, height = target.pixelSize().toTuple()
        sx, sy = width/mapping.viewport[0], height/mapping.viewport[1]
        rect = QRectF()
        for _, area, _ in entries:
            rect = rect.united(area)
        region = QRectF(rect.x()*sx, rect.y()*sy, rect.width()*sx, rect.height()*sy).toAlignedRect()
        area = region.intersected(QRectF(0, 0, width, height).toRect())
        if area.isEmpty():
            self.visible = False
            return 0
        self._prepare(state, target, batch, area.size())
        flip = 1 if state.device.isYUpInNDC() else -1
        values = pack("=4f", 2*area.x()/width-1, (1-2*area.y()/height)*flip,
                      2*area.width()/width, -2*area.height()/height*flip)
        batch.updateDynamicBuffer(state.objects["layerArea"], 0, values)
        self.visible = True
        font = owner.viewport().font()
        key = None
        if all(token is not None for _, _, token in entries):
            frame = mapping.frame
            key = (owner._layer_version, mapping.revision, mapping.viewport, sx, sy, font, area,
                   frame.source_id, frame.epoch, frame.clip_id, frame.source_size, mapping.forward, mapping.crop,
                   tuple((bounds, token) for _, bounds, token in entries))
            if self.key == key:
                return 0
        image = QImage(area.size(), QImage.Format_RGBA8888_Premultiplied)
        if image.isNull():
            raise MemoryError("media.overlay")
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            painter.setFont(font)
            painter.translate(-area.x(), -area.y())
            painter.scale(sx, sy)
            owner._draw_frame_layers(painter, mapping, entries)
        batch.uploadTexture(state.objects["layerPixels"], image)
        self.key = key
        return image.sizeInBytes()

    def draw(self, resources, cb):
        if self.visible:
            cb.setGraphicsPipeline(resources["layerPipe"])
            cb.setShaderResources(resources["layerBindings"])
            cb.setVertexInput(0, [(resources["layerQuad"], 0)])
            cb.draw(4)
