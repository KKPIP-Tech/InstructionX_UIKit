# -*- coding: utf-8 -*-
"""同一资产一次索引上传，部件位姿由实例缓冲提交。"""

import numpy as np
from PySide6.QtGui import QRhiCommandBuffer, QRhiViewport

from .._instruments.drawing import ink
from .device import Attribute, Pipeline, Resources, Stream, Usage


def _instances(frame, parts, y_up, zero_to_one):
    """批量构造同一资产的实例属性。先以双精度减相机中心，再转换为 GPU 的单精度矩阵。"""
    source = np.stack([part.transform for part in parts])
    camera = frame.camera
    axes = np.asarray(camera.basis)
    source[:, :3, 3] -= camera.center
    projected = axes @ source[:, :3]
    projected[:, 2, 3] -= frame.middle
    projected *= np.array((2*camera.scale/camera.width,
                           (2 if y_up else -2)*camera.scale/camera.height, -1/frame.far))[None, :, None]
    if zero_to_one:
        projected[:, 2] *= .5
        projected[:, 2, 3] += .5
    values = np.zeros((len(parts), 6, 4), np.float32)
    values[:, :4, :3] = projected.transpose(0, 2, 1)
    values[:, 3, 3] = 1.
    colors = {}
    for i, part in enumerate(parts):
        role = "instrument.selected" if part.entity.entity_id == frame.selected else part.entity.role
        if role not in colors:
            colors[role] = ink(role).getRgbF()[:3]
        values[i, 4, :3] = colors[role]
    values[:, 4, 3] = float(parts[0].mesh.colors is not None)
    light = axes[2] + (-.4, .3, .7)
    local = source[:, :3, :3].transpose(0, 2, 1) @ light
    values[:, 5, :3] = local/np.maximum(np.linalg.norm(local, axis=1, keepdims=True), 1.e-12)
    return values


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
        values = _instances(frame, parts, d.isYUpInNDC(), d.isClipDepthZeroToOne())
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
