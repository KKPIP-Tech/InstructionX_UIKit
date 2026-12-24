# -*- coding: utf-8 -*-
"""按设备像素反投影的局部回波视口。只上传完整扫描，不指定图形 API。"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor
from pathlib import Path
from struct import pack
from weakref import ref

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QImage, QPaintEvent, QPainter, QRegion, QRhi, QRhiBuffer, QRhiDepthStencilClearValue, QRhiGraphicsPipeline, QRhiSampler,
    QRhiShaderResourceBinding, QRhiShaderStage, QRhiTexture, QRhiTextureSubresourceUploadDescription,
    QRhiTextureUploadEntry, QRhiVertexInputAttribute, QRhiVertexInputBinding,
    QRhiVertexInputLayout, QRhiViewport, QShader,
)
from PySide6.QtWidgets import QRhiWidget, QWidget
from shiboken6 import isValid

from .drawing import ink
from .echo import EchoGrid, PolarView


@dataclass(frozen=True, slots=True)
class EchoLayer:
    """反投影参数使用逻辑像素，矩阵按方位束、距离门排列。"""

    grid: EchoGrid
    view: PolarView
    box: QRectF
    clip_radius: float = 0.
    backdrop: QImage | None = None


def _shader(suffix):
    binary = Path(__file__).with_name("shaders") / ("echo." + suffix + ".qsb")
    shader = QShader.fromSerialized(binary.read_bytes())
    if not shader.isValid():
        raise ValueError(f"无效的回波着色器 {suffix}")
    return shader


def _params(layer, size, ratio, up, enabled):
    """和软件视口使用同一个设备像素原点。"""
    box, axis, grid = layer.box, layer.view, layer.grid
    left, top = floor(box.x()*ratio+.5), floor(box.y()*ratio+.5)
    center = (axis.center - box.topLeft()) * ratio
    colors = ("bg.base", "bg.muted" if axis.full else "bg.base", "instrument.scope",
              "instrument.echo.1", "instrument.echo.2", "instrument.echo.3", "instrument.echo.4",
              "instrument.uncovered", "instrument.draft")
    overlay = layer.backdrop is not None
    opacity = (.85 if overlay else 1.) * (1. if enabled else .6)
    return pack("=56f", *size.toTuple(), 1 if up else -1, opacity,
                left, top, ceil(box.width()*ratio), ceil(box.height()*ratio),
                left+center.x(), top+center.y(), axis.radius*ratio, layer.clip_radius*ratio,
                (axis.angle + 180) % 360 - 180, axis.start, axis.stop, 0 if axis.full else -1 if axis.vertical else 1,
                grid.cols, grid.rows, max(1, round(7*ratio)), 2*ratio,
                *(value for index, role in enumerate(colors)
                  for value in ink(role, 0. if overlay and index == 2 else 1.).getRgbF()))


class _Resources:
    """每个视口持有一组设备资源。改变网格大小后重新绑定纹理。"""

    def __init__(self):
        self.device = self.pipeline = self.bindings = self.uniform = None
        self.vertex = self.texture = self.sampler = self.uploaded = None
        self.backdrop = self.image_key = None

    def release(self):
        for name in ("pipeline", "bindings", "texture", "backdrop", "sampler", "vertex", "uniform"):
            resource = getattr(self, name)
            if resource is not None and isValid(resource):
                resource.deleteLater()
            setattr(self, name, None)
        self.device = self.uploaded = self.image_key = None

    def setup(self, device, target, shape, size):
        if (self.device is device and self.texture is not None and self.texture.pixelSize() == shape
                and self.backdrop is not None and self.backdrop.pixelSize() == size):
            return False
        self.release()
        if (device is None or not device.isTextureFormatSupported(QRhiTexture.Format.R8)
                or max(*shape.toTuple(), *size.toTuple()) > device.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)):
            raise RuntimeError("设备不支持此回波网格")
        self.device = device
        self.vertex = device.newBuffer(QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag.VertexBuffer, 24)
        self.uniform = device.newBuffer(QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, 224)
        self.texture = device.newTexture(QRhiTexture.Format.R8, shape)
        self.backdrop = device.newTexture(QRhiTexture.Format.RGBA8, size)
        mode = QRhiSampler.AddressMode.ClampToEdge
        nearest = QRhiSampler.Filter.Nearest
        self.sampler = device.newSampler(nearest, nearest, QRhiSampler.Filter.None_, mode, mode)
        if not all(res.create() for res in (self.vertex, self.uniform, self.texture, self.sampler, self.backdrop)):
            raise RuntimeError("无法创建回波绘制资源")
        self.bindings = device.newShaderResourceBindings()
        binding = QRhiShaderResourceBinding
        fragment = binding.StageFlag.FragmentStage
        self.bindings.setBindings([
            binding.uniformBuffer(0, binding.StageFlag.VertexStage | fragment, self.uniform),
            binding.sampledTexture(1, fragment, self.texture, self.sampler),
            binding.sampledTexture(2, fragment, self.backdrop, self.sampler),
        ])
        if not self.bindings.create():
            raise RuntimeError("回波纹理绑定失败")
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(8)])
        layout.setAttributes([QRhiVertexInputAttribute(0, 0, QRhiVertexInputAttribute.Format.Float2, 0)])
        pipeline = self.pipeline = device.newGraphicsPipeline()
        pipeline.setShaderStages([
            QRhiShaderStage(QRhiShaderStage.Type.Vertex, _shader("vert")),
            QRhiShaderStage(QRhiShaderStage.Type.Fragment, _shader("frag")),
        ])
        pipeline.setVertexInputLayout(layout)
        pipeline.setTopology(QRhiGraphicsPipeline.Topology.Triangles)
        pipeline.setShaderResourceBindings(self.bindings)
        pipeline.setRenderPassDescriptor(target.renderPassDescriptor())
        pipeline.setSampleCount(target.sampleCount())
        if not pipeline.create():
            raise RuntimeError("回波绘制管线创建失败")
        return True

    def prepare(self, device, target, layer, ratio, enabled):
        grid = layer.grid
        shape = QSize(grid.cols, grid.rows)
        image = layer.backdrop
        if image is not None and image.size() != target.pixelSize():
            raise RuntimeError("回波底图与窗口像素尺寸不同")
        created = self.setup(device, target, shape, image.size() if image is not None else QSize(1, 1))
        params = _params(layer, target.pixelSize(), ratio, device.isYUpInNDC(), enabled)
        changes = device.nextResourceUpdateBatch()
        try:
            if created:
                changes.uploadStaticBuffer(self.vertex, 0, pack("=6f", 0, 0, 2, 0, 0, 2))
            changes.updateDynamicBuffer(self.uniform, 0, params)
            if image is not None and self.image_key != image.cacheKey():
                changes.uploadTexture(self.backdrop, image)
                self.image_key = image.cacheKey()
            elif image is None and created:
                blank = QImage(1, 1, QImage.Format_RGBA8888)
                blank.fill(Qt.transparent)
                changes.uploadTexture(self.backdrop, blank)
            if self.uploaded is not grid:
                pixels = QRhiTextureSubresourceUploadDescription(grid.cells.tobytes())
                pixels.setSourceSize(shape)
                pixels.setDataStride(grid.cols)
                changes.uploadTexture(self.texture, QRhiTextureUploadEntry(0, 0, pixels))
                self.uploaded = grid
            return changes
        except Exception:
            changes.release()
            raise


class Foreground(QWidget):
    """透明前景与纹理共用父控件坐标。全部输入留给仪表处理。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, event):
        owner = self.parentWidget()
        with QPainter(self) as painter:
            owner._paint_foreground(painter)
        key = owner._foreground_key()
        area = QRegion(self.rect())
        if not area.subtracted(event.region()).isEmpty() and key != owner._painted_key:
            dirty = owner._foreground_damage(key)
            if dirty is None or not (dirty & area).subtracted(event.region()).isEmpty():
                key = None
        owner._painted_key = key


