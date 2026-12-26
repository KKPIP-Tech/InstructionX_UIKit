# -*- coding: utf-8 -*-
"""跨后端的分区网格。每个分区只在几何或材质变化时上传，视角只更新矩阵。"""

import numpy as np
from PySide6.QtGui import (
    QImage, QRhi, QRhiBuffer, QRhiCommandBuffer, QRhiGraphicsPipeline as Pipeline, QRhiSampler,
    QRhiScissor, QRhiShaderResourceBinding, QRhiShaderStage, QRhiTexture,
    QRhiVertexInputAttribute, QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport,
)
from shiboken6 import isValid

from .device import capabilities, shader
from .view import ink


def vertices(mesh):
    """索引和顶点次序始终对应源网格，缺失法向时以相邻面的面积加权。"""
    result = np.zeros((len(mesh.vertices), 12), np.float32)
    result[:, :3] = mesh.vertices
    if mesh.normals is not None:
        result[:, 3:6] = mesh.normals
    elif mesh.faces is not None:
        # 每列单独连续累加。保持面、角点与批次顺序，重复顶点不会丢掉贡献。
        normals = np.zeros((3, len(result)))
        for start in range(0, len(mesh.faces), 65536):
            indices = np.ascontiguousarray(mesh.faces[start:start+65536].T, dtype=np.intp)
            # Mesh 已核对面索引，take 无需再为每批创建越界检查用的缓冲。
            a, b, c = np.take(mesh.vertices, indices, axis=0, mode="clip")
            cross = np.ascontiguousarray(np.cross(b-a, c-a).T)
            for ids in indices:
                for component, values in zip(normals, cross):
                    np.add.at(component, ids, values)
        mag = np.linalg.norm(normals, axis=0)
        result[:, 3:6] = np.divide(normals, mag, out=normals, where=mag != 0).T
    result[:, 6:10] = 1.
    if mesh.colors is not None:
        result[:, 6:6+mesh.colors.shape[1]] = mesh.colors
    if mesh.uv is not None:
        result[:, 10:12] = mesh.uv
    if not np.isfinite(result).all():
        raise ValueError("mesh.precision")
    return result


def params(device, part, edges=False, coat=None):
    values = np.zeros((12, 4), np.float32)
    transform = part.matrix.copy()
    if not device.isYUpInNDC():
        transform[1] *= -1.
    if device.isClipDepthZeroToOne():
        transform[2] = .5*(transform[2]+transform[3])
    values[:4] = transform.T
    basis = part.matrix[:3, :3]
    values[4:7, :3] = (basis/np.linalg.norm(basis, axis=1, keepdims=True)).T
    values[8] = part.clip if part.clip is not None else (0., 0., 0., 1.)
    color = {"expired": "medical.amber", "pending": "medical.cyan",
             "updated": "medical.mint"}.get(part.state)
    has_map = part.texture is not None and part.mesh.uv is not None and not color
    values[9] = ink(color or ("medical.paper" if has_map else part.color)).getRgbF()
    values[10] = (part.mesh.colors is not None and not color, bool(has_map), part.opacity,
                  (1.e-4 if device.isClipDepthZeroToOne() else 2.e-4) if edges else 0.)
    if coat is not None and coat[0] is not None:
        values[9] = coat[0]
        values[10, :2] = 0., float(coat[1] >= 0)
    values[11] = ink("medical.grid").getRgbF()
    return values.tobytes()


