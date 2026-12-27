# -*- coding: utf-8 -*-
"""共享一份体、显示窗和事务修订的多平面重建视口。"""

from math import isfinite

import numpy as np
from PySide6.QtCore import Qt, Signal

from ._mpr_scene import MprScene
from ._render.block_index import BlockIndex
from ._render.controls import ActionView
from ._render.orbit import CameraDrag, CameraInput, navigation_tool, pan_pair, wheel_zoom
from ._render.rays import RayBox, validate_crop
from ._render.sections import Grid, VolumeScene, _NAMES, rotation
from ._render.sampling import scalar
from .source import MedicalError


class MprView(MprScene, CameraInput, ActionView):
    """同一时间显示三个正交或任意倾斜切面，按体仿射联动。"""

    _preferred = "rhi"
    plane_changed = Signal(object)
    position_changed = Signal(object)
    volume_changed = Signal(object)
    view_changed = Signal(object)

    def __init__(self, parent=None, *, backend="auto", layout="grid"):
        super().__init__(parent, backend=backend)
        self._grid = self._world = self._scene = None
        self._bad = False
        self._blocks = BlockIndex(self)
        self._crosshair = self._axis = None
        self._layers = []
        self._layout = "grid"
        self._sequence = 0
        self._title = ""
        self._version_drawn = -1
        self._init_view()
        self.set_layout(layout)

    def _init_view(self):
        self._active_name = "axial"
        self._angles = (0., 0., 0.)
        self._projection = "plane"
        self._thickness = 0.
        self._mode = "orthogonal"
        self._volume_angles = (-18., 24., -12.)
        self._volume_pan = (0., 0.)
        self._volume_zoom = 1.16
        self._volume_crop = ((0., 1.),)*3
        self._volume_mode = "composite"
        self._zoom = 1.
        self._pan = {k: (0., 0.) for k in _NAMES}
        self._drag = None
        self._linear = True
        self._invert = False
        self._center, self._width = 0., 1.

    @property
    def volume(self):
        """当前只读规则体。"""
        return self._grid.volume if self._grid else None

    @property
    def active_plane(self):
        """当前键盘和滚轮对应的平面键。"""
        return self._active_name

    def add_layer(self, layer):
        """安装共享视口的方向、十字线或数据叠层。"""
        if layer not in self._layers:
            layer._attach(self)
            self._layers.append(layer)
            self._refresh()
        return layer

    def remove_layer(self, layer):
        """卸下叠层并解除关联。"""
        if layer in self._layers:
            self._layers.remove(layer)
            layer._detach(self)
            self._refresh()

    def _clear(self):
        self._blocks.request(None)
        self._init_view()
        self._grid = self._world = self._scene = None
        self._bad = False
        self._title = ""

    def clear(self):
        self._clear()
        self.volume_changed.emit(None)
        self._publish("source")

    def set_document(self, volume, *, title=""):
        """只装载已验证为规则三维数组的有标定体。失败后清空旧内容。"""
        self._clear()
        if volume is not None:
            try:
                grid = Grid(volume)
                if grid.diameter/(.55*grid.minimum) > 4096 and self._layout == "grid":
                    raise MedicalError("volume.steps")
                center, width = grid.window()
            except (ValueError, TypeError):
                self._bad = True
                self.volume_changed.emit(None)
                self._publish("source")
                raise
            self._grid = grid
            if self._layout == "grid":
                self._blocks.request(grid)
            self._world = grid.center.copy()
            self._center, self._width = self._initial_window(grid, center, width)
            self._default = self._center, self._width
            self._title = str(title or volume.dimensions.get("modality", ""))
            if self._layout in _NAMES:
                self._active_name = self._layout
        self.volume_changed.emit(volume.ref if volume else None)
        self._publish("source")

    @staticmethod
    def _initial_window(grid, center, width):
        window = grid.volume.dimensions.get("window")
        if window and len(window) == 2 and window[1] > 1 and all(map(isfinite, window)):
            return window[0]-.5, window[1]-1.
        return center, width

    def set_layout(self, layout):
        """grid 四分区、linked 主从分区或 axial、coronal、sagittal 单平面。"""
        if layout not in ("grid", "linked", *_NAMES):
            raise ValueError("mpr.layout")
        if (layout == "grid" and self._grid and
                self._grid.diameter/(.55*self._grid.minimum) > 4096):
            raise MedicalError("volume.steps")
        self._drag = None
        if layout != self._layout:
            if layout != "grid":
                self._blocks.cancel()
            elif self._grid and self._grid.bounds is None:
                self._blocks.request(self._grid)
        self._layout = layout
        self._active_name = layout if layout in _NAMES else "axial"
        self._buttons.clear()
        self._publish("layout")

    def set_window(self, center, width, *, invert=False):
        """以定量域中心和跨度调整投影显示，源采样值不变。"""
        if not isfinite(center) or not isfinite(width) or width <= 0:
            raise ValueError("mpr.window")
        self._center, self._width, self._invert = float(center), float(width), bool(invert)
        self._publish("window")

    def set_interpolation(self, linear=True):
        """选择三线性或最近邻取样。"""
        self._linear = bool(linear)
        self._publish("interpolation")

    def set_angles(self, x, y, z):
        """按 X、Y、Z 顺序旋转空间正交基，角度单位为度。"""
        angles = tuple(float(v) for v in (x, y, z))
        rotation(angles)
        self._angles = angles
        self._mode = "oblique" if self._projection == "plane" else "thick"
        self._publish("orientation")

    def set_projection(self, mode="plane", thickness=0.):
        """plane 单面，mip 最大、minip 最小或 mean 平均。厚度使用空间单位。"""
        if (mode not in ("plane", "mip", "minip", "mean") or not isfinite(thickness)
                or thickness < 0 or (mode != "plane" and not thickness)):
            raise ValueError("mpr.projection")
        if self._grid and thickness > self._grid.minimum*4094:
            raise MedicalError("volume.steps")
        self._thickness = 0. if mode == "plane" else float(thickness)
        self._projection = mode
        self._mode = ("thick" if mode != "plane" else "oblique" if any(self._angles) else "orthogonal")
        self._publish("projection")

    def set_zoom(self, zoom):
        """统一调整三切面的缩放倍率。"""
        if not .05 <= zoom <= 64:
            raise ValueError("mpr.zoom")
        self._zoom = float(zoom)
        self._publish("zoom")

    def set_pan(self, plane, x, y):
        """单独按逻辑像素平移给定切面。"""
        if plane not in _NAMES or not all(map(isfinite, (x, y))):
            raise ValueError("mpr.pan")
        self._pan[plane] = (float(x), float(y))
        self._publish("pan")

    def reset_view(self):
        """复位交点、方向、投影和显示范围。"""
        self._init_view()
        if self._layout in _NAMES:
            self._active_name = self._layout
        if self._grid:
            self._world = self._grid.center.copy()
            self._center, self._width = self._default
        self._publish("reset")

    def position(self):
        """返回连续体素索引、世界坐标、参考空间、事务号与来源。"""
        if self._world is None:
            return None
        vol = self.volume
        return dict(ref=vol.ref, world=tuple(map(float, self._world)),
                    index=tuple(map(float, self._grid.index(self._world))),
                    space=vol.geometry.space, reference=vol.dimensions.get("reference", ""),
                    unit=vol.geometry.unit, plane=self._active_name, revision=self._sequence)

    def set_position(self, xyz, *, space="world", snap=False, clamp=False):
        """定位世界点或 index 连续体素。越界时默认拒绝，拖动可显式约束至体内。"""
        grid = self._grid
        point = np.asarray(xyz, float)
        if grid is None or point.shape != (3,) or space not in ("index", "world") or not np.isfinite(point).all():
            raise MedicalError("mpr.position")
        index = grid.index(point) if space == "world" else point
        if not clamp and (np.any(index < -1.e-7) or np.any(index > grid.shape-1+1.e-7)):
            raise MedicalError("mpr.bounds")
        index = np.clip(index, 0., grid.shape-1)
        if snap:
            index = np.floor(index+.5)
        world = self.volume.geometry.to_world(index)
        if np.allclose(world, self._world, atol=1.e-10, rtol=0.):
            return False
        self._world = world
        self._publish("position")
        return True

    def _publish(self, reason):
        if (reason in ("source", "reset") and self._grid and self._crosshair
                and self._crosshair.visible and self._crosshair.mode() == "snap"):
            self._world = self.volume.geometry.to_world(self._grid.shape//2)
        self._sequence += 1
        self._scene = None
        self._refresh()
        if self._grid:
            state = self.plane_state()
            self.plane_changed.emit(dict(state, reason=reason))
        else:
            self.plane_changed.emit(None)
        self.view_changed.emit(self.position())
        if reason in ("source", "reset", "position"):
            self.position_changed.emit(self.position())

    def plane_state(self):
        """返回正交基、共享点、厚度、投影方式及当前修订。"""
        if not self._grid:
            return None
        planes = {}
        for name in _NAMES:
            u, v, normal = self._grid.axes_for(name, self._angles)
            planes[name] = dict(origin=tuple(self._world), normal=tuple(normal), x=tuple(u), y=tuple(v))
        return dict(planes=planes, position=self.position(), angles=self._angles, zoom=self._zoom,
                    mode=self._projection, thickness=self._thickness, revision=self._sequence,
                    preview=dict(angles=self._volume_angles, zoom=self._volume_zoom, pan=self._volume_pan,
                                 crop=self._volume_crop, mode=self._volume_mode))

    def world_to_view(self, name, world):
        """将世界点正投影到当前布局的指定切面。"""
        part = self._part(name)
        return part.screen(np.asarray(world)) if part else None

    def view_to_world(self, point, plane=None):
        """反查该逻辑点对应的世界点。未指定分区时按当前布局命中。"""
        if plane is None:
            plane = self.plane_at(point)
        part = self._part(plane)
        return tuple(part.world(point)) if part else None

    def plane_at(self, point):
        """查找命中点所在切面。"""
        if self._grid:
            for part in self._layer().parts:
                if part.name in _NAMES and part.rect.contains(point):
                    return part.name
        return None

    def sample_at(self, world=None, *, linear=False):
        """从选定世界点返回原始体的定量域值，越界或无效时返回 None。"""
        if not self._grid:
            return None
        coords = self._grid.texture(self._world if world is None else world)
        value = scalar(self.volume, coords, linear)
        return float(value) if np.isfinite(value) else None

    def _part(self, name):
        if self._grid:
            return next((s for s in self._layer().parts if s.name == name), None)

    def _layer(self):
        if not self._grid:
            return None
        if self._scene is None or self._version_drawn != self._version:
            parts = []
            for name, rect in self._regions().items():
                if rect.width() < 1 or rect.height() < 1:
                    continue
                if name == "spaceView":
                    parts.append(self._preview(rect))
                    continue
                parts.append(self._grid.section(name, rect, self._world, zoom=self._zoom,
                                                angles=self._angles, thickness=self._thickness,
                                                mode=self._projection, pan=self._pan[name]))
            invert = self._invert != (self.volume.dimensions.get("photometric") == "MONOCHROME1")
            self._scene = VolumeScene(self.volume, tuple(parts), (self.width(), self.height()),
                                      self._center, self._width, self._linear, invert, grid=self._grid)
            self._version_drawn = self._version
        return self._scene

    def set_preview(self, *, angles=None, crop=None, mode=None, pan=None, zoom=None):
        """设置三维分区角度、裁剪、投影、逻辑像素平移及缩放，保留切片的独立视图。"""
        angles = self._volume_angles if angles is None else tuple(map(float, angles))
        rotation(angles)
        crop = self._volume_crop if crop is None else validate_crop(crop)
        mode = self._volume_mode if mode is None else mode
        pan = self._volume_pan if pan is None else pan_pair(pan)
        zoom = self._volume_zoom if zoom is None else float(zoom)
        if mode not in ("composite", "mip", "minip") or not .05 <= zoom <= 64:
            raise ValueError("mpr.preview")
        self._volume_pan, self._volume_zoom = pan, zoom
        self._volume_crop, self._volume_angles, self._volume_mode = crop, angles, mode
        self._publish("preview")

    def _preview(self, rect):
        return RayBox(self._grid, rect, angles=self._volume_angles, zoom=self._volume_zoom, pan=self._volume_pan,
                      crop=self._volume_crop, mode=self._volume_mode)

    def _action(self, key):
        cross = self._crosshair
        if cross and cross.visible and cross._action(key):
            return
        if key == "reset":
            self.reset_view()
        elif key == "orthogonal":
            self._angles = (0., 0., 0.)
            self.set_projection()
        elif key == "oblique":
            self._projection = "plane"
            self._thickness = 0.
            self.set_angles(*(self._angles if any(self._angles) else (14., 22., 0.)))
        elif key == "thick" and self._grid:
            if self._projection != "plane":
                self._choice(key, [(m, self._text(name)) for m, name in
                                   (("mip", "projectionMIP"), ("minip", "projectionMinIP"),
                                    ("mean", "projectionMean"))], self._projection, self._choose)
            else:
                self.set_projection("mip", 5.*self._grid.minimum)

    def _choose(self, mode):
        self.set_projection(mode, self._thickness)

    def _locate(self, point, name):
        pos = self.view_to_world(point, name)
        if pos:
            if self._crosshair and self._crosshair.visible:
                self._crosshair._locate(pos)
            else:
                self.set_position(pos, clamp=True)

    def _layer_event(self, kind, event):
        return any(layer.visible and hasattr(layer, "_handle") and layer._handle(kind, event)
                   for layer in reversed(self._layers))

    def leaveEvent(self, event):
        for layer in self._layers:
            if layer.visible and hasattr(layer, "_leave"):
                layer._leave()
        super().leaveEvent(event)

    def on_ui_activated(self):
        super().on_ui_activated()
        self._blocks.resume()

    def on_ui_deactivated(self):
        self._blocks.suspend()
        self._drag = None
        super().on_ui_deactivated()

    def mousePressEvent(self, event):
        if self._drag:
            event.accept()
            return
        preview = self._part("spaceView")
        if preview and preview.rect.contains(event.position()) and (tool := navigation_tool(event)):
            self.setFocus(Qt.MouseFocusReason)
            self._drag = CameraDrag(event, tool, preview.rect, ray=True)
            event.accept()
            return
        if self._layer_event("press", event):
            return
        name = self.plane_at(event.position())
        if self._hit(event.position()) or not name:
            return super().mousePressEvent(event)
        self._active_name = name
        self.setFocus(Qt.MouseFocusReason)
        mode = "position"
        if event.button() == Qt.MiddleButton:
            mode = "pan"
        elif event.button() == Qt.RightButton:
            mode = "rotate" if self._mode == "oblique" else "window"
        elif event.modifiers() & Qt.ShiftModifier:
            mode = "rotate"
        self._begin_tool(event, mode, name, event.position(), self._angles, self._center, self._width, self._pan[name])
        if mode == "position":
            self._locate(event.position(), name)
        self._refresh()

    def _drag_to(self, pos):
        if isinstance(self._drag, CameraDrag):
            self._drag.update(pos, self.set_preview, self._volume_angles, self._volume_pan)
            return
        mode, name, start, angles, center, width, pan = self._drag
        delta = pos-start
        if mode == "rotate":
            self.set_angles(angles[0]-delta.y()*.45, angles[1]+delta.x()*.45, angles[2])
        elif mode == "window":
            self.set_window(center-width*delta.y()/260, max(.00001, width*(1+delta.x()/260)),
                            invert=self._invert)
        elif mode == "pan":
            self.set_pan(name, pan[0]+delta.x(), pan[1]+delta.y())
        else:
            self._locate(pos, name)

    def mouseMoveEvent(self, event):
        if self._drag:
            self._drag_to(event.position())
        elif not self._layer_event("move", event):
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if isinstance(self._drag, CameraDrag):
            event.accept()
            if event.button() != self._drag.button:
                return
            drag, self._drag = self._drag, None
            if drag.finish(event, self.set_preview, self._volume_angles, self._volume_pan):
                preview = self._part("spaceView")
                hit = preview.pick(self._layer(), event.position()) if preview else None
                if hit:
                    if self._crosshair and self._crosshair.visible:
                        self._crosshair._locate(hit["world"])
                    else:
                        self.set_position(hit["world"], clamp=True)
        elif self._drag:
            self._drag_to(event.position())
            self._drag = None
        elif self._press is not None or not self._layer_event("release", event):
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        preview = self._part("spaceView")
        if preview and preview.rect.contains(event.position()):
            wheel_zoom(event, self.set_preview, preview.rect, self._volume_zoom, self._volume_pan)
            return
        if self._layer_event("wheel", event):
            return
        name = self.plane_at(event.position())
        if not name:
            return super().wheelEvent(event)
        self._active_name = name
        delta = event.angleDelta().y() or event.pixelDelta().y()
        steps = max(-6., min(6., delta/120))
        if event.modifiers() & Qt.ControlModifier:
            self.set_zoom(min(64., max(.05, self._zoom*1.2**steps)))
        elif event.modifiers() & Qt.ShiftModifier and self._projection != "plane":
            self.set_projection(self._projection, min(self._grid.minimum*4094,
                                max(self._grid.minimum, self._thickness+self._grid.minimum*steps)))
        elif steps:
            normal = self._part(name).normal
            self._step(normal, -1 if steps > 0 else 1)

    def _step(self, axis, count):
        if self._grid:
            direction = axis/np.linalg.norm(self._grid.inverse @ axis)
            point = self._world+count*direction
            if self._crosshair and self._crosshair.visible:
                self._crosshair._locate(point)
            else:
                self.set_position(point, clamp=True)

    def keyPressEvent(self, event):
        if self._layer_event("key", event):
            return
        if self._grid and event.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down,
                                          Qt.Key_PageUp, Qt.Key_PageDown):
            key = event.key()
            u, v, n = self._grid.axes_for(self._active_name, self._angles)
            axis = u if key in (Qt.Key_Left, Qt.Key_Right) else v if key in (Qt.Key_Up, Qt.Key_Down) else n
            self._step(axis, -1 if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp) else 1)
        elif event.key() == Qt.Key_0:
            self.reset_view()
        elif event.key() == Qt.Key_I:
            self.set_window(self._center, self._width, invert=not self._invert)
        else:
            super().keyPressEvent(event)
