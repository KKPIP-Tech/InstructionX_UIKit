# -*- coding: utf-8 -*-
"""波形使用 Canvas 画刻度、网格和文字，QRhi 在同一帧实例化抗锯齿线段。"""

from struct import pack

import numpy as np
from PySide6.QtGui import (
    QRhi, QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline, QRhiScissor,
    QRhiShaderResourceBinding, QRhiShaderStage, QRhiVertexInputAttribute,
    QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport,
)

from .device import DeviceSurface, shader
from .view import ink


def _pipeline(state, device, target):
    binding = QRhiShaderResourceBinding
    attr = QRhiVertexInputAttribute
    vertex = QRhiVertexInputBinding
    state.uniform = state._buffer(device, QRhiBuffer.UsageFlag.UniformBuffer, 16, True)
    state.bindings = device.newShaderResourceBindings()
    state.bindings.setBindings([binding.uniformBuffer(0, binding.StageFlag.VertexStage, state.uniform)])
    if not state.bindings.create():
        raise RuntimeError("wave.bindings")
    layout = QRhiVertexInputLayout()
    instance = vertex.Classification.PerInstance
    layout.setBindings([vertex(28), vertex(8, instance), vertex(8, instance)])
    layout.setAttributes([attr(0, 0, attr.Format.Float2, 0), attr(0, 1, attr.Format.Float4, 8),
                          attr(0, 4, attr.Format.Float, 24),
                          attr(1, 2, attr.Format.Float2, 0), attr(2, 3, attr.Format.Float2, 0)])
    pipeline = state.pipeline = device.newGraphicsPipeline()
    pipeline.setShaderStages([
        QRhiShaderStage(QRhiShaderStage.Type.Vertex, shader("wave.vert")),
        QRhiShaderStage(QRhiShaderStage.Type.Fragment, shader("wave.frag")),
    ])
    pipeline.setVertexInputLayout(layout)
    pipeline.setTopology(QRhiGraphicsPipeline.Topology.TriangleStrip)
    pipeline.setShaderResourceBindings(state.bindings)
    pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
    pipeline.setSampleCount(target.sampleCount())
    pipeline.setFlags(QRhiGraphicsPipeline.Flag.UsesScissor)
    blend = QRhiGraphicsPipeline.TargetBlend()
    blend.enable = True
    pipeline.setTargetBlends([blend])
    if not pipeline.create():
        raise RuntimeError("wave.pipeline")


class _Lines:
    """限制每帧的暂存和绘制数，过密或缺失的通道继续用 Canvas 保峰分段。"""

    def __init__(self, width, height, dpr):
        self.bounds = (0, 0, width, height)
        self.dpr = dpr
        self.lines = []
        self.bytes = 0

    def _append(self, clip, data, count, color, radius):
        # 四个端帽包围顶点和通道颜色在前，后面用两个错位绑定引用同一份点。
        stroke = (*color[:3], radius, color[3])
        head = pack("=28f", *(v for corner in ((0., -1.), (0., 1.), (1., -1.), (1., 1.))
                              for v in (*corner, *stroke)))
        self.lines.append((clip, count, head + data))
        self.bytes += len(head) + len(data)

    def trace(self, lane, data, width, stroke):
        rect, dpr = lane.rect, self.dpr
        start, stop = lane.span
        a, b = data.range_indices(lane.span)
        count = b - a
        if (count < 2 or not data.continuous(a, b-1) or len(self.lines) >= 256
                or self.bytes + 240 + 8*count > 16 << 20):
            return False
        # 仅有限的可见曲线使用实例化绘制，绝不在无界长度的信号上逐点直绘。
        x, y, right, bottom = (round(v*dpr) for v in (rect.x(), rect.y(), rect.right(), rect.bottom()))
        x, y = max(0, x), max(0, y)
        right, bottom = min(self.bounds[2], right), min(self.bounds[3], bottom)
        if x >= right or y >= bottom or count > 16*(right-x):
            return False
        points = np.empty((count, 2), dtype=np.float32)
        points[:, 0] = rect.x()*dpr+(data.times[a:b]-start)*(rect.width()*dpr/(stop-start))
        points[:, 1] = lane.zero*dpr-data.values[a:b]*(lane.scale*dpr)
        if not np.isfinite(points).all() or np.max(np.abs(points[:, 1])) > 1.e7:
            return False
        # 同一行的虚线和曲线成对提交，回退时保留原始遮挡顺序。
        base = pack("=4f", rect.left()*dpr, lane.zero*dpr, rect.right()*dpr, lane.zero*dpr)
        self._append(self.bounds, base, 2, stroke.color().getRgbF(), -.5*stroke.widthF()*dpr)
        self._append((x, y, right, bottom), points.tobytes(), count, ink(lane.role).getRgbF(), width*dpr*.5)
        return True


