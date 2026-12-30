# -*- coding: utf-8 -*-
"""空间视图的原生 QRhi 表面。一个相机快照覆盖全部几何和标注。"""

from functools import lru_cache
from pathlib import Path
from time import monotonic_ns

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtGui import (
    QRhi, QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline as Pipeline,
    QRhiShaderResourceBinding as Binding, QRhiShaderStage as Stage,
    QRhiVertexInputAttribute as Attribute, QRhiVertexInputBinding as Stream,
    QRhiVertexInputLayout, QRhiViewport, QShader,
)
from PySide6.QtWidgets import QRhiWidget
from shiboken6 import invalidate, isValid

from .._instruments.drawing import ink
from .._instruments.viewport import SurfaceUpdate
from .render import snapshot

Usage = QRhiBuffer.UsageFlag


@lru_cache(maxsize=32)
def shader(name):
    result = QShader.fromSerialized((Path(__file__).parent / "shaders" / (name+".qsb")).read_bytes())
    if not result.isValid():
        raise ValueError(name)
    return result


def features(device):
    driver = device.driverInfo()
    name = bytes(driver.deviceName).decode("utf-8", "replace")
    return dict(api=device.backendName(), adapter=name, vendor_id=driver.vendorId, device_id=driver.deviceId,
                **{k: device.isFeatureSupported(getattr(QRhi.Feature, k))
                for k in ("Instancing", "VertexShaderPointSize", "Compute", "ElementIndexUint",
                          "ReadBackNonUniformBuffer", "Timestamps")})


def _retire(resource):
    """归还自有的 QRhi 资源，同时从绑定层注销仍被引用的旧包装。"""
    if resource is None or not isValid(resource):
        return
    # 帧内由 QRhi 在提交后销毁，帧外可立即销毁。两种情况都不能再借旧包装访问。
    resource.deleteLater()
    if isValid(resource):
        invalidate(resource)


class Resources:
    """按逆创建次序归还 QRhi 资源，允许设备先于 Python 对象销毁。"""

    def __init__(self):
        self.items = []
        self.nbytes = 0

    def create(self, resource, size=0):
        self.items.append(resource)
        if not resource.create():
            raise RuntimeError(type(resource).__name__)
        self.nbytes += size
        return resource

    def release(self):
        for resource in reversed(self.items):
            _retire(resource)
        self.items.clear()
        self.nbytes = 0

    def buffer(self, d, usage, size, *, dynamic=False):
        kind = QRhiBuffer.Type.Dynamic if dynamic else QRhiBuffer.Type.Static
        return self.create(d.newBuffer(kind, usage, int(size)), size)

    def bindings(self, d, entries):
        srb = d.newShaderResourceBindings()
        srb.setBindings(entries)
        return self.create(srb)

    def pipeline(self, d, target, srb, names, streams, attributes, topology, *, depth=True, blend=False):
        layout = QRhiVertexInputLayout()
        layout.setBindings(streams)
        layout.setAttributes(attributes)
        pipe = d.newGraphicsPipeline()
        pipe.setShaderStages([Stage(Stage.Type.Vertex, shader(names[0])),
                              Stage(Stage.Type.Fragment, shader(names[1]))])
        pipe.setVertexInputLayout(layout)
        pipe.setTopology(topology)
        pipe.setDepthTest(depth)
        pipe.setDepthWrite(depth and not blend)
        if blend:
            b = Pipeline.TargetBlend()
            b.enable = True
            pipe.setTargetBlends([b])
        pipe.setShaderResourceBindings(srb)
        pipe.setRenderPassDescriptor(target.renderPassDescriptor())
        pipe.setSampleCount(target.sampleCount())
        return self.create(pipe)


def _point_layout(block):
    """按实际列数分配显存。未提供的顶点属性绑定有效的坐标区，着色器不会使用其值。"""
    count = len(block.xyz)
    rgb = 12*count if block.rgb is not None else 0
    intensity = (12*count+rgb) if block.intensity is not None else 0
    stride = 12 + (12 if rgb else 0) + (4 if intensity else 0)
    return stride, rgb, intensity


