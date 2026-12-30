# -*- coding: utf-8 -*-
"""视频合成后的第二次绘制。实例化圆角轮廓、节点和切线，无需上传整张背板。"""

from array import array
from functools import lru_cache
from math import ceil, hypot, log2
from pathlib import Path
from struct import pack

from PySide6.QtGui import (
    QColor, QRhiBuffer, QRhiGraphicsPipeline, QRhiShaderResourceBinding, QRhiShaderStage,
    QRhiVertexInputAttribute, QRhiVertexInputBinding, QRhiVertexInputLayout, QShader, QTransform,
)
from ..theme import T


@lru_cache(maxsize=2)
def _stage(stage):
    shader = QShader.fromSerialized((Path(__file__).with_name("shaders") / f"handles.{stage}.qsb").read_bytes())
    if not shader.isValid():
        raise RuntimeError("media.handles")
    return shader


def _geometry(mask, scale, editable, selected, closure=None):
    # 以物理像素误差细分贝塞尔曲线，放大时按更细的档位重建。直边直接保留精确端点。
    lines = array("f")
    if any(any(n.incoming) or any(n.outgoing) for n in mask.nodes):
        path = mask.path()
        for poly in path.toSubpathPolygons(QTransform.fromScale(scale, scale)):
            points = [(q.x()/scale, q.y()/scale) for q in poly]
            for a, b in zip(points, points[1:]):
                lines.extend((*a, *b, 0))
    else:
        for i in range(len(mask.nodes)-int(not mask.closed)):
            a, b = mask.nodes[i], mask.nodes[(i+1) % len(mask.nodes)]
            lines.extend((*a.point, *b.point, 0))
    if editable:
        active = None
        for node in mask.nodes:
            if node.id == selected:
                active = node
            else:
                lines.extend((*node.point, *node.point, 2 if node.id == closure else 1))
        if active:
            x, y = active.point
            for dx, dy in (active.incoming, active.outgoing):
                if dx or dy:
                    tip = (x+dx, y+dy)
                    lines.extend((x, y, *tip, 4, *tip, *tip, 3))
            lines.extend((x, y, x, y, 2))
    return lines.tobytes()


def _constants(mapping, w, h, device):
    t = mapping.forward
    sx, sy = w/mapping.viewport[0], h/mapping.viewport[1]
    left, top, cw, ch = mapping.crop
    x, y = mapping.source_at(0, 0)
    xx, xy = mapping.source_at(mapping.viewport[0], 0)
    yx, yy = mapping.source_at(0, mapping.viewport[1])
    return pack("=32f", t.m11()*sx, t.m12()*sy, t.m21()*sx, t.m22()*sy,
                t.dx()*sx, t.dy()*sy, (sx+sy)/2, 1 if device.isYUpInNDC() else -1,
                w, h, 1/w, 1/h, x, y, 0, 0, xx-x, xy-y, yx-x, yy-y, left, top, left+cw, top+ch,
                *QColor(T("color.primary")).getRgbF(), *QColor(T("color.bg.base")).getRgbF())


