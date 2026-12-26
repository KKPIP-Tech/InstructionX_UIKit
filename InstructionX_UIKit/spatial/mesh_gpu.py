# -*- coding: utf-8 -*-
"""同一资产一次索引上传，部件位姿由实例缓冲提交。"""

import numpy as np
from PySide6.QtGui import QRhiCommandBuffer, QRhiViewport

from .device import Attribute, Pipeline, Resources, Stream, Usage, clip_matrix
from .mesh import instance


class _MeshBuffers(Resources):
    def __init__(self, device, mesh, batch):
        super().__init__()
        self.mesh = mesh
        self.transforms = None
        self.capacity = 0
        self.instances = Resources()
        vertices = np.ones((len(mesh.vertices), 9), np.float32)
        vertices[:, :3] = mesh.vertices
        if mesh.colors is not None:
            vertices[:, 3:6] = mesh.colors
        vertices[:, 6:] = mesh.normals
        try:
            self.vertex = self.buffer(device, Usage.VertexBuffer, vertices.nbytes)
            self.index = self.buffer(device, Usage.IndexBuffer, mesh.faces.nbytes)
            batch.uploadStaticBuffer(self.vertex, 0, vertices.tobytes())
            batch.uploadStaticBuffer(self.index, 0, mesh.faces.tobytes())
        except Exception:
            self.release()
            raise

    def update(self, d, batch, frame, parts):
        if self.capacity < len(parts):
            self.instances.release()
            self.capacity = 1 << (len(parts)-1).bit_length()
            self.transforms = self.instances.buffer(d, Usage.VertexBuffer, self.capacity*96, dynamic=True)
        values = np.zeros((len(parts), 6, 4), np.float32)
        for index, part in enumerate(parts):
            matrix, tint, light = instance(frame, part)
            values[index, :4] = clip_matrix(d, matrix).T
            values[index, 4, :3] = tint
            values[index, 4, 3] = float(part.mesh.colors is not None)
            values[index, 5, :3] = light
        batch.updateDynamicBuffer(self.transforms, 0, values.tobytes())
        self.count = len(parts)

    def release(self):
        self.instances.release()
        super().release()


class MeshPass(Resources):
    def __init__(self):
        super().__init__()
        self.assets = {}
        self.uploads = 0
        self.pipe = None
        self.draws = []

    def reset_pipeline(self):
        super().release()
        self.pipe = None

    def release(self):
        self.reset_pipeline()
        for state in self.assets.values():
            state.release()
        self.assets.clear()
        self.draws.clear()
        self.pipe = None

    def prepare(self, device, target, frame, batch, caps):
        groups = {}
        for part in frame.parts:
            if part.mesh is not None:
                groups.setdefault(part.mesh, []).append(part)
        self.draws.clear()
        for asset in self.assets.keys()-frame.retained_assets:
            self.assets.pop(asset).release()
        if not groups:
            return
        if not (caps["ElementIndexUint"] and caps["Instancing"]):
            raise RuntimeError("mesh.capabilities")
        if self.pipe is None:
            self.srb = self.bindings(device, [])
            attrs = [Attribute(0, i, Attribute.Format.Float3, i*12) for i in range(3)]
            attrs += [Attribute(1, 3+i, Attribute.Format.Float4, i*16) for i in range(6)]
            self.pipe = self.pipeline(device, target, self.srb, ("entity.vert", "cloud.frag"),
                                      [Stream(36), Stream(96, Stream.Classification.PerInstance)], attrs,
                                      Pipeline.Topology.Triangles)
        for asset, parts in groups.items():
            if asset not in self.assets:
                self.assets[asset] = _MeshBuffers(device, asset, batch)
                self.uploads += self.assets[asset].nbytes
            state = self.assets[asset]
            state.update(device, batch, frame, parts)
            self.draws.append(state)

    def draw(self, cb, size):
        if not self.draws:
            return
        cb.setGraphicsPipeline(self.pipe)
        cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
        cb.setShaderResources(self.srb)
        for state in self.draws:
            cb.setVertexInput(0, [(state.vertex, 0), (state.transforms, 0)], state.index, 0,
                              QRhiCommandBuffer.IndexFormat.IndexUInt32)
            cb.drawIndexed(int(state.mesh.faces.size), state.count)

    def info(self):
        return dict(mesh_upload_bytes=self.uploads, mesh_assets=len(self.assets),
                    mesh_resident_bytes=sum(m.nbytes+m.instances.nbytes for m in self.assets.values()),
                    mesh_instances=sum(m.count for m in self.draws),
                    mesh_triangles=sum(m.count*len(m.mesh.faces) for m in self.draws))