def _point_planes(block, first, end, rgb, intensity):
    """坐标、颜色与强度各自连续，部分上传始终沿用整块的起始偏移。"""
    yield 12*first, block.xyz[first:end]
    if rgb:
        yield rgb+12*first, np.asarray(block.rgb[first:end], dtype=np.float32)
    if intensity:
        yield intensity+4*first, np.asarray(block.intensity[first:end], dtype=np.float32)


def _point_params(frame, size, y_up, zero_to_one):
    """把所有可见块的局部原点与旋转投影到同一相机。只在最终填充缓冲时转为单精度。"""
    items = frame.clouds
    camera = frame.camera
    axes = np.asarray(camera.basis)
    origins = np.asarray([item.origin for item in items])
    rotations = np.asarray([item.rotation for item in items])
    matrix = np.empty((len(items), 3, 4))
    matrix[:, :, :3] = axes @ rotations
    matrix[:, :, 3] = (origins-camera.center) @ axes.T
    matrix[:, 2, 3] -= frame.middle
    matrix *= np.array((2*camera.scale/camera.width, (2 if y_up else -2)*camera.scale/camera.height,
                        -1/frame.far))[None, :, None]
    if zero_to_one:
        matrix[:, 2] *= .5
        matrix[:, 2, 3] += .5
    params = np.zeros((len(items), 11, 4), np.float32)
    params[:, :4, :3] = matrix.transpose(0, 2, 1)
    params[:, 3, 3] = 1.
    params[:, 5, :2] = frame.diameter/size.width(), frame.diameter/size.height()
    if frame.mode == "intensity":
        lo, hi = frame.intensity_range
        params[:, 4, :2] = 1./(hi-lo), -lo/(hi-lo)
        params[:, 5, 2] = [1 if item.block.intensity is not None else 2 for item in items]
    else:
        lo, hi = frame.height_range
        params[:, 4, :3] = rotations[:, 2]/(hi-lo)
        params[:, 4, 3] = (origins[:, 2]-lo)/(hi-lo)
        if frame.mode == "rgb":
            params[:, 5, 2] = [3 if item.block.rgb is not None else 2 for item in items]
        elif frame.mode == "mono":
            params[:, 5, 2] = 2
    params[:, 6:] = [color.getRgbF() for color in frame.colors]
    return params