class Partition:
    def __init__(self):
        self.items = []
        self.vertex = self.faces = self.edges = self.mesh = self.image = None
        self.uniforms, self.maps = {}, {}
        self.ranges = ()
        self.uploads = self.resident = self.bytes = 0

    def release(self):
        for item in reversed(self.items):
            if isValid(item):
                item.deleteLater()
        self.__init__()

    def create(self, item, size=0):
        self.items.append(item)
        if not item.create():
            raise RuntimeError("mesh.resource")
        self.resident += size
        return item

    def static(self, d, batch, data, kind):
        buffer = self.create(d.newBuffer(QRhiBuffer.Type.Static, kind, data.nbytes), data.nbytes)
        batch.uploadStaticBuffer(buffer, 0, data.tobytes())
        self.bytes += data.nbytes
        return buffer

    def update(self, d, batch, part, sampler):
        mesh = part.mesh
        usage = QRhiBuffer.UsageFlag
        if self.mesh is not mesh or self.image is not part.texture:
            self.release()
            self.mesh, self.image = mesh, part.texture
            self.vertex = self.static(d, batch, vertices(mesh), usage.VertexBuffer)
            if mesh.faces is not None and mesh.faces.size:
                self.faces = self.static(d, batch, mesh.faces.astype(np.uint32, copy=False), usage.IndexBuffer)
            if part.texture is None:
                image = QImage(1, 1, QImage.Format_RGBA8888)
                image.fill(ink("medical.paper"))
            else:
                image = part.texture.convertToFormat(QImage.Format_RGBA8888)
            self.texture = self.create(d.newTexture(QRhiTexture.Format.RGBA8, image.size()), image.sizeInBytes())
            batch.uploadTexture(self.texture, image)
            self.bytes += image.sizeInBytes()
            self.uploads += 1
        wire = part.style == "wire" and self.faces is not None
        if wire and self.edges is None:
            index = mesh.faces.astype(np.uint32, copy=False)[:, (0, 1, 1, 2, 2, 0)]
            self.edges = self.static(d, batch, index, usage.IndexBuffer)
        # 全部区间共用原始顶点和面缓冲。切换显示时只更新绑定和常量。
        appearance = part.appearance
        self.ranges = appearance[0] if appearance else ()
        if appearance and not self.maps:
            maximum = d.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
            for index, (w, h, raw) in enumerate(appearance[2]):
                if max(w, h) > maximum:
                    self.maps[index] = None
                    continue
                image = QImage(raw, w, h, w*4, QImage.Format_RGBA8888)
                texture = self.create(d.newTexture(QRhiTexture.Format.RGBA8, image.size()), len(raw))
                batch.uploadTexture(texture, image)
                self.maps[index] = texture
                self.bytes += len(raw)
        keys = list(range(len(appearance[1]))) if appearance else [-1]
        if wire:
            keys.append(-2)
        for key in keys:
            coat = appearance[1][key] if key >= 0 else None
            texture = self.maps.get(coat[1]) if coat else None
            if coat and coat[1] >= 0 and texture is None:
                coat = None
            if key not in self.uniforms:
                b = QRhiShaderResourceBinding
                stages = b.StageFlag
                uniform = self.create(d.newBuffer(QRhiBuffer.Type.Dynamic, usage.UniformBuffer, 192), 192)
                bindings = d.newShaderResourceBindings()
                bindings.setBindings([b.uniformBuffer(0, stages.VertexStage | stages.FragmentStage, uniform),
                                      b.sampledTexture(1, stages.FragmentStage, texture or self.texture, sampler)])
                self.uniforms[key] = uniform, self.create(bindings)
            batch.updateDynamicBuffer(self.uniforms[key][0], 0, params(d, part, key == -2, coat))


def pipeline(d, target, bindings, mode):
    attr = QRhiVertexInputAttribute
    layout = QRhiVertexInputLayout()
    layout.setBindings([QRhiVertexInputBinding(48)])
    layout.setAttributes([attr(0, 0, attr.Format.Float3, 0), attr(0, 1, attr.Format.Float3, 12),
                          attr(0, 2, attr.Format.Float4, 24), attr(0, 3, attr.Format.Float2, 40)])
    p = d.newGraphicsPipeline()
    p.setFlags(Pipeline.Flag.UsesScissor)
    p.setShaderStages([QRhiShaderStage(QRhiShaderStage.Type.Vertex, shader("surface.vert")),
                       QRhiShaderStage(QRhiShaderStage.Type.Fragment, shader("surface.frag"))])
    p.setTopology(mode)
    p.setVertexInputLayout(layout)
    p.setShaderResourceBindings(bindings)
    p.setRenderPassDescriptor(target.renderPassDescriptor())
    p.setSampleCount(target.sampleCount())
    p.setDepthTest(True)
    p.setDepthOp(Pipeline.CompareOp.LessOrEqual)
    p.setDepthWrite(mode != Pipeline.Topology.Lines)
    blend = Pipeline.TargetBlend()
    blend.enable = True
    p.setTargetBlends([blend])
    if not p.create():
        p.deleteLater()
        raise RuntimeError("mesh.pipeline")
    return p