class _EchoUpdate(QObject):
    """在同窗合成前仅更新已就绪的回波纹理，避免扩大其他控件的重绘区域。"""

    def __init__(self, view):
        super().__init__(view)
        self.window_ref = self.pending = self.painted = None
        self.submitted = False
        view.frameSubmitted.connect(self._submitted)

    def _submitted(self):
        self.submitted = self.painted is not None

    def attach(self):
        self.detach()
        window = self.parent().window()
        self.window_ref = ref(window)
        window.installEventFilter(self)

    def detach(self):
        window_ref = getattr(self, "window_ref", None)
        window = window_ref() if window_ref else None
        if window is not None and isValid(window):
            window.removeEventFilter(self)
        self.window_ref = self.pending = self.painted = None
        self.submitted = False

    def request(self):
        view = self.parent()
        window = self.window_ref() if self.window_ref else None
        if not self.submitted or window is None or window is not view.window():
            view.update()
        elif self.pending is None:
            self.pending = window.size()
            QCoreApplication.postEvent(window, QEvent(QEvent.UpdateRequest), Qt.LowEventPriority.value)

    def _stable(self, view, window):
        handle = window.windowHandle()
        if (not self.submitted or handle is None or not handle.isExposed()
                or self.pending != window.size() or self.painted != (view.size(), view.devicePixelRatioF())
                or view.nativeParentWidget() is not window or view.testAttribute(Qt.WA_NativeWindow)
                or window.testAttribute(Qt.WA_DontShowOnScreen) or view.rhi() is None):
            return False
        widget = view
        while widget is not None:
            if widget.graphicsEffect() is not None or widget.testAttribute(Qt.WA_WState_InPaintEvent):
                return False
            widget = widget.parentWidget()
        return True

    def eventFilter(self, obj, event):
        if (getattr(self, "pending", None) is None or event.type() != QEvent.UpdateRequest
                or not getattr(self, "window_ref", None) or obj is not self.window_ref()):
            return False
        view = self.parent()
        if (not getattr(view, "_failed", True) and view.isVisible() and view.updatesEnabled()
                and view.parentWidget()._running()):
            ready = self._stable(view, obj)
            self.pending = None
            if ready:
                self.painted = None
                self.submitted = False
                QCoreApplication.sendEvent(view, QPaintEvent(view.rect()))
                if self.painted is None and isValid(view):
                    view.update()
            else:
                view.update()
        else:
            self.pending = None
        return False