class PointBuffer(Resources):
    def __init__(self):
        super().__init__()
        self.block = self.partial = None
        self.capacity = self.offset = 0
        self.inputs = ()

    def upload(self, d, batch, b, limit=None):
        if self.block is b:
            return 0
        stride, rgb, intensity = _point_layout(b)
        size = stride*len(b.xyz)
        # 分页按当前块预约容量，同名块缩小时归还旧显存。实时流复用已分配的峰值。
        if self.capacity < size or (limit is not None and self.capacity > size):
            self.release()
            self.capacity = size
            self.uniform = self.buffer(d, Usage.UniformBuffer, 176, dynamic=True)
            self.vertex = self.buffer(d, Usage.VertexBuffer, size)
            self.srb = self.bindings(d, [Binding.uniformBuffer(0, Binding.StageFlag.VertexStage, self.uniform)])
        if self.partial is not b:
            self.partial, self.offset, self.block = b, 0, None
        end = min(len(b.xyz), self.offset+limit//stride) if limit is not None else len(b.xyz)
        if end == self.offset:
            return 0
        for offset, column in _point_planes(b, self.offset, end, rgb, intensity):
            batch.uploadStaticBuffer(self.vertex, offset, column.tobytes())
        uploaded = (end-self.offset)*stride
        self.offset = end
        if end == len(b.xyz):
            self.block, self.partial = b, None
            self.inputs = ((self.vertex, 0), (self.vertex, rgb), (self.vertex, intensity))
        return uploaded


class DeviceState(Resources):
    def __init__(self):
        super().__init__()
        from .mesh_gpu import MeshPass
        self.meshes = MeshPass()
        self.blocks = {}
        self.pipelines = {}
        self.key = self.quad = self.grid_pipe = None
        self.uploads = self.dynamic_uploads = self.frames = 0
        self.caps = {}
        self.page_bytes = self.page_ns = 0
        self.completed = []
        self.rejected_pages = []

    def release(self):
        super().release()
        self.meshes.release()
        for block in self.blocks.values():
            block.release()
        self.blocks.clear()
        self.completed.clear()
        self.visible = []
        self.pipe = None
        self.pipelines.clear()
        self.key = self.quad = self.grid_pipe = None

    def info(self):
        meshes = self.meshes.info()
        return dict(**meshes, resident_bytes=self.nbytes + meshes["mesh_resident_bytes"] + sum(b.nbytes for b in self.blocks.values()),
                    uploaded_bytes=self.uploads, dynamic_uploaded_bytes=self.dynamic_uploads,
                    page_upload_bytes=self.page_bytes, page_upload_ns=self.page_ns,
                    frames=self.frames, capabilities=self.caps.copy(), resident_blocks=len(self.blocks))

    def _point_pipeline(self, device, target, srb, quad, batch):
        if quad not in self.pipelines:
            if quad and not self.caps["Instancing"]:
                raise RuntimeError("instancing")
            streams = [Stream(n, Stream.Classification.PerInstance) if quad else Stream(n)
                       for n in (12, 12, 4)]
            attrs = [Attribute(0, 0, Attribute.Format.Float3, 0), Attribute(1, 1, Attribute.Format.Float3, 0),
                     Attribute(2, 2, Attribute.Format.Float, 0)]
            if quad:
                streams.append(Stream(8))
                attrs.append(Attribute(3, 3, Attribute.Format.Float2, 0))
                self.quad = self.buffer(device, Usage.VertexBuffer, 32)
                batch.uploadStaticBuffer(self.quad, 0, np.array([-1, -1, 1, -1, -1, 1, 1, 1], np.float32).tobytes())
            self.pipelines[quad] = self.pipeline(
                device, target, srb, ("quad.vert" if quad else "cloud.vert", "cloud.frag"),
                streams, attrs, Pipeline.Topology.TriangleStrip if quad else Pipeline.Topology.Points)
        return self.pipelines[quad]

    def prepare(self, d, target, frame, batch, gs):
        key = d, target.sampleCount(), target.renderPassDescriptor()
        if key != self.key:
            if self.key is not None and self.key[0] is d:
                super().release()
                self.meshes.reset_pipeline()
                self.pipelines.clear()
                self.key = self.quad = self.grid_pipe = None
            else:
                self.release()
            self.caps = features(d)
            self.key = key
        self.visible = []
        if frame.grid is not None and frame.grid.size:
            if self.grid_pipe is None:
                self.grid_vertex = self.buffer(d, Usage.VertexBuffer, 2048*2*4, dynamic=True)
                self.grid_params = self.buffer(d, Usage.UniformBuffer, 16, dynamic=True)
                self.grid_srb = self.bindings(d, [Binding.uniformBuffer(
                    0, Binding.StageFlag.VertexStage, self.grid_params)])
                self.grid_pipe = self.pipeline(d, target, self.grid_srb, ("grid.vert", "grid.frag"),
                                               [Stream(8)], [Attribute(0, 0, Attribute.Format.Float2, 0)],
                                               Pipeline.Topology.Lines, depth=False)
            bg, fg = (np.array(ink("instrument."+n).getRgbF()) for n in ("scope", "grid"))
            batch.updateDynamicBuffer(self.grid_params, 0, (bg+(fg-bg)*.25).astype(np.float32).tobytes())
            xy = frame.grid / (frame.camera.width*.5, frame.camera.height*.5) - 1.
            if d.isYUpInNDC():
                xy[..., 1] *= -1
            batch.updateDynamicBuffer(self.grid_vertex, 0, xy.astype(np.float32).tobytes())
        self.meshes.prepare(d, target, frame, batch, self.caps)
        params = (_point_params(frame, target.pixelSize(), d.isYUpInNDC(), d.isClipDepthZeroToOne())
                  if frame.clouds else ())
        for item, uniform in zip(frame.clouds, params):
            block = item.block
            k = item.dynamic, block.layer, block.block_id
            if k not in self.blocks:
                self.blocks[k] = PointBuffer()
            state = self.blocks[k]
            n = state.upload(d, batch, block)
            batch.updateDynamicBuffer(state.uniform, 0, uniform.tobytes())
            if item.dynamic:
                self.dynamic_uploads += n
            else:
                self.uploads += n
            self.visible.append(state)
        for k in self.blocks.keys() - frame.retained:
            self.blocks.pop(k).release()
        self.completed.clear()
        self.rejected_pages.clear()
        self.page_bytes = self.page_ns = 0
        start = monotonic_ns()
        for item in frame.uploads:
            budget, deadline = frame.limits
            remaining = budget-self.page_bytes
            if self.page_ns >= deadline:
                break
            if hasattr(item, "centers"):
                if gs.failed:
                    self.rejected_pages.append((item, gs.failed))
                    continue
                try:
                    while remaining >= 4 and self.page_ns < deadline:
                        n, done = gs.bins.upload(d, batch, item, remaining)
                        self.page_bytes += n
                        remaining -= n
                        self.page_ns = monotonic_ns()-start
                        if done:
                            self.completed.append(item)
                            break
                except (RuntimeError, ValueError, AttributeError, TypeError) as exc:
                    self.rejected_pages.append((item, str(exc)))
                if remaining < 4:
                    break
                continue
            block = item.block
            if remaining < _point_layout(block)[0]:
                break
            k = False, block.layer, block.block_id
            if k not in self.blocks:
                self.blocks[k] = PointBuffer()
            buffer = self.blocks[k]
            n = buffer.upload(d, batch, block, remaining)
            self.uploads += n
            self.page_bytes += n
            if buffer.block is block:
                self.completed.append(block)
            self.page_ns = monotonic_ns()-start
        if self.visible:
            self.pipe = self._point_pipeline(d, target, self.visible[0].srb, frame.diameter > 1, batch)

    def draw(self, cb, size, frame):
        if frame.grid is not None and frame.grid.size:
            cb.setGraphicsPipeline(self.grid_pipe)
            cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
            cb.setShaderResources(self.grid_srb)
            cb.setVertexInput(0, [(self.grid_vertex, 0)])
            cb.draw(len(frame.grid)*2)
        self.meshes.draw(cb, size)
        if self.visible:
            cb.setGraphicsPipeline(self.pipe)
            cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
            for state in self.visible:
                cb.setShaderResources(state.srb)
                count = len(state.block.xyz)
                if frame.diameter > 1:
                    cb.setVertexInput(0, (*state.inputs, (self.quad, 0)))
                    cb.draw(4, count)
                else:
                    cb.setVertexInput(0, state.inputs)
                    cb.draw(count)


class SpatialSurface(QRhiWidget):
    """渲染失败由父控件在下一轮事件中降级，不能在 render 内销毁自己。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        from .gaussian_gpu import GaussianPass
        self.state = DeviceState()
        self.gaussians = GaussianPass()
        self.destroyed.connect(self.state.release)
        self.destroyed.connect(self.gaussians.release)
        self.renderFailed.connect(self._fail)
        self.failure = ""
        self._sync = SurfaceUpdate(self)
        self.painted = self.record = None

    @property
    def _failed(self):
        return bool(self.failure)

    def showEvent(self, event):
        super().showEvent(event)
        self._sync.attach()

    def hideEvent(self, event):
        if (sync := getattr(self, "_sync", None)) is not None and isValid(sync):
            sync.detach()
        super().hideEvent(event)

    def request_frame(self):
        # 与时间轴等普通控件同窗时，在窗口合成前更新独立纹理。
        # 保留普通控件的实际刷新范围，避免每次拖动都上传整个窗口。
        if self.parentWidget().isWindow():
            self.update()
        else:
            self._sync.request()

    def check_gaussian_status(self):
        gs = self.gaussians
        if gs.readbacks:
            gs._observe()
        warn = bool(gs.status.get("overflow") or gs.status.get("invalid"))
        if warn != getattr(self, "_warned", False):
            self._warned = warn
            self.update()

    def _fail(self, reason="device"):
        if not self.failure:
            self.failure = str(reason)
            self.failed.emit(self.failure)

    def releaseResources(self):
        self._sync.painted = self._sync.pending = None
        self._sync.submitted = False
        self.state.release()
        self.gaussians.release()
        self.painted = self.record = None
        owner = self.parentWidget()
        if owner is not None and getattr(owner, "_surface", None) is self:
            owner._generation += 1
            owner._last_submit_ns = owner._last_submission = None
            owner._device_changed()

    def _overlay(self, cb, target, frame):
        from PySide6.QtCanvasPainter import QCanvasPainterFactory, QCanvasRhiPaintDriver
        from .._instruments.panel_canvas import _DialPainter

        factory = QCanvasPainterFactory.sharedInstance(self.rhi())
        if factory is None or not factory.isValid():
            raise RuntimeError("overlay")
        driver = factory.paintDriver()
        driver.resetForNewFrame()
        driver.beginPaint(cb, target, ink("instrument.scope"), self.size(), self.devicePixelRatioF())
        try:
            p = _DialPainter(self, factory.painter())
            self.parentWidget()._overlay(p, frame)
            p.flush()
        finally:
            driver.endPaint(QCanvasRhiPaintDriver.EndPaintFlag.DoNotRecordRenderPass)
        return driver

    def render(self, cb):
        if self.failure:
            return
        self.painted = self.record = None
        started = monotonic_ns()
        try:
            target = self.renderTarget()
            size = target.pixelSize()
            if size.isEmpty():
                return
            owner = self.parentWidget()
            frame = snapshot(owner)
            # 各通道在提交时可能已被下一份输入替换，取绘制瞬间的标识和可信采样时刻。
            dynamic = owner.frame
            states = owner._states
            pose = states.get("pose")
            scan = states.get("scan")
            record = dict(version=frame.version, scope=owner.scene.scope, generation=owner._generation,
                          revision=frame.revision, camera_revision=frame.camera_revision,
                          physical=size.toTuple(), dpr=self.devicePixelRatioF(), start_ns=started,
                          dynamic_ns=dynamic.stamp_ns if dynamic else None,
                          sequence=dynamic.meta.sequence if dynamic else None,
                          pose_ns=owner._pose_stamp_ns, pose_quality=pose.quality if pose else None,
                          scan_ns=next((c.stamp_ns for c in frame.clouds if c.dynamic), None),
                          scan_quality=scan.quality if scan else None)
            device = self.rhi()
            batch = device.nextResourceUpdateBatch()
            try:
                gs = self.gaussians
                active = bool(frame.retained_gaussians) and gs.prepare(device, target, frame, batch)
                if not frame.retained_gaussians and gs.key is not None:
                    gs.release()
                self.parentWidget()._gaussian_stats = gs.status
                driver = self._overlay(cb, target, frame)
                self.state.prepare(device, gs.target if active else target, frame, batch, gs)
            except Exception:
                batch.release()
                raise
            if active:
                cb.beginPass(gs.target, ink("instrument.scope"), QRhiDepthStencilClearValue(1., 0), batch)
                try:
                    self.state.draw(cb, size, frame)
                finally:
                    cb.endPass()
                gs.dispatch(device, cb, frame.version)
                batch = None
            cb.beginPass(target, ink("instrument.scope"), QRhiDepthStencilClearValue(1., 0), batch)
            try:
                if active:
                    gs.resolve(cb, size)
                else:
                    self.state.draw(cb, size, frame)
                driver.renderPaint()
            finally:
                cb.endPass()
            if frame.uploads:
                self.parentWidget()._uploaded_pages(self.state.completed, self.state.rejected_pages)
            # Qt 返回最近已完成帧的异步值，可能属于更早的帧。无读数时不得记作 0 ms。
            gpu_s = cb.lastCompletedGpuTime() if self.state.caps.get("Timestamps") else 0.
            record.update(recorded_ns=monotonic_ns(), last_completed_gpu_ms=gpu_s*1000 if gpu_s > 0 else None)
            self.record = record
            self.painted = frame.version
            self._sync.painted = (self.size(), self.devicePixelRatioF())
            self.state.frames += 1
        except Exception as exc:
            self._fail(f"{type(exc).__name__}: {exc}")
