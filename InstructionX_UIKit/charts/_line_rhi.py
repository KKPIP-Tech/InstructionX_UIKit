# -*- coding: utf-8 -*-
"""独立 QRhi 折线图元。仅在宿主显式使用原型且有真实窗口时加载。"""

from pathlib import Path
import struct

from PySide6.QtCore import Signal
from PySide6.QtGui import (
    QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline, QRhiShaderResourceBinding,
    QRhiShaderStage, QRhiVertexInputAttribute, QRhiVertexInputBinding, QRhiVertexInputLayout,
    QRhiViewport, QShader,
)
from PySide6.QtWidgets import QRhiWidget
from shiboken6 import isValid

from ._line_geometry import line_vertices


def _shader(filename: str) -> QShader:
    data = (Path(__file__).with_name("shaders") / filename).read_bytes()
    shader = QShader.fromSerialized(data)
    if not shader.isValid():
        raise RuntimeError(f"无法读取着色器 {filename}")
    return shader


class _Resources:
    """显式持有一组设备资源，窗口切换或销毁时按依赖顺序释放。"""

    def __init__(self):
        self.device = self.pipeline = self.bindings = self.uniform = self.vertex = None
        self.upload_key = None
        self.vertex_count = 0

    def clear(self):
        for name in ("pipeline", "bindings", "vertex", "uniform"):
            item = getattr(self, name)
            if item is not None and isValid(item):
                item.deleteLater()
            setattr(self, name, None)
        self.device = self.upload_key = None
        self.vertex_count = 0


class LineRhiSurface(QRhiWidget):
    """使用 Qt 自动选择的设备，逐批上传单条等间距实线。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._state = _Resources()
        self.destroyed.connect(self._state.clear)
        self._failed = False
        self.renderFailed.connect(self._render_failed)
        self.stats = dict(uploads=0, upload_bytes=0, draws=0, buffer_bytes=0,
                          vertices=0, backend="", buffer_id=0)

    def _render_failed(self, message="当前窗口无法初始化 QRhi"):
        if not self._failed:
            self._failed = True
            self.failed.emit(str(message))

    def releaseResources(self):
        self._state.clear()
        self.stats.update(buffer_bytes=0, buffer_id=0, vertices=0)

    def initialize(self, cb):
        if self._failed:
            return
        try:
            self._initialize()
        except Exception as exc:
            self.releaseResources()
            self._render_failed(exc)

    def _initialize(self):
        state = self._state
        device = self.rhi()
        if state.device is device and state.pipeline is not None:
            return
        self.releaseResources()
        state.device = device
        self.stats["backend"] = device.backend().name
        state.uniform = device.newBuffer(QRhiBuffer.Type.Dynamic,
                                         QRhiBuffer.UsageFlag.UniformBuffer, 32)
        if not state.uniform.create():
            raise RuntimeError("无法创建折线参数缓冲区")
        state.bindings = device.newShaderResourceBindings()
        state.bindings.setBindings([QRhiShaderResourceBinding.uniformBuffer(
            0, QRhiShaderResourceBinding.StageFlag.VertexStage, state.uniform,
        )])
        if not state.bindings.create():
            raise RuntimeError("无法绑定折线参数")
        pipeline = state.pipeline = device.newGraphicsPipeline()
        pipeline.setShaderStages([
            QRhiShaderStage(QRhiShaderStage.Type.Vertex, _shader("line.vert.qsb")),
            QRhiShaderStage(QRhiShaderStage.Type.Fragment, _shader("line.frag.qsb")),
        ])
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(24)])
        attr = QRhiVertexInputAttribute
        layout.setAttributes([attr(0, 0, attr.Format.Float2, 0),
                              attr(0, 1, attr.Format.Float4, 8)])
        pipeline.setVertexInputLayout(layout)
        pipeline.setTopology(QRhiGraphicsPipeline.Topology.Triangles)
        blend = QRhiGraphicsPipeline.TargetBlend()
        blend.enable = True
        pipeline.setTargetBlends([blend])
        pipeline.setShaderResourceBindings(state.bindings)
        pipeline.setRenderPassDescriptor(self.renderTarget().renderPassDescriptor())
        pipeline.setSampleCount(self.renderTarget().sampleCount())
        if not pipeline.create():
            raise RuntimeError("无法创建折线绘制管线")

    def _prepare(self, width, height):
        state = self._state
        device = state.device
        owner = self.parentWidget()
        geometry = owner._geometry(width, height)
        payload = None
        if geometry is not state.upload_key:
            vertices = line_vertices(geometry)
            size = vertices.nbytes
            if size and (state.vertex is None or state.vertex.size() < size):
                if state.vertex is not None:
                    state.vertex.deleteLater()
                state.vertex = device.newBuffer(
                    QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.VertexBuffer,
                    1 << (size - 1).bit_length(),
                )
                if not state.vertex.create():
                    raise RuntimeError("无法分配折线顶点缓冲区")
                self.stats.update(buffer_bytes=state.vertex.size(),
                                  buffer_id=state.vertex.globalResourceId())
            if size:
                payload = vertices.tobytes()
            state.vertex_count = len(vertices)
            self.stats["vertices"] = len(vertices)
        direction = 1.0 if device.isYUpInNDC() else -1.0
        params = struct.pack("=8f", 2 / width, -2 * direction / height,
                             -1.0, direction, *owner._stroke_color().getRgbF())
        updates = device.nextResourceUpdateBatch()
        try:
            updates.updateDynamicBuffer(state.uniform, 0, params)
            if payload:
                updates.updateDynamicBuffer(state.vertex, 0, payload)
                self.stats["uploads"] += 1
                self.stats["upload_bytes"] += len(payload)
            state.upload_key = geometry
            return updates
        except Exception:
            updates.release()
            raise

    def render(self, cb):
        if self._failed:
            return
        state = self._state
        try:
            target = self.renderTarget()
            width, height = target.pixelSize().toTuple()
            if not width or not height:
                return
            background = self.parentWidget()._background_color()
            updates = self._prepare(width, height)
            cb.beginPass(target, background, QRhiDepthStencilClearValue(1.0, 0), updates)
            try:
                if state.vertex_count:
                    cb.setGraphicsPipeline(state.pipeline)
                    cb.setViewport(QRhiViewport(0, 0, width, height))
                    cb.setShaderResources(state.bindings)
                    cb.setVertexInput(0, [(state.vertex, 0)])
                    cb.draw(state.vertex_count)
                    self.stats["draws"] += 1
            finally:
                cb.endPass()
        except Exception as exc:
            self._render_failed(exc)
