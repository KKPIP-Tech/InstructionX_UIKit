# -*- coding: utf-8 -*-
"""每个三维视口拥有一个 QRhiWidget，按设备代次分配原生深度、管线与图元。"""

import numpy as np
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import (
    QColor, QRhi, QRhiBuffer, QRhiCommandBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline as Pipeline,
    QRhiShaderResourceBinding as Binding, QRhiShaderStage as Stage, QRhiVertexInputAttribute as Attr,
    QRhiVertexInputBinding as Stream, QRhiVertexInputLayout, QRhiScissor, QRhiViewport,
)
from PySide6.QtWidgets import QRhiWidget
from shiboken6 import isValid

from ...theme import T
from ..composition import ChartActivity
from .buffers import FORMATS, PROGRAMS, QUAD, dirty, pack, pack_grid, pack_indexed, shader
from .geometry import GridEdges, IndexedFaces
from .heads import CONE, Heads


def _release(resource):
    if resource is not None and isValid(resource):
        resource.deleteLater()


def _buffer(device, size, *, uniform=False, index=False):
    usage = QRhiBuffer.UsageFlag.UniformBuffer if uniform else QRhiBuffer.UsageFlag.VertexBuffer
    if index:
        usage = QRhiBuffer.UsageFlag.IndexBuffer
    buf = device.newBuffer(QRhiBuffer.Type.Dynamic, usage, size)
    if not buf.create():
        raise RuntimeError("三维图形缓冲分配失败")
    return buf


def _scissor(plot, logical, physical):
    """变换与投影矩阵共用窗口尺寸，直接使用实际目标的像素宽高，左下为原点。"""
    w,h = physical.toTuple()
    sx,sy = w/max(1,logical.width()),h/max(1,logical.height())
    left = max(0,round(plot.left()*sx))
    right = min(w,round(plot.right()*sx))
    top = max(0,round(plot.top()*sy))
    bottom = min(h,round(plot.bottom()*sy))
    return left,h-bottom,max(0,right-left),max(0,bottom-top)


def _pipeline(device, target, bindings, kind, transparent, edges):
    result = device.newGraphicsPipeline()
    program = kind if kind in ("slice", "heads") else PROGRAMS[kind]
    if kind == "slice":
        kind = "triangle"
    fragment = "faces" if program == "heads" else program
    result.setShaderStages([Stage(Stage.Type.Vertex, shader(program, "vert")),
                            Stage(Stage.Type.Fragment, shader(fragment, "frag"))])
    layout = QRhiVertexInputLayout()
    streams, attributes = [], []
    formats = ((3,), (3,3,3,3), (4,)) if kind == "heads" else FORMATS[kind]
    for i, spec in enumerate(formats):
        mode = (Stream.Classification.PerVertex if i == 0 or kind == "triangle"
                else Stream.Classification.PerInstance)
        streams.append(Stream(sum(spec)*4, mode))
        offset = 0
        for n in spec:
            attributes.append(Attr(i, len(attributes), getattr(Attr.Format, f"Float{n}"), offset))
            offset += n*4
    layout.setBindings(streams)
    layout.setAttributes(attributes)
    result.setVertexInputLayout(layout)
    result.setTopology(Pipeline.Topology.Triangles)
    result.setFlags(Pipeline.Flag.UsesScissor)
    result.setDepthTest(True)
    result.setDepthWrite(not transparent)
    result.setDepthOp(Pipeline.CompareOp.LessOrEqual)
    if edges:
        # 只给带共面线的面片加偏移。线宽覆盖像素跨过深度梯度时仍由深度测试保留遮挡。
        result.setDepthBias(1)
        result.setSlopeScaledDepthBias(1.)
    blend = Pipeline.TargetBlend()
    blend.enable = True
    result.setTargetBlends([blend])
    result.setShaderResourceBindings(bindings)
    result.setRenderPassDescriptor(target.renderPassDescriptor())
    result.setSampleCount(target.sampleCount())
    if not result.create():
        raise RuntimeError(f"无法创建三维 {kind} 绘制管线")
    return result