class MeshResources:
    """管线布局在分区之间共享。失效分区与设备切换分别回收。"""

    def __init__(self, device, samples):
        self.device, self.samples = device, samples
        self.groups = {}
        self.calls = []
        self.pipelines = {}
        self.sampler = None
        self.scene = None
        self.upload_count = self.upload_bytes = self.resident_bytes = 0

    def release(self):
        for item in self.pipelines.values():
            if isValid(item):
                item.deleteLater()
        self.pipelines.clear()
        for group in self.groups.values():
            group.release()
        self.groups.clear()
        self.calls.clear()
        if self.sampler is not None and isValid(self.sampler):
            self.sampler.deleteLater()
        self.sampler = self.scene = None
        self.resident_bytes = 0

    def prepare(self, target, scene):
        d = self.device
        if self.sampler is None:
            caps = capabilities(d)
            if not caps["uint32"]:
                raise RuntimeError("mesh.index")
            mode = QRhiSampler.AddressMode.ClampToEdge
            self.sampler = d.newSampler(QRhiSampler.Filter.Linear, QRhiSampler.Filter.Linear,
                                        QRhiSampler.Filter.None_, mode, mode, mode)
            if not self.sampler.create():
                raise RuntimeError("mesh.sampler")
        self.scene = scene
        self.calls.clear()
        for key in self.groups.keys() - {p.mesh.partition for p in scene.parts}:
            self.groups.pop(key).release()
        batch = d.nextResourceUpdateBatch()
        try:
            t = Pipeline.Topology
            for part in scene.parts:
                mesh = part.mesh
                group = self.groups.setdefault(mesh.partition, Partition())
                before = group.bytes if group.mesh is mesh and group.image is part.texture else None
                group.update(d, batch, part, self.sampler)
                self.upload_bytes += group.bytes-(before or 0)
                self.upload_count += int(before is None)
                if part.opacity <= 0:
                    continue
                surface = t.Points if part.style == "points" or group.faces is None else t.Triangles
                modes = (surface, t.Lines) if surface == t.Triangles and part.style == "wire" else (surface,)
                for mode in modes:
                    parts = group.ranges if mode == t.Triangles else ()
                    for start, count, key in parts or ((0, 0, -2 if mode == t.Lines else -1),):
                        bindings = group.uniforms[key][1]
                        if mode not in self.pipelines:
                            self.pipelines[mode] = pipeline(d, target, bindings, mode)
                        self.calls.append((self.pipelines[mode], mode, group, bindings, start, count))
            self.resident_bytes = sum(group.resident for group in self.groups.values())
            return batch
        except Exception:
            batch.release()
            raise

    def draw(self, cb, size):
        w, h = size.toTuple()
        rect = self.scene.region
        sx, sy = w/self.scene.shape[0], h/self.scene.shape[1]
        l, r = max(0, round(rect.left()*sx)), min(w, round(rect.right()*sx))
        bottom, top = max(0, h-round(rect.bottom()*sy)), min(h, h-round(rect.top()*sy))
        if r <= l or top <= bottom:
            return
        for p, mode, group, bindings, start, count in self.calls:
            cb.setGraphicsPipeline(p)
            cb.setViewport(QRhiViewport(0, 0, w, h))
            cb.setScissor(QRhiScissor(l, bottom, r-l, top-bottom))
            cb.setShaderResources(bindings)
            if mode == Pipeline.Topology.Points:
                cb.setVertexInput(0, [(group.vertex, 0)])
                cb.draw(len(group.mesh.vertices))
            else:
                edges = mode == Pipeline.Topology.Lines
                cb.setVertexInput(0, [(group.vertex, 0)], group.edges if edges else group.faces, 0,
                                  QRhiCommandBuffer.IndexFormat.IndexUInt32)
                if count:
                    cb.drawIndexed(count*3, 1, start*3)
                else:
                    cb.drawIndexed(group.mesh.faces.size*(2 if edges else 1))