class WaveSurface(DeviceSurface):
    """同一 QRhi 目标保留完整的 Canvas 参考绘制，不在 CPU 重画底图。"""

    def render(self, cb):
        if self.error_type is not None:
            return
        self.painted = None
        try:
            owner = self.parentWidget()
            target = self.renderTarget()
            size = target.pixelSize()
            if size.isEmpty():
                return
            version = owner._version
            device, state = self.rhi(), self.state
            width, height = size.toTuple()
            lines = _Lines(width, height, self.devicePixelRatioF())
            segments = lines.lines

            def draw(p):
                if (owner._input.ring is not None and owner._style == "scroll"
                        and not (owner._layer_tool and owner._layer_tool.visible)
                        and owner._cursor is None and not owner._event_index
                        and getattr(owner, "_arrangement", "synchronous") == "synchronous"
                        and device.isFeatureSupported(QRhi.Feature.Instancing)):
                    p.wave_lines = lines
                owner._paint(p)

            driver = self._overlay(cb, target, draw)
            batch = None
            if segments:
                key = (device, target.sampleCount())
                if state.key != key:
                    state.release()
                    _pipeline(state, device, target)
                    state.key = key
                payload = b"".join(record[2] for record in segments)
                length = len(payload)
                if state.vertex is None or state.vertex.size() < length:
                    if state.vertex is not None:
                        state.resident_bytes -= state.vertex.size()
                        state.vertex.deleteLater()
                        state.vertex = None
                    state.vertex = state._buffer(device, QRhiBuffer.UsageFlag.VertexBuffer,
                                                 1 << (length-1).bit_length(), True)
                direction = 1. if device.isYUpInNDC() else -1.
                batch = device.nextResourceUpdateBatch()
                try:
                    batch.updateDynamicBuffer(state.vertex, 0, payload)
                    batch.updateDynamicBuffer(state.uniform, 0, pack("=4f", 2./width, -2.*direction/height,
                                                                    -1., direction))
                except Exception:
                    batch.release()
                    raise
                state.upload_count += 1
                state.upload_bytes += length
            cb.beginPass(target, ink("medical.scope"), QRhiDepthStencilClearValue(1., 0), batch)
            try:
                driver.renderPaint()
                if segments:
                    cb.setGraphicsPipeline(state.pipeline)
                    cb.setViewport(QRhiViewport(0, 0, width, height))
                    cb.setShaderResources(state.bindings)
                    offset = 0
                    for clip, count, data in segments:
                        cb.setScissor(QRhiScissor(clip[0], height-clip[3], clip[2]-clip[0], clip[3]-clip[1]))
                        pos = offset + 112
                        cb.setVertexInput(0, [(state.vertex, offset), (state.vertex, pos), (state.vertex, pos+8)])
                        cb.draw(4, count-1)
                        offset += len(data)
            finally:
                cb.endPass()
            self.painted = version
        except Exception as error:
            self._fail(error)