class _GpuBatch:
    """保留位置与颜色缓冲。连续修订只更新实际变化的字节。"""

    def __init__(self):
        self.buffers = [None, None]
        self.previous = [None, None]
        self.key = None
        self.transparent = False

    def clear(self):
        for buf in self.buffers:
            _release(buf)
        self.__init__()

    def upload(self, device, update, batch, origin, stats):
        if self.key is batch:
            return
        indexed = isinstance(batch, IndexedFaces) and device.isFeatureSupported(QRhi.Feature.ElementIndexUint)
        if indexed and len(self.buffers) == 2:
            self.buffers.append(None)
            self.previous.append(None)
        elif not indexed and len(self.buffers) == 3:
            _release(self.buffers.pop())
            self.previous.pop()
        if isinstance(batch, Heads):
            arrays = batch.pack(origin)
        elif isinstance(batch, GridEdges):
            arrays = pack_grid(batch, origin, self.key, self.previous[1])
        else:
            arrays = (pack_indexed(batch, origin, self.key, self.previous[2])
                      if indexed else pack(batch, origin))
        for i, array in enumerate(arrays):
            buffer = self.buffers[i]
            if buffer is None or buffer.size() < array.nbytes:
                _release(buffer)
                size = 1 << (array.nbytes-1).bit_length()
                self.buffers[i] = buffer = _buffer(device, size, index=i == 2)
                self.previous[i] = None
            for start, stop in dirty(self.previous[i], array):
                update.updateDynamicBuffer(buffer, start, bytes(memoryview(array).cast("B")[start:stop]))
                stats["geometryBytes"] += stop-start
                stats["lastGeometryBytes"] += stop-start
                if i == 2:
                    stats["lastIndexBytes"] += stop-start
                stats["regions"] += 1
            self.previous[i] = array
        if isinstance(batch, GridEdges):
            self.transparent = batch.rgba[3] < .9999
        else:
            colors = batch.rgba if indexed or isinstance(batch, Heads) else batch.colors
            self.transparent = bool((colors[..., 3] < .9999).any())
        self.key = batch


class Resources:
    def __init__(self):
        self.pipelines = {}
        self.batches = {}
        self.volumes = {}
        self.materials = {}
        self.opaque = None
        self.rays = {}
        self.device = self.uniform = self.bindings = self.quad = self.origin = None
        self.initial = True
        self.cone = None

    def clear(self):
        for resource in self.pipelines.values():
            _release(resource)
        for group in self.batches.values():
            group.clear()
        for part in (*self.materials.values(), *self.rays.values(), *self.volumes.values()):
            part.clear()
        if self.opaque is not None:
            self.opaque.clear()
        for resource in (self.bindings, self.uniform, self.quad, self.cone):
            _release(resource)
        self.__init__()