class EchoSurface(QRhiWidget):
    """普通控件仍处理焦点、手势和读屏。回波视口只负责一层原生纹理。"""

    failed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._state = _Resources()
        self._sync = _EchoUpdate(self)
        self._failed = False
        self.destroyed.connect(self._state.release)
        self.renderFailed.connect(self._fail)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.NoFocus)

    def _fail(self, reason=None):
        if not self._failed:
            self._failed = True
            self.failed.emit(str(reason or "回波视口初始化失败"))

    def showEvent(self, event):
        super().showEvent(event)
        self._sync.attach()

    def hideEvent(self, event):
        if (sync := getattr(self, "_sync", None)) is not None and isValid(sync):
            sync.detach()
        super().hideEvent(event)

    def releaseResources(self):
        self._sync.painted = self._sync.pending = None
        self._sync.submitted = False
        self._state.release()

    def render(self, cb):
        if self._failed:
            return
        state = self._state
        try:
            owner = self.parentWidget()
            target = self.renderTarget()
            size = target.pixelSize()
            if size.isEmpty():
                return
            layer = owner._echo_layer()
            changes = None
            if layer is not None:
                changes = state.prepare(self.rhi(), target, layer, self.devicePixelRatioF(), owner.isEnabled())
            else:
                state.uploaded = None
            cb.beginPass(target, ink("bg.base"), QRhiDepthStencilClearValue(1., 0), changes)
            try:
                if layer is not None:
                    cb.setGraphicsPipeline(state.pipeline)
                    cb.setViewport(QRhiViewport(0, 0, *size.toTuple()))
                    cb.setShaderResources(state.bindings)
                    cb.setVertexInput(0, [(state.vertex, 0)])
                    cb.draw(3)
            finally:
                cb.endPass()
            self._sync.painted = (self.size(), self.devicePixelRatioF())
        except Exception as error:
            self._fail(error)
