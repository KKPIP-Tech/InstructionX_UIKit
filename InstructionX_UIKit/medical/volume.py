# -*- coding: utf-8 -*-
"""三维体的原生 QRhi 交互视口。体绘制和手柄使用相同相机与裁剪几何。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal

from ._render.block_index import BlockIndex
from ._render.controls import ActionView
from ._render.orbit import CameraDrag, CameraInput, navigation_tool, orbit, pan_pair, wheel_zoom
from ._render.rays import RayBox, curve_points, default_curve, validate_crop
from ._render.screen_spans import SPAN_BYTES
from ._render.sections import Grid, VolumeScene, _MAX_RAYS, rotation
from ._volume_scene import VolumeSceneUI
from .source import MedicalError
from .transfer import TransferCurve


class VolumeView(VolumeSceneUI, CameraInput, ActionView):
    """体绘制、极大极小投影与归一化体素边界裁剪。"""

    _preferred = "rhi"
    volume_changed = Signal(object)
    camera_changed = Signal(object)
    crop_changed = Signal(object)
    transfer_changed = Signal(object)
    transfer_requested = Signal()
    point_picked = Signal(object)
    resource_limited = Signal(str)

    def __init__(self, parent=None, *, backend="auto", controls=True, max_bytes=1 << 30):
        super().__init__(parent, backend=backend)
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("volume.budget")
        self._layers = []
        self._max_bytes = max_bytes
        self._blocks = BlockIndex(self)
        self._controls = bool(controls)
        self._tracks = {}
        self._grid = self._scene = None
        self._issue = self._title = ""
        self._initial = (0., 1.)
        self._version_drawn = -1
        self._defaults()
        self.backend_changed.connect(self._backend)

    def _defaults(self):
        self._angles = (-18., 24., -12.)
        self._zoom = 1.1
        self._pan = (0., 0.)
        self._opacity = .84
        self._fov = 35.
        self._perspective = True
        self._visible_box = True
        self._mode = "composite"
        self._crop = ((0., 1.),)*3
        self._target = self._step = None
        self._focus = self._press = self._hover = None
        self._curve = None
        self._curve_mode = "linear"
        self._shading = self._linear = True
        self._center, self._width = self._initial
        self._invert = False
        self._drag = self._pick = self._corner = None
        self._side = False

    @property
    def volume(self):
        """当前已验证的规则体。"""
        return self._grid.volume if self._grid else None

    def add_layer(self, layer):
        """挂载共享当前体纹理通道、相机和裁剪的图层。"""
        if layer not in self._layers:
            layer._attach(self)
            self._layers.append(layer)
            self._refresh()
        return layer

    def remove_layer(self, layer):
        """解除图层的设备和信号引用。"""
        if layer in self._layers:
            self._layers.remove(layer)
            layer._detach(self)
            self._refresh()

    def set_document(self, volume, *, title="", step=None):
        """装入规则体并锁定物理采样步长。超出预算或可验证步数时报告受限。"""
        self._blocks.request(None)
        self._grid = self._scene = None
        self._issue = self._title = ""
        self._initial = (0., 1.)
        self._defaults()
        if volume is not None:
            try:
                grid = Grid(volume)
                step = float(step if step is not None else grid.minimum*.55)
                if not isfinite(step) or step <= 0 or grid.diameter/step > _MAX_RAYS:
                    raise MedicalError("volume.steps")
                data = volume.voxels
                per_voxel = 2
                if data.dtype.kind == "f":
                    per_voxel = 4 if grid.limits()[2] else 16
                if data.size*max(data.itemsize, per_voxel)+2048 > self._max_bytes:
                    raise MedicalError("volume.budget")
                self._initial = grid.window()
            except MedicalError as exc:
                self._issue = exc.code
                self.volume_changed.emit(None)
                self.resource_limited.emit(exc.code)
                self._refresh()
                raise
            self._grid = grid
            self._blocks.request(grid, self._max_bytes-data.size*max(data.itemsize, per_voxel)-4096-SPAN_BYTES)
            self._step = step
            self._center, self._width = self._initial
            self._title = str(title or volume.dimensions.get("modality", ""))
        self.volume_changed.emit(volume.ref if volume else None)
        self._changed()

    def _backend(self, name):
        if name == "raster" and self._failure:
            self.resource_limited.emit(self._failure)

    def clear(self):
        """移除体数据、拾取和显示状态。"""
        self.set_document(None)

    def set_controls(self, enabled):
        """开关顶部工具栏和参数侧栏，关闭时使用完整绘图区。"""
        self._controls = bool(enabled)
        self._side = False
        self._buttons.clear()
        self._refresh()

    def set_camera(self, *, angles=None, zoom=None, perspective=None, fov=None, focus=None, pan=None):
        """围绕世界点 focus 旋转和缩放，pan 是屏幕逻辑像素偏移，不改变世界点。"""
        angles = self._angles if angles is None else tuple(map(float, angles))
        rotation(angles)
        zoom = self._zoom if zoom is None else float(zoom)
        fov = self._fov if fov is None else float(fov)
        pan = self._pan if pan is None else pan_pair(pan)
        if not .05 <= zoom <= 64 or not 5 <= fov <= 120:
            raise ValueError("volume.camera")
        if focus is not None:
            focus = np.asarray(focus, float)
            if (not self._grid or focus.shape != (3,) or not np.isfinite(focus).all() or
                    np.any(np.abs(self._grid.texture(focus)-.5) > .5)):
                raise ValueError("volume.focus")
            self._target = tuple(map(float, focus))
        self._angles, self._zoom, self._fov, self._pan = angles, zoom, fov, pan
        if perspective is not None:
            self._perspective = bool(perspective)
        self._changed()

    def camera(self):
        """报告相机、投影、采样步长和版本。步长在交互期间不变。"""
        return dict(angles=self._angles, zoom=self._zoom, fov=self._fov, perspective=self._perspective,
                    focus=self._target, pan=self._pan, mode=self._mode, opacity=self._opacity, step=self._step,
                    linear=self._linear, shade=self._shading, version=self._version,
                    ref=self.volume.ref if self._grid else None)

    def _changed(self):
        self._pick = None
        self._refresh()
        self.camera_changed.emit(self.camera())

    def set_mode(self, mode):
        """选择 composite 体绘制、mip 最大值或 minip 最小值。"""
        if mode not in ("composite", "mip", "minip"):
            raise ValueError("volume.mode")
        self._mode = mode
        self._changed()

    def set_window(self, center, width, *, invert=False):
        """用定量域中心与跨度将采样值映射到传递函数。"""
        if not isfinite(center) or not isfinite(width) or width <= 0:
            raise ValueError("volume.window")
        self._center, self._width, self._invert = float(center), float(width), bool(invert)
        self._changed()

    def set_sampling(self, *, linear=True, shading=True, step=None):
        """选择插值、梯度光照和明确的物理步长。过多步数会拒绝，不截断体。"""
        if step is not None:
            if not self._grid or not isfinite(step) or step <= 0 or self._grid.diameter/step > _MAX_RAYS:
                raise MedicalError("volume.steps")
            self._step = float(step)
        self._linear, self._shading = bool(linear), bool(shading)
        self._changed()

    def set_opacity(self, value):
        """设置每个最小采样间距的全局不透明度倍率。"""
        if not 0. <= value <= 1.:
            raise ValueError("volume.opacity")
        self._opacity = float(value)
        self._changed()

    def set_transfer(self, points=None, *, interpolation="linear"):
        """以 TransferCurve 或 2 至 64 个位置、颜色、不透明度三元组设置映射。"""
        if isinstance(points, TransferCurve):
            points, interpolation = points.points, points.interpolation
        if interpolation not in ("linear", "smooth", "step"):
            raise ValueError("volume.interpolation")
        self._curve = None if points is None else curve_points(points)
        self._curve_mode = interpolation
        self._changed()
        self.transfer_changed.emit(self.transfer())

    def transfer(self):
        """当前灰阶映射、非预乘颜色和透明度节点。"""
        return dict(points=self._curve or default_curve(), interpolation=self._curve_mode,
                    center=self._center, width=self._width, invert=self._invert)

    def set_crop(self, ranges):
        """X、Y、Z 三个轴各给一对归一化外边界，低端须严格小于高端。"""
        crop = validate_crop(ranges)
        if self._crop != crop:
            self._crop = crop
            self._changed()
            self.crop_changed.emit(self._crop)

    def crop(self):
        """当前三轴裁剪外边界。"""
        return self._crop

    def set_box_visible(self, visible):
        """显示或隐藏八角裁剪线框，不改变裁剪范围。"""
        self._visible_box = bool(visible)
        self._refresh()

    def reset_view(self):
        """复位相机、裁剪、颜色和显示方式，保留装入时的采样精度。"""
        old = self._step
        self._defaults()
        self._step = old
        self._changed()
        self.crop_changed.emit(self._crop)
        self.transfer_changed.emit(self.transfer())

    def _layer(self):
        if not self._grid:
            return None
        if not self._scene or self._version_drawn != self._version:
            part = RayBox(self._grid, self._region(), angles=self._angles, zoom=self._zoom,
                          perspective=self._perspective, fov=self._fov, crop=self._crop,
                          opacity=self._opacity, mode=self._mode, step=self._step,
                          curve=self._curve, interpolation=self._curve_mode, shade=self._shading,
                          focus=self._target, pan=self._pan)
            invert = self._invert != (self.volume.dimensions.get("photometric") == "MONOCHROME1")
            self._scene = VolumeScene(self.volume, (part,), (self.width(), self.height()),
                                      self._center, self._width, self._linear, invert, grid=self._grid)
            self._version_drawn = self._version
        return self._scene

    def pick(self, point):
        """在逻辑点沿同一光线采样。体绘制返回累计不透明度达到 10% 的首点，透明时无命中。"""
        scene = self._layer()
        return scene.parts[0].pick(scene, QPointF(point)) if scene else None

    def project(self, world):
        """按当前相机将世界点投影到逻辑坐标。"""
        scene = self._layer()
        return scene.parts[0].project(world) if scene else None

    def crop_handles(self):
        """返回八个屏幕角点，低高端按 XYZ 三位二进制排序。"""
        return tuple(self._layer().parts[0].corners()) if self.volume else ()

    def _action(self, key):
        if key in ("composite", "mip", "minip"):
            self.set_mode(key)
        elif key == "reset":
            self.reset_view()
        elif key == "volumeShowBox":
            self.set_box_visible(not self._visible_box)
        elif key == "panel":
            self._side = not self._side
            self._refresh()
        elif key == "volumeTransfer":
            self.transfer_requested.emit()
        elif key in ("volumeOrthogonal", "volumePerspective"):
            self.set_camera(perspective=key == "volumePerspective")
        elif key.startswith("track."):
            self._nudge(key[6:], 1.)

    def _handle(self, point):
        if self._visible_box and self.volume:
            for i, handle in enumerate(self.crop_handles()):
                if (handle-point).manhattanLength() < 13:
                    return i
        return None

    def _selection(self, index, pos):
        ranges = [list(r) for r in self._crop]
        axis, end = divmod(index, 2)
        other = ranges[axis][1-end]
        epsilon = min(.01, 1./self._grid.shape[axis]) if self._grid else .01
        low, high = (min(1., other+epsilon), 1.) if end else (0., max(0., other-epsilon))
        ranges[axis][end] = max(low, min(high, pos))
        self.set_crop(ranges)

    def _nudge(self, key, step):
        if key == "fov":
            self.set_camera(fov=max(5., min(120., self._fov+step)))
        elif key == "alpha":
            self.set_opacity(max(0., min(1., self._opacity+step*.01)))
        elif key.isdecimal():
            index = int(key)
            v = self._crop[index//2][index%2]
            self._selection(index, v+step*.01)

    def _move_track(self, key, pt):
        r = self._tracks[key]
        t = max(0., min(1., (pt.x()-r.x())/r.width()))
        if key == "fov":
            self.set_camera(fov=5.+115.*t)
        elif key == "alpha":
            self.set_opacity(t)
        else:
            self._selection(int(key), t)

    def on_ui_activated(self):
        super().on_ui_activated()
        self._blocks.resume()

    def on_ui_deactivated(self):
        self._blocks.suspend()
        self._drag = self._corner = None
        super().on_ui_deactivated()

    def _cancel_drag(self):
        self._drag = None
        if self._corner is not None:
            self._corner = None
            self._refresh()

    def mousePressEvent(self, event):
        if self._drag:
            event.accept()
            return
        pt = event.position()
        self.setFocus(Qt.MouseFocusReason)
        if event.button() == Qt.LeftButton:
            for key, r in self._tracks.items():
                if not r.adjusted(-6, 0, 6, 0).contains(pt):
                    continue
                if key.isdecimal():
                    i = int(key)//2
                    t = (pt.x()-r.left())/r.width()
                    key = str(2*i+int(t > sum(self._crop[i])*.5))
                self._focus = "track."+key
                self._begin_tool(event, "track", key)
                self._move_track(key, pt)
                return
        if not self.volume or self._hit(pt) or not self._region().contains(pt):
            return super().mousePressEvent(event)
        index = self._handle(pt) if event.button() == Qt.LeftButton else None
        if index is not None:
            self._corner = index
            self._begin_tool(event, "handle", index, pt, self._crop, self._layer().parts[0])
        elif event.button() == Qt.RightButton:
            self._begin_tool(event, "window", pt, self._center, self._width)
        elif tool := navigation_tool(event):
            self._focus = None
            self._drag = CameraDrag(event, tool, self._region(), ray=True)
        else:
            return super().mousePressEvent(event)
        event.accept()

    def _move(self, point, modifiers):
        action, *args = self._drag
        if action == "track":
            self._move_track(args[0], point)
        elif action == "handle":
            index, start, crop, ray = args
            ends = [(index >> (2-i)) & 1 for i in range(3)]
            at = np.array([crop[i][end] for i, end in enumerate(ends)])
            world = self.volume.geometry.to_world(at*self._grid.shape-.5)
            dirs = self.volume.geometry.affine[:3, :3]*self._grid.shape
            origin = ray.project(world)
            basis = np.array([((ray.project(world+v*.0001)-origin)*10000).toTuple()
                              for v in dirs.T]).T
            delta = np.asarray((point-start).toTuple())
            if modifiers & Qt.ShiftModifier:
                axis = int(np.argmin(np.linalg.norm(basis, axis=0)))
                adjustment = np.zeros(3)
                adjustment[axis] = -delta[1]/max(1., self._region().height())
            else:
                adjustment = np.linalg.pinv(basis, rcond=.001) @ delta
            result = [list(pair) for pair in crop]
            for i, end in enumerate(ends):
                other = crop[i][1-end]
                epsilon = min(.01, 1/self._grid.shape[i])
                lo, hi = (min(1., other+epsilon), 1.) if end else (0., max(0., other-epsilon))
                result[i][end] = max(lo, min(hi, at[i]+adjustment[i]))
            self.set_crop(result)
        elif action == "window":
            pt, center, width = args
            d = point-pt
            self.set_window(center-width*d.y()/260, max(.00001, width*(1+d.x()/260)), invert=self._invert)

    def mouseMoveEvent(self, event):
        if isinstance(self._drag, CameraDrag):
            self._drag.update(event.position(), self.set_camera, self._angles, self._pan)
            event.accept()
        elif self._drag:
            self._move(event.position(), event.modifiers())
        else:
            super().mouseMoveEvent(event)
            if self.volume and self._region().contains(event.position()):
                self.setCursor(Qt.SizeAllCursor if self._handle(event.position()) is not None
                               else Qt.OpenHandCursor)

    def mouseReleaseEvent(self, event):
        if isinstance(self._drag, CameraDrag):
            if event.button() == self._drag.button:
                drag, self._drag = self._drag, None
                if drag.finish(event, self.set_camera, self._angles, self._pan):
                    self._pick = self.pick(event.position())
                    self.point_picked.emit(self._pick)
                    self._refresh()
            event.accept()
        elif self._drag:
            self._move(event.position(), event.modifiers())
            self._drag = self._corner = None
            self._refresh()
        else:
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if self.volume and self._region().contains(event.position()):
            wheel_zoom(event, self.set_camera, self._region(), self._zoom, self._pan)
        else:
            event.ignore()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_0:
            self.reset_view()
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = -1 if key in (Qt.Key_Left, Qt.Key_Down) else 1
            if self._focus and self._focus.startswith("track."):
                self._nudge(self._focus[6:], step)
            else:
                horizontal = key in (Qt.Key_Left, Qt.Key_Right)
                self.set_camera(angles=orbit(self._angles, step if horizontal else 0,
                                             0 if horizontal else -step, np.deg2rad(5.), ray=True))
        else:
            super().keyPressEvent(event)