class Handles:
    """每个设备保留当前路径集，顶点缓冲按需扩展并在缩小后回收。"""

    def __init__(self):
        self.cache = {}
        self.count = self.capacity = 0
        self.hover = None

    def _prepare(self, state, target, batch):
        dev = state.device
        key = "outline"
        if key in state.objects:
            return 0

        def new(key, obj):
            state.add(key, obj)
            if not obj.create():
                raise RuntimeError("media."+key)
            return obj

        buf = QRhiBuffer
        quad = new("corners", dev.newBuffer(buf.Type.Immutable, buf.UsageFlag.VertexBuffer, 32))
        batch.uploadStaticBuffer(quad, 0, pack("=8f", 0, -1, 1, -1, 0, 1, 1, 1))
        uniform = new("strokeParams", dev.newBuffer(buf.Type.Dynamic, buf.UsageFlag.UniformBuffer, 128))
        binding = QRhiShaderResourceBinding
        both = binding.StageFlag.VertexStage | binding.StageFlag.FragmentStage
        bindings = dev.newShaderResourceBindings()
        bindings.setBindings([binding.uniformBuffer(0, both, uniform)])
        new("strokeBindings", bindings)
        pipeline = dev.newGraphicsPipeline()
        stage = QRhiShaderStage
        pipeline.setShaderStages([stage(stage.Type.Vertex, _stage("vert")),
                                  stage(stage.Type.Fragment, _stage("frag"))])
        layout = QRhiVertexInputLayout()
        vertex = QRhiVertexInputBinding
        attr = QRhiVertexInputAttribute
        layout.setBindings([vertex(8), vertex(20, vertex.Classification.PerInstance)])
        layout.setAttributes([attr(0, 0, attr.Format.Float2, 0), attr(1, 1, attr.Format.Float4, 0),
                              attr(1, 2, attr.Format.Float, 16)])
        pipeline.setVertexInputLayout(layout)
        pipeline.setTopology(QRhiGraphicsPipeline.Topology.TriangleStrip)
        pipeline.setShaderResourceBindings(bindings)
        pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
        pipeline.setSampleCount(target.sampleCount())
        blend = QRhiGraphicsPipeline.TargetBlend()
        blend.enable = True
        pipeline.setTargetBlends([blend])
        new(key, pipeline)
        return 32

    def update(self, state, target, batch, mapping, tool, paths):
        if not paths:
            self.count = 0
            self.cache.clear()
            self.hover = None
            return 0
        w, h = target.pixelSize().toTuple()
        t = mapping.forward
        sv = hypot(t.m11(), t.m12()) + hypot(t.m21(), t.m22())
        scale = 2.**ceil(log2(max(1., sv*w/mapping.viewport[0])))
        visible = not tool.read_only and tool.viewer.tool in tool.names
        hover = mapping.source_at(*tool.hover.toTuple()) if tool.hover is not None else None
        changed = hover != self.hover or tuple(self.cache) != tuple(m.id for m in paths)
        cache, pieces = {}, []
        for mask in paths:
            editable = visible and not mask.locked
            selected = tool.node if tool.active == mask.id else None
            key = mask, scale, editable, selected, tool.closure_node(mask)
            prev = self.cache.get(mask.id)
            if prev and prev[0] == key:
                payload = prev[1]
            else:
                changed = True
                payload = _geometry(*key)
            cache[mask.id] = key, payload
            pieces.append(payload)
            if not mask.closed and mask.nodes and hover:
                pieces.append(pack("=5f", *mask.nodes[-1].point, *hover, 0))
        self.cache, self.hover = cache, hover
        total = sum(map(len, pieces))
        self.count = total//20
        if not self.count:
            return 0
        size = self._prepare(state, target, batch)
        uniforms = _constants(mapping, w, h, state.device)
        batch.updateDynamicBuffer(state.objects["strokeParams"], 0, uniforms)
        if not changed:
            return size
        if total > self.capacity or (self.capacity > 1024 and total < self.capacity//4):
            old = state.objects.pop("instances", None)
            if old:
                old.deleteLater()
            self.capacity = max(1024, 1 << (total-1).bit_length())
            buf = QRhiBuffer
            vbo = state.add("instances", state.device.newBuffer(buf.Type.Dynamic, buf.UsageFlag.VertexBuffer,
                                                                  self.capacity))
            if not vbo.create():
                raise RuntimeError("media.instances")
        batch.updateDynamicBuffer(state.objects["instances"], 0, b"".join(pieces))
        return size+total

    def draw(self, resources, cb):
        if self.count:
            cb.setGraphicsPipeline(resources["outline"])
            cb.setShaderResources(resources["strokeBindings"])
            cb.setVertexInput(0, [(resources["corners"], 0), (resources["instances"], 0)])
            cb.draw(4, self.count)
