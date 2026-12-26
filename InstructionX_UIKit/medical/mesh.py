# -*- coding: utf-8 -*-
"""曲面分区视口。几何、配准变换、仅供展示的分离偏移与相机分别保存。"""

from dataclasses import replace
from math import isfinite
from time import monotonic_ns

import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage

from ._mesh_feed import MeshFeed
from ._mesh_scene import MeshSceneUI
from ._render.controls import ActionView
from ._render.mesh_geometry import DrawPart, FaceIndex, MeshScene, apply, corners, section_lines, validate_pose
from ._render.mesh_preparation import PickPreparation
from ._render.orbit import CameraDrag, CameraInput, navigation_tool, orbit, wheel_zoom
from ._render.sections import rotation
from .documents import Mesh
from .source import MedicalError


class MeshView(MeshSceneUI, CameraInput, ActionView):
    """宿主提供网格、可选配准和贴图。默认不假定模型单位或跨层配准。"""

    _preferred = "rhi"
    surface_picked = Signal(object)
    camera_changed = Signal(object)
    layers_changed = Signal(object)
    partition_changed = Signal(object)
    snapshot_requested = Signal(object)
    clip_changed = Signal(object)
    resource_limited = Signal(str)

    def __init__(self, parent=None, *, backend="auto", controls=True,
                 max_bytes=1 << 30, max_parts=128):
        super().__init__(parent, backend=backend)
        self._feed = MeshFeed(max_bytes=max_bytes, max_parts=max_parts)
        self._controls = bool(controls)
        self._layer_tool = None
        self._deadline = QTimer(self)
        self._deadline.setSingleShot(True)
        self._deadline.setTimerType(Qt.PreciseTimer)
        self._deadline.timeout.connect(self._expired)
        self._scene, self._drawn = None, -1
        self._limited = self._side = False
        self._tracks = {}
        self._scroll = 0
        self._initial = (0., 0., 0.)
        self._style = "solid"
        self._tool = "rotate"
        self._preparation = PickPreparation(self)
        self._initialize()

    def _initialize(self):
        self._preparation.cancel()
        self._labels, self._alpha, self._visible, self._images = {}, {}, {}, {}
        self._indices, self._bounds, self._offsets = {}, {}, {}
        self._plain = set()
        self._registered = set()
        self._clip = self._drag = self._picked = self._active_key = None
        self._show_only = False
        self._scroll = 0
        self._angles, self._zoom, self._pan = self._initial, 1., (0., 0.)
        self._center, self._extent = np.zeros(3), 1.
        self._dimensions = (1., 1.)
        self._ticket = getattr(self, "_ticket", 0)+1
        self._scene = None

    def set_document(self, meshes, *, names=None, poses=None, registered=(), offsets=None,
                     angles=(0., 0., 0.)):
        """替换全量快照。poses 为刚性位姿，offsets 仅平移显示，registered 显式确认共同空间。"""
        angles = tuple(map(float, angles))
        rotation(angles)
        items = () if meshes is None else (meshes,) if isinstance(meshes, Mesh) else meshes
        candidate = MeshFeed(max_bytes=self._feed.max_bytes, max_parts=self._feed.max_parts)
        candidate.reset(items, poses)
        keys = candidate.parts.keys()
        supplied = set(registered)
        shifts = {k: self._offset(v) for k, v in (offsets or {}).items()}
        if not (supplied | shifts.keys() | (poses or {}).keys() | (names or {}).keys()) <= keys:
            raise MedicalError("mesh.partition")
        self._deadline.stop()
        candidate.generation = self._feed.generation+1
        self._feed = candidate
        self._focus = self._hover = self._press = None
        self._buttons.clear()
        self._tracks.clear()
        self._initial = angles
        self._initialize()
        self._registered = supplied
        self._offsets = shifts
        self._labels = {k: str(s) for k, s in (names or {}).items()}
        self._alpha = dict.fromkeys(keys, 1.)
        self._visible = dict.fromkeys(keys, True)
        self._active_key = next(iter(keys), None)
        self._tool = "rotate"
        self._limited = False
        self._fit()
        self._notify(None, "source")

    def _offset(self, value):
        v = np.asarray(value, float)
        if v.shape != (3,) or not np.isfinite(v).all():
            raise MedicalError("mesh.offset")
        return tuple(map(float, v))

    def _need(self, key):
        if key not in self._feed.display:
            raise MedicalError("mesh.partition")
        return self._feed.display[key]

    def _model(self, key):
        item = self._need(key)
        transform = item.pose.copy()
        if item.mesh.unit and item.mesh.calibration:
            transform[:3, :3] *= item.mesh.scale
        return transform

    def _visual(self, key):
        model = self._model(key)
        model[:3, 3] += self._offsets.get(key, (0., 0., 0.))
        return model

    def _fit(self):
        all_corners = []
        for key, item in self._feed.display.items():
            if key not in self._bounds:
                self._bounds[key] = corners(item.mesh)
            if self._visible[key]:
                all_corners.append(apply(self._visual(key), self._bounds[key]))
        if all_corners:
            pts = np.concatenate(all_corners)
            self._center = (pts.max(axis=0)+pts.min(axis=0))*.5
            self._extent = max(float(np.linalg.norm(pts-self._center, axis=1).max()), 1.e-7)
            self._dimensions = np.maximum(np.ptp(pts @ rotation(self._initial).T, axis=0)[:2], 1.e-7)

    def _view_matrix(self):
        r = self._region()
        orient = rotation(self._angles)
        bounds = [apply(self._visual(k), self._bounds[k]) for k in self._feed.display if self._visible[k]]
        depth = self._extent
        if bounds:
            depth = max(depth, float(np.linalg.norm(np.concatenate(bounds)-self._center, axis=1).max()))
        scale = self._zoom*.88*min(r.width()/self._dimensions[0], r.height()/self._dimensions[1])
        w, h = max(1, self.width()), max(1, self.height())
        x, y = np.array(r.center().toTuple())+self._pan
        result = np.eye(4)
        result[:3, :3] = np.diag([2.*scale/w, -2.*scale/h, .98/depth]) @ orient
        result[:3, 3] = (2*x/w-1, 1-2*y/h, 0.)-result[:3, :3] @ self._center
        return result

    def _local_plane(self, key):
        if self._clip is None:
            return None
        return tuple(self._visual(key).T @ np.asarray(self._clip))

    def _layer(self):
        if not self._feed.display:
            return None
        if self._drawn != self._version or self._scene is None:
            view = self._view_matrix()
            parts = []
            for k, item in self._feed.display.items():
                if not self._visible[k]:
                    continue
                style = self._style
                if style == "wire" and self._active_key != k:
                    style = "solid"
                part = DrawPart(item.mesh, view @ self._visual(k), self._model(k),
                                self._alpha[k], "medical.enamel", style,
                                None if self._show_only else self._local_plane(k),
                                self._images.get(k) if k not in self._plain else None,
                                item.state, k not in self._plain)
                parts.append(part)
            parts.sort(key=lambda p: (p.opacity < 1., -float(apply(
                p.matrix, self._bounds[p.mesh.partition].mean(axis=0))[2])))
            self._scene = MeshScene(tuple(parts), self._region(), (self.width(), self.height()))
            self._drawn = self._version
        return self._scene

    def partitions(self):
        """按装入顺序返回当前观看版本的分区对象。"""
        return {k: item.mesh for k, item in self._feed.display.items()}

    def partition_states(self):
        """每个分区的观看、接收和待替换引用，以及提交、失效与时间状态。"""
        return self._feed.states()

    def set_names(self, names):
        """更新界面标题。键和持久化引用不发生变化。"""
        if set(names)-self._feed.display.keys():
            raise MedicalError("mesh.partition")
        self._labels = {k: str(v) for k, v in names.items()}
        self._refresh()

    def set_pose(self, key, pose, *, registered=False):
        """显式更新刚性配准。等待分区、冻结或过期时不可更改。"""
        item = self._need(key)
        if self._feed.frozen is not None or item.state not in ("ready", "updated"):
            raise MedicalError("mesh.locked")
        self._feed.mutate(key, replace(item, pose=validate_pose(pose)))
        (self._registered.add if registered else self._registered.discard)(key)
        self._fit()
        self._notify(key, "pose")

    def set_offset(self, key, shift):
        """仅供分层展示，几何与跨层可信性均保持原样。"""
        self._need(key)
        self._offsets[key] = self._offset(shift)
        self._fit()
        self._changed()

    def can_measure_between(self, first, second):
        """不同分区需要显式配准、共同参考空间和相同的已核验单位。"""
        a, b = self._need(first).mesh, self._need(second).mesh
        if any(self._feed.parts[k].state not in ("ready", "updated") or
               self._feed.parts[k].mesh.ref != self._need(k).mesh.ref for k in (first, second)):
            return False
        return (first == second or bool({first, second} <= self._registered and a.space and
                a.space == b.space and a.unit and a.unit == b.unit and a.calibration and b.calibration))

    def set_materials_visible(self, key, visible):
        """切换本地材质和外部贴图。只影响显示，不改变网格拓扑、原片修订或量测锚点。"""
        self._need(key)
        if visible:
            self._plain.discard(key)
        else:
            self._plain.add(key)
        self._refresh()
        self.layers_changed.emit(self.layer_state())

    def _material_info(self, key):
        mesh = self._need(key).mesh
        app = mesh.materials.get("appearance")
        external = key in self._images
        issues = mesh.materials.get("issues", ())
        if app and not external and self._surface is not None and (d := self._surface.rhi()) is not None:
            from PySide6.QtGui import QRhi
            maximum = d.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
            if any(max(w,h) > maximum for w,h,_ in app[2]):
                issues += ("device",)
        return dict(materials=bool(app or external), materials_visible=key not in self._plain,
                    texture=bool(external or app and app[2]), material_issues=issues)

    def set_texture(self, key, image):
        """从宿主接收已获准的二维纹理副本，传 None 清除。要求源网格已有 UV。"""
        mesh = self._need(key).mesh
        if image is None:
            self._images.pop(key, None)
        else:
            if mesh.uv is None or not isinstance(image, QImage) or image.isNull():
                raise MedicalError("mesh.texture")
            size = sum(v.sizeInBytes() for k, v in self._images.items() if k != key)
            if size+image.width()*image.height()*4 > self._feed.max_bytes:
                raise MedicalError("mesh.limit")
            self._images[key] = image.convertToFormat(QImage.Format_RGBA8888).copy()
        self._changed()

    def set_opacity(self, key, opacity):
        """独立控制一个分区的不透明度。完全透明时不参与拾取。"""
        self._need(key)
        if not 0 <= opacity <= 1:
            raise ValueError("mesh.opacity")
        self._alpha[key] = float(opacity)
        self._changed()

    def set_visible(self, key, visible):
        """控制分区可见性，保留原始数据和相机。"""
        self._need(key)
        self._visible[key] = bool(visible)
        self._changed()

    def select_partition(self, key):
        """设置当前检查线框和属性的分区。"""
        self._need(key)
        self._active_key = key
        self._changed()

    def set_mode(self, mode):
        """solid 为带材质曲面，wire 在选中层叠加拓扑，points 为点云。"""
        if mode not in ("solid", "wire", "points"):
            raise ValueError("mesh.mode")
        self._style = mode
        self._changed()

    def _changed(self):
        self._ticket += 1
        self._picked = None
        self._refresh()
        self._preparation.request()
        self.layers_changed.emit(self.layer_state())

    def layer_state(self):
        """返回显示设置和注册状态，不泄露实际文件路径。"""
        return dict(active=self._active_key, mode=self._style, tool=self._tool,
                    layers={k: dict(visible=self._visible[k], opacity=self._alpha[k],
                                    **self._material_info(k), registered=k in self._registered,
                                    offset=self._offsets.get(k, (0., 0., 0.)))
                            for k in self._feed.display})

    def set_camera(self, *, angles=None, zoom=None, pan=None):
        """绕三轴旋转，按逻辑像素平移；缩放不修改源坐标或视口采样。"""
        angles = self._angles if angles is None else tuple(map(float, angles))
        rotation(angles)
        zoom = self._zoom if zoom is None else float(zoom)
        pan = self._pan if pan is None else tuple(map(float, pan))
        if not .02 <= zoom <= 128. or len(pan) != 2 or not all(map(isfinite, pan)):
            raise ValueError("mesh.camera")
        self._angles, self._zoom, self._pan = angles, zoom, pan
        self._ticket += 1
        self._refresh()
        self.camera_changed.emit(self.camera())

    def camera(self):
        """报告正交投影的视角、缩放、平移和画面修订号。"""
        return dict(angles=self._angles, zoom=self._zoom, pan=self._pan,
                    center=tuple(map(float, self._center)), version=self._version)

    def reset_view(self):
        """以可见分区的包围盒重新适配相机。"""
        self._cancel_drag()
        self._fit()
        self.set_camera(angles=self._initial, zoom=1., pan=(0., 0.))

    def set_clip(self, plane=None, *, guide_only=False):
        """显示空间的剖切平面 (a, b, c, d)，保留非负半空间。传 None 取消。"""
        if plane is not None:
            plane = np.asarray(plane, float)
            if plane.shape != (4,) or not np.isfinite(plane).all() or np.linalg.norm(plane[:3]) < 1.e-10:
                raise MedicalError("mesh.plane")
            plane = tuple(map(float, plane/np.linalg.norm(plane[:3])))
        self._clip, self._show_only = plane, bool(guide_only)
        self._changed()
        self.clip_changed.emit(dict(plane=plane, guide_only=self._show_only))

    def section(self, key):
        """返回当前剖面交线的局部坐标。只包含可验证的三角形交段。"""
        mesh = self._need(key).mesh
        if not self.can_measure_between(key, key) or self._clip is None:
            raise MedicalError("mesh.section")
        return section_lines(mesh, self._local_plane(key))

    def project(self, key, point):
        """局部坐标转屏幕逻辑像素，隐藏的分区返回 None。"""
        if (scene := self._layer()) is not None:
            return scene.project(key, point)
        return None

    def pick(self, pos, *, radius=6.):
        """按深度选取当前已提交且有效的面或点，不从设备同步读取画面。"""
        scene = self._layer()
        if scene is None or not scene.region.contains(pos):
            return None
        hits = []
        for part in scene.parts:
            mesh = part.mesh
            key = mesh.partition
            if not self.can_measure_between(key, key):
                continue
            if part.style != "points" and mesh.faces is not None and len(mesh.faces):
                if key not in self._indices:
                    self._indices[key] = FaceIndex(mesh)
            hit = part.hit(pos, *scene.shape, index=self._indices.get(key), radius=radius)
            if hit and -1. <= hit["depth"] <= 1.:
                hit.update(ticket=self._ticket, generation=self._feed.generation)
                hits.append(hit)
        return min(hits, key=lambda v: v["depth"], default=None)

    def accept_pick(self, hit):
        """提交当前来源和相机的命中。迟到、过期或隐藏的结果不进入信号。"""
        if not hit or hit["ticket"] != self._ticket or hit["generation"] != self._feed.generation:
            return False
        k = hit["partition"]
        if (k not in self._feed.display or hit["ref"] != self._need(k).mesh.ref
                or not self.can_measure_between(k, k) or not self._visible[k] or not self._alpha[k]):
            return False
        self._picked = dict(hit)
        self._active_key = k
        self._refresh()
        self.surface_picked.emit(dict(hit))
        return True

    def _schedule(self):
        deadlines = [v.deadline for v in self._feed.parts.values() if v.deadline is not None]
        if deadlines:
            delay = (min(deadlines)-monotonic_ns()+999_999)//1_000_000
            self._deadline.start(max(1, min(2_000_000_000, delay)))
        else:
            self._deadline.stop()

    def _expired(self):
        for k in self._feed.expire():
            self._notify(k, "snapshot")
        self._schedule()

    def _notify(self, k, reason):
        if reason in ("updated", "pose", "follow", "source"):
            if self._feed.frozen is None and k is not None:
                self._bounds[k] = corners(self._need(k).mesh)
                if reason == "updated":
                    self._images.pop(k, None)
                    self._indices.pop(k, None)
            elif reason == "follow":
                self._bounds.clear()
                self._indices.clear()
                self._fit()
        self._ticket += 1
        self._picked = None
        self._scene = None
        self._schedule()
        self._refresh()
        state = dict(partition=k, reason=reason, states=self.partition_states())
        self._preparation.request()
        self.partition_changed.emit(state)
        if reason == "snapshot":
            self.snapshot_requested.emit(state)

    def apply_patch(self, patch, *, ready=True, pose=None, ttl_ms=None):
        """在界面线程验证不可变差分。边界未就绪时保留旧显示并暂停对应量测。"""
        reason = self._feed.patch(patch, ready=ready, pose=pose, ttl_ms=ttl_ms)
        if reason != "stale":
            self._notify(patch.mesh.partition, reason)
        return reason

    def commit_patch(self, key, reference):
        """宿主核实边界后按完整目标引用提交待替换分区。"""
        reason = self._feed.commit(key, reference)
        if reason != "stale":
            self._notify(key, reason)
        return reason

    def replace_partition(self, mesh, *, pose=None, ttl_ms=None):
        """同源补快照。换来源、单位或坐标空间时应改用 set_document。"""
        if self._feed.snapshot(mesh, pose=pose, ttl_ms=ttl_ms):
            self._notify(mesh.partition, "updated")
            return True
        return False

    def invalidate_partition(self, key, *, reason="disconnected"):
        """宿主报告失联或无效，立即限制对应分区并请求新的完整快照。"""
        self._need(key)
        item = self._feed.parts[key]
        self._feed.parts[key] = item.invalid(str(reason), (item.pending or item.mesh).ref.revision)
        self._notify(key, "snapshot")

    def freeze(self):
        """冻结观看修订。接收和超时检查继续执行，已更新的分区不可用旧锚点。"""
        self._feed.freeze()
        self._notify(None, "freeze")

    def follow_latest(self):
        """直接转至最新提交版本，不回放积压的曲面。"""
        for k, item in self._feed.display.items():
            if item.mesh is not self._feed.parts[k].mesh:
                self._images.pop(k, None)
        self._feed.follow()
        self._notify(None, "follow")

    def add_layer(self, layer):
        """设置唯一可编辑的曲面测量层。"""
        from .surface_measure import SurfaceMeasureLayer
        if self._layer_tool is not None or not isinstance(layer, SurfaceMeasureLayer):
            raise ValueError("layer")
        layer._attach(self)
        self._layer_tool = layer
        self._refresh()
        return layer

    def remove_layer(self, layer):
        """移除测量层并释放其订阅。"""
        if self._layer_tool is layer:
            layer._detach(self)
            self._layer_tool = None
            self._refresh()

    def _axis_clip(self, axis, position):
        normal = np.eye(3)[axis]
        self.set_clip((*normal, -self._center[axis]-(position*2-1)*self._extent),
                      guide_only=self._show_only)

    def _action(self, key):
        if key in ("solid", "points", "wire"):
            self.set_mode(key)
        elif key in ("pan", "rotate", "cut"):
            self._tool = key
            if key == "cut" and self._clip is None:
                self._axis_clip(0, .5)
            self._changed()
        elif key == "clip":
            if self._clip is not None:
                self.set_clip(None)
                self._tool = "rotate"
            else:
                self._axis_clip(0, .5)
        elif key == "guide":
            self.set_clip(self._clip, guide_only=not self._show_only)
        elif key == "axis":
            self._axis_clip((int(np.argmax(np.abs(self._clip[:3])))+1)%3, .5)
        elif key == "reset":
            self.reset_view()
        elif key == "freeze":
            self.follow_latest() if self._feed.frozen is not None else self.freeze()
        elif key == "panel":
            self._side = not self._side
            self._refresh()
        elif key == "tool":
            self._choice(key, [(k, self._text(k if k != "cut" else "meshCut"))
                              for k in ("rotate", "pan", "cut")], self._tool, self._action)
        elif key == "materials" and self._active_key is not None:
            self.set_materials_visible(self._active_key, self._active_key in self._plain)
        elif key.startswith("visible."):
            k = key[8:]
            self.set_visible(k, not self._visible[k])
        elif key.startswith("select."):
            self.select_partition(key[7:])
        elif key in self._tracks:
            self._increment(key, 1.)

    def _increment(self, key, delta):
        if key == "plane":
            self._axis_clip(self._axis(), np.clip(self._fraction()+delta*.01, 0., 1.))
        elif key.startswith("alpha."):
            self.set_opacity(key[6:], np.clip(self._alpha[key[6:]]+delta*.05, 0., 1.))

    def _slide(self, key, point):
        if key not in self._tracks:
            return
        r = self._tracks[key]
        t = float(np.clip((point.x()-r.x())/r.width(), 0., 1.))
        if key == "plane":
            self._axis_clip(self._axis(), t)
        else:
            self.set_opacity(key[6:], t)

    def _cancel_drag(self):
        drag, self._drag = self._drag, None
        if drag == ("measure",) and self._has_layer() and self._layer_tool._drag:
            self._layer_tool.cancel()

    def mousePressEvent(self, event):
        if self._drag:
            event.accept()
            return
        pt = event.position()
        self.setFocus(Qt.MouseFocusReason)
        if event.button() == Qt.LeftButton:
            for key, rect in self._tracks.items():
                if rect.contains(pt):
                    self._begin_tool(event, "track", key)
                    self._focus = key
                    self._slide(key, pt)
                    return
        if self._hit(pt) or not self._region().contains(pt) or not self._feed.display:
            return super().mousePressEvent(event)
        if event.button() == Qt.LeftButton and self._has_layer() and self._layer_tool._press(pt):
            self._begin_tool(event, "measure")
            return
        tool = "pan" if event.button() == Qt.RightButton else navigation_tool(event, self._tool)
        if tool in ("rotate", "pan"):
            self._drag = CameraDrag(event, tool, self._region())
            self._focus = None
        elif tool == "cut":
            self._begin_tool(event, tool, pt, self._fraction())
        else:
            return super().mousePressEvent(event)
        event.accept()

    def mouseMoveEvent(self, event):
        if not self._drag:
            return super().mouseMoveEvent(event)
        pt = event.position()
        if isinstance(self._drag, CameraDrag):
            self._drag.update(pt, self.set_camera, self._angles, self._pan)
            event.accept()
            return
        self._tool_point = pt
        if self._drag[0] == "track":
            self._slide(self._drag[1], pt)
            return
        if self._drag[0] == "measure":
            if self._has_layer():
                self._layer_tool._move(pt)
            return
        self._move_clip(self._drag, pt)

    def _move_clip(self, drag, pt):
        _, start, clip = drag
        dx = pt.x()-start.x()
        self._axis_clip(self._axis(), np.clip(clip+dx/max(1., self._region().width()), 0., 1.))

    def mouseReleaseEvent(self, event):
        if not self._drag:
            return super().mouseReleaseEvent(event)
        if isinstance(self._drag, CameraDrag):
            if event.button() == self._drag.button:
                drag, self._drag = self._drag, None
                if drag.finish(event, self.set_camera, self._angles, self._pan):
                    self.accept_pick(self.pick(event.position()))
            event.accept()
            return
        drag, self._drag = self._drag, None
        pt = event.position()
        if drag[0] == "measure" and self._has_layer():
            self._layer_tool._release(pt)
        elif drag[0] == "cut":
            if self._tool_point == drag[1] and (pt-drag[1]).manhattanLength() < 4.:
                self.accept_pick(self.pick(pt))
            elif pt != self._tool_point:
                self._move_clip(drag, pt)
        elif drag[0] == "track" and pt != self._tool_point:
            self._slide(drag[1], pt)
        event.accept()

    def wheelEvent(self, event):
        if not self._region().contains(event.position()):
            step = event.angleDelta().y()/120.
            self._scroll = int(np.clip(self._scroll-round(step), 0, max(0, len(self._feed.parts)-1)))
            self._refresh()
        else:
            return wheel_zoom(event, self.set_camera, self._region(), self._zoom, self._pan,
                              minimum=.02, maximum=128.)
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if self._has_layer() and self._layer_tool._key(event):
            return
        if key in (Qt.Key_Plus, Qt.Key_Equal, Qt.Key_Minus):
            self.set_camera(zoom=np.clip(self._zoom*(1./1.12 if key == Qt.Key_Minus else 1.12), .02, 128.))
        elif key == Qt.Key_0:
            self.reset_view()
        elif key == Qt.Key_Space:
            self._action("freeze")
        elif key == Qt.Key_Escape:
            self._drag = None
            self._side = False
            self._tool = "rotate"
            self.set_clip(None)
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            delta = 1 if key in (Qt.Key_Right, Qt.Key_Down) else -1
            if self._focus in self._tracks:
                self._increment(self._focus, delta)
            else:
                horizontal = key in (Qt.Key_Left, Qt.Key_Right)
                self.set_camera(angles=orbit(self._angles, delta if horizontal else 0,
                                             0 if horizontal else delta, np.deg2rad(5.)))
        else:
            super().keyPressEvent(event)

    def on_ui_activated(self):
        super().on_ui_activated()
        self._preparation.request()

    def on_ui_deactivated(self):
        self._preparation.cancel()
        self._cancel_drag()
        super().on_ui_deactivated()