class Surface(QRhiWidget):
    """相机和内容分版本提交。窗口或设备更换后从最新图元重新创建。"""

    failure = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._resources = Resources()
        self.destroyed.connect(self._resources.clear)
        self.stats = dict(backend="", generation=0, draws=0, frames=0, geometryBytes=0,
                          bufferBytes=0, lastGeometryBytes=0, regions=0, cameraRevision=0,
                          volumeBytes=0, maskBytes=0, lastVolumeBytes=0, lastMaskBytes=0,
                          tableBytes=0, textureRegions=0, volumeAllocated=0, occupancyBytes=0,
                          lastOccupancyBytes=0, depthPassBytes=0)
        self.error = None
        self.renderFailed.connect(self._fail)
        self._activity = ChartActivity(self)
        self.frameSubmitted.connect(self._activity.submitted)
        self.refresh_background()

    def refresh_background(self):
        color = QColor(T("color.bg.base"))
        self.setAttribute(Qt.WA_OpaquePaintEvent, color.isValid() and color.alphaF()==1.)
        self._activity.invalidate()

    def refresh(self):
        if self.isVisible() and not self.window().isMinimized():
            self._activity.request(self)

    def refresh_all(self):
        # 相机和换数可能在同一轮到达。以完整刷新接管排队的纹理刷新，避免同一目标绘制两遍。
        self._activity.invalidate()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):
        activity = getattr(self,"_activity",None)
        if activity is not None and isValid(activity):
            activity.invalidate()
            if not event.spontaneous():
                activity.detach()
        super().hideEvent(event)

    def resizeEvent(self, event):
        self._activity.invalidate()
        super().resizeEvent(event)

    def _suspend(self):
        self._activity.invalidate()

    def _restore(self):
        self.refresh_all()

    def _fail(self, exc=None):
        if self.error is None:
            self.error = str(exc or "QRhi")
            self.failure.emit(self.error)

    def releaseResources(self):
        self._activity.invalidate()
        self._resources.clear()
        self.stats["bufferBytes"] = 0

    def initialize(self, cb):
        if self.error is not None:
            return
        try:
            r = self._resources
            if r.device is self.rhi() and r.bindings is not None:
                return
            self.releaseResources()
            device = r.device = self.rhi()
            if not device.isFeatureSupported(QRhi.Feature.Instancing):
                raise RuntimeError("图形设备不支持实例绘制")
            r.uniform = _buffer(device, 96, uniform=True)
            r.quad = _buffer(device, QUAD.nbytes)
            r.bindings = device.newShaderResourceBindings()
            r.bindings.setBindings([Binding.uniformBuffer(
                0, Binding.StageFlag.VertexStage | Binding.StageFlag.FragmentStage, r.uniform)])
            if not r.bindings.create():
                raise RuntimeError("三维资源绑定失败")
            self.stats["backend"] = device.backend().name
            self.stats["generation"] += 1
        except Exception as exc:
            self.releaseResources()
            self._fail(exc)

    def _prepare(self, update, target):
        owner = self.parentWidget()
        q = owner.projection()
        r = self._resources
        stats = self.stats
        stats["lastGeometryBytes"] = stats["lastIndexBytes"] = 0
        stats["plotScissor"] = _scissor(q.plot,owner.size(),target.pixelSize())
        if r.origin is None or np.linalg.norm(q.origin - r.origin) > q.radius*64:
            r.origin = q.origin.copy()
            for group in r.batches.values():
                group.key = None
        correction = np.array(r.device.clipSpaceCorrMatrix().copyDataTo(), float).reshape(4, 4)
        matrix = correction @ q.matrix(owner.size(), r.origin)
        dpr = self.devicePixelRatioF()
        height = max(1, owner.height())
        width = max(1, owner.width())
        params = np.r_[matrix.T.reshape(-1), 2/width, 2/height, 1/dpr, 0.,
                       .5/max(1.e-8, q.factor*q.span), 0., 0., 0.].astype(np.float32)
        update.updateDynamicBuffer(r.uniform, 0, params.tobytes())
        if r.initial:
            update.updateDynamicBuffer(r.quad, 0, QUAD.tobytes())
            r.initial = False
        visible = owner._visible() if hasattr(owner, "_visible") else ()
        rays = [o for o in visible if "rays" in o.meta]
        rays.sort(key=lambda o: q.project(o.bounds().mean(axis=0))[2])
        if rays:
            from .ray_gpu import OpaquePass, VolumeMaterial
            if r.opaque is None:
                r.opaque = OpaquePass()
            r.opaque.ensure(r.device,target.pixelSize())
        elif r.opaque is not None:
            r.opaque.clear()
            r.opaque = None
        scene_target = r.opaque.target if rays else target
        stats["depthPassBytes"] = int(np.prod(target.pixelSize().toTuple()))*8 if rays else 0
        stats["lastOccupancyBytes"] = 0
        active, draws = set(), []
        stats["lastVolumeBytes"] = stats["lastMaskBytes"] = 0
        sources, materials = set(), set()
        grid = getattr(owner, "_grid", None)
        if grid is not None:
            planes = set(grid.active(q))
            batches = owner._draw_batches(resident=True)
        else:
            batches = owner._draw_batches()
        for key, batch in batches:
            heads = isinstance(batch, Heads)
            if not len(batch.tips if heads else batch.ids):
                continue
            active.add(key)
            if key not in r.batches:
                r.batches[key] = _GpuBatch()
            record = r.batches[key]
            record.upload(r.device, update, batch, r.origin, stats)
            if grid is not None and key[0]==-1 and batch.meta["plane"] not in planes:
                continue
            bindings = r.bindings
            if heads and r.cone is None:
                r.cone = _buffer(r.device, CONE.nbytes)
                update.updateDynamicBuffer(r.cone, 0, CONE.tobytes())
            signature = ("heads" if heads else batch.kind), record.transparent
            section = None if heads else batch.meta.get("slice")
            if section is not None:
                from .field_gpu import GpuVolume, SliceMaterial
                index = key[0]
                source = owner._objects[index].meta.get("sourceIndex", index)
                if source not in sources:
                    sources.add(source)
                    if source not in r.volumes:
                        r.volumes[source] = GpuVolume()
                    r.volumes[source].upload(r.device, update, section.volume, stats)
                if index not in materials:
                    materials.add(index)
                    if index not in r.materials:
                        r.materials[index] = SliceMaterial()
                    r.materials[index].prepare(r, update, r.volumes[source], section, stats)
                bindings = r.materials[index].bindings
                signature = "slice", bool(np.any(r.materials[index].lut[:, 3] < 255))
            edges = not heads and bool(batch.meta.get("overlayEdges"))
            pipeline_key = signature + (bool(rays),edges)
            if pipeline_key not in r.pipelines:
                r.pipelines[pipeline_key] = _pipeline(r.device, scene_target, bindings, *signature, edges)
            depth = 0.
            if signature[1]:
                depth = q.project(batch.extent().mean(axis=0))[2]
            draws.append((signature[1], depth, record, r.pipelines[pipeline_key], bindings))
        passes = []
        for i, obj in enumerate(rays):
            from .field_gpu import GpuVolume
            source = obj.meta.get("sourceIndex",obj.index)
            if source not in sources:
                sources.add(source)
                if source not in r.volumes:
                    r.volumes[source] = GpuVolume()
                r.volumes[source].upload(r.device, update, obj.meta["volume"], stats)
            if obj.index not in r.rays:
                r.rays[obj.index] = VolumeMaterial()
            current = r.rays[obj.index]
            current.prepare(r,update,r.volumes[source],obj.meta["rays"],stats,q,matrix,target,i == 0)
            passes.append(current)
        for library, used in ((r.materials, materials), (r.volumes, sources),
                              (r.rays,{o.index for o in rays})):
            for key in tuple(library):
                if key not in used:
                    library.pop(key).clear()
        stats["volumeAllocated"] = sum(v.allocated for v in r.volumes.values())
        for key in tuple(r.batches):
            if key not in active:
                r.batches.pop(key).clear()
        stats["bufferBytes"] = sum(buf.size() for item in r.batches.values() for buf in item.buffers)
        stats["cameraRevision"] = owner.camera.revision
        stats["dataRevision"] = owner._geometry_version
        return sorted(draws, key=lambda d: d[:2]), scene_target, passes

    def render(self, cb):
        r = self._resources
        if self.error is not None or r.device is None:
            return
        try:
            target = self.renderTarget()
            w, h = target.pixelSize().toTuple()
            if not w or not h:
                return
            updates = r.device.nextResourceUpdateBatch()
            try:
                draws, scene_target, passes = self._prepare(updates, target)
            except Exception:
                updates.release()
                raise
            clip = QRhiScissor(*self.stats["plotScissor"])
            cb.beginPass(scene_target, QColor(T("color.bg.base")), QRhiDepthStencilClearValue(1., 0), updates)
            try:
                for _, _, record, pipeline, bindings in draws:
                    cb.setGraphicsPipeline(pipeline)
                    cb.setViewport(QRhiViewport(0, 0, w, h))
                    cb.setScissor(clip)
                    cb.setShaderResources(bindings)
                    if isinstance(record.key, Heads):
                        cb.setVertexInput(0, [(b, 0) for b in (r.cone, *record.buffers)])
                        cb.draw(18, len(record.key.tips))
                        self.stats["draws"] += 1
                        continue
                    n = len(record.key.ids)
                    if len(record.buffers) == 3:
                        cb.setVertexInput(0, [(b, 0) for b in record.buffers[:2]], record.buffers[2], 0,
                                          QRhiCommandBuffer.IndexFormat.IndexUInt32)
                        cb.drawIndexed(3*n)
                    elif record.key.kind == "triangle":
                        cb.setVertexInput(0, [(b, 0) for b in record.buffers])
                        cb.draw(3*n)
                    else:
                        cb.setVertexInput(0, [(b, 0) for b in (r.quad, *record.buffers)])
                        cb.draw(6, n)
                    self.stats["draws"] += 1
            finally:
                cb.endPass()
            if passes:
                cb.beginPass(target,QColor(T("color.bg.base")),QRhiDepthStencilClearValue(1.,0))
                try:
                    for material in passes:
                        cb.setGraphicsPipeline(material.pipeline)
                        cb.setViewport(QRhiViewport(0,0,w,h))
                        cb.setScissor(clip)
                        cb.setShaderResources(material.bindings)
                        cb.setVertexInput(0,[(r.quad,0)])
                        cb.draw(6)
                        self.stats["draws"] += 1
                finally:
                    cb.endPass()
            self.stats["frames"] += 1
            self._activity.painted(self)
        except Exception as exc:
            self._fail(exc)
