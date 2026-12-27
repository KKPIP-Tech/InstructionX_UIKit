# -*- coding: utf-8 -*-
"""空间视图。Qt 设备仅由内部表面持有，公共接口只接收独立快照。"""

from __future__ import annotations

from dataclasses import replace
from math import dist, isfinite
from time import monotonic_ns

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from .._instruments.drawing import disc, ink, label, pen
from .._viewport_activity import ViewportActivity
from ..i18n import tr, watch
from ..spatial.feedback import Feedback
from ..spatial import Camera, SceneDelta, SpatialScene, TransformTree
from ..spatial.model import _key
from ..spatial.twin import _transform_parts
from ..spatial.mesh import pick_parts
from ..spatial.guides import compass, legend, ruler
from ..spatial.gaussian import GaussianPolicy
from ..spatial.intent import Intents
from ..spatial.navigation import Navigation
from ..spatial.overlay import telemetry
from ..spatial.paging import Paging
from ..spatial.realtime import Realtime
from ..spatial.picking import Measurement, Selection, pick_clouds
from ..spatial.render import CloudDraw, extent, snapshot, software_image
from ..theme import ThemeManager


class SpatialView(Navigation, Realtime, Intents, Paging, Feedback, QWidget):
    """实验性原生空间视口。只读空态可直接嵌入，地图与相机分别修订。"""

    backend_changed = Signal(str)
    resync_requested = Signal(str)
    blocks_requested = Signal(object)
    blocks_cancelled = Signal(object)
    block_failed = Signal(str, str)
    camera_changed = Signal(object)
    scene_changed = Signal(int)
    frame_submitted = Signal(object)
    tool_changed = Signal(str)
    selection_changed = Signal(object)
    measurement_finished = Signal(object)
    playback_requested = Signal(str)
    source_state_changed = Signal(object)
    intent_changed = Signal(object)
    pose_requested = Signal(object)
    action_requested = Signal(object)
    event_received = Signal(object)
    frame_rejected = Signal(str)

    def __init__(self, parent=None, *, backend="auto"):
        super().__init__(parent)
        if backend not in {"rhi", "auto", "raster"}:
            raise ValueError("backend")
        self._backend = backend
        self._surface = None
        self._generation = self._version = self._camera_revision = 0
        self._failure = ""
        self._active = False
        self._activity = ViewportActivity(self)
        self._scene = SpatialScene()
        self._session = None
        self._fixed = "map"
        self._resync = False
        self._camera = Camera(max(1, self.width()), max(1, self.height()))
        self._follow_target = None
        self._depth_range = None
        self._diameter = 2.
        self._colors = self._height_range = None
        self._intensity_range = (0., 1.)
        self._color_mode = "height"
        self._hidden = {"ground", "axes", "scale", "legend"}
        self._ground = 0.
        self._custom_text = {}
        self._tool = "select"
        self._hint = ""
        self._plane_z = 0.
        self._selection = self._anchor = self._measurement = None
        self._init_navigation()
        self._gaussian_policy = GaussianPolicy()
        self._gaussian_stats = {}
        self._init_paging()
        self._init_intents()
        self._init_realtime()
        self._last_submit_ns = self._last_submission = None
        self._draws = self._parts = ()
        self._fixed_parts = {}
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        ThemeManager.instance().theme_changed.connect(self._refresh)
        self._setup_surface()
        self._init_feedback()
        watch(self)

    def _setup_surface(self):
        if self._backend == "raster" or QGuiApplication.platformName() in ("minimal", "minimalegl", "offscreen"):
            if self._backend == "rhi":
                self._failure = "platform"
            return
        try:
            from ..spatial.device import SpatialSurface
            surface = SpatialSurface(self)
        except (ImportError, OSError, RuntimeError) as error:
            self._failure = str(error)
            return
        self._surface = surface
        self._failure = ""
        surface.setAttribute(Qt.WA_TransparentForMouseEvents)
        surface.setAttribute(Qt.WA_OpaquePaintEvent)
        surface.setFocusPolicy(Qt.NoFocus)
        surface.setGeometry(self.rect())
        surface.failed.connect(self._fallback, Qt.QueuedConnection)
        surface.frameSubmitted.connect(self._submitted)
        surface.show()

    @property
    def backend(self):
        return "rhi" if self._surface is not None else "raster"

    @property
    def camera(self):
        return self._camera

    @property
    def scene(self):
        return self._scene

    def _unlink(self):
        self.revoke_intents()
        old, self._surface = self._surface, None
        self._last_submit_ns = self._last_submission = None
        if old is not None:
            old.hide()
            old.deleteLater()
        self._generation += 1
        self._device_changed()

    @Slot(str)
    def _fallback(self, reason):
        if self.sender() is self._surface and self._surface is not None:
            self._unlink()
            self._failure = reason
            self.backend_changed.emit(self.backend)
            self._update_feedback()
            self._refresh()

    def rebuild_surface(self):
        self._unlink()
        self._setup_surface()
        self.backend_changed.emit(self.backend)
        self._update_feedback()
        self._refresh()

    @Slot()
    def _available(self):
        if self._active and self._wakeup is not None and self.sender() is self._wakeup:
            self.drain_inbox()

    def _submitted(self):
        if self._surface is None or self.sender() is not self._surface or self._surface.painted is None:
            return
        record = self._surface.record
        if record is None or record["generation"] != self._generation:
            return
        self._last_submit_ns = monotonic_ns()
        self._last_submission = dict(record, submitted_ns=self._last_submit_ns)
        self._surface.check_gaussian_status()
        self._feedback_surface(self._gaussian_warning())
        self.frame_submitted.emit((self._surface.painted, self._last_submit_ns))

    def diagnostics(self):
        info = dict(backend=self.backend, generation=self._generation, failure=self._failure,
                    last_submission=self._last_submission.copy() if self._last_submission else None,
                    camera_revision=self._camera_revision, revision=self.scene.revision,
                    version=self._version, active=self._active, dpr=self.devicePixelRatioF(),
                    resync=self._resync, sync_reason=self._sync_reason, rejection=self._rejection_reason,
                    loop_revision=self._loop_revision, submitted_ns=self._last_submit_ns, scope=self.scene.scope,
                    parts=len(self._parts), missing_meshes=tuple(p.entity.entity_id for p in self._parts if p.missing),
                    points=sum(len(c.xyz) for c in self.scene.clouds),
                    invalid_points=sum(c.invalid_count for c in self.scene.clouds))
        info.update(pages=self._page_stats(), mode=self._policy.mode, quality=self._policy.quality, rejected=self._rejected,
                    intent=self.intent_state, read_only=self._read_only, authorized=self._grant is not None,
                    dynamic_ns=self.frame.stamp_ns if self.frame else None,
                    states=self.source_states(), history=len(self._history), segment=self._segment,
                    inbox=self._inbox.status() if self._inbox is not None else None)
        if self._surface is not None:
            info.update(self._surface.state.info())
            if self._surface.gaussians.readbacks:
                self._surface.gaussians._observe()
        gs = dict(self._gaussian_stats)
        count = sum(len(b.centers) for b in self.scene.gaussians)
        gs.update(N=count + (sum(b.count for b in self._index.blocks if b.kind == "gaussian" and
                                  not self._index.children[b.block_id]) if self._index is not None else 0),
                  R=count+sum(len(p.payload.centers) for p in self._pages.values()
                              if hasattr(p.payload, "centers")))
        info["gaussians"] = gs
        return info

    def set_texts(self, texts):
        self._custom_text = dict(texts or {})
        self._retranslate()

    def _text(self, key, **values):
        if key in self._custom_text:
            return self._custom_text[key].format(**values)
        return tr(self, "spatial."+key, **values)

    def set_config(self, *, fixed_frame=None, camera=None, read_only=None, point_size=None,
                   color_mode=None, colors=None, height_range=None, ground_z=None, intensity_range=None):
        """物理像素点径、三或五段色标。空序列恢复主题色、自动高度或归一化强度。"""
        fixed = self._fixed if fixed_frame is None else _key(fixed_frame)
        if fixed != self._fixed and self._session is not None:
            raise ValueError("fixed_frame")
        mode = self._color_mode if color_mode is None else color_mode
        size = self._diameter if point_size is None else float(point_size)
        if not 1 <= size <= 32 or mode not in ("height", "mono", "intensity", "rgb"):
            raise ValueError("points")
        gradient = self._colors if colors is None else tuple(QColor(c) for c in colors)
        if gradient and (len(gradient) not in (3, 5) or not all(c.isValid() for c in gradient)):
            raise ValueError("colors")
        z = self._height_range if height_range is None else tuple(map(float, height_range))
        if z and (len(z) != 2 or not all(map(isfinite, z)) or z[0] >= z[1]):
            raise ValueError("height_range")
        intensity = self._intensity_range if intensity_range is None else tuple(map(float, intensity_range))
        if intensity and (len(intensity) != 2 or not all(map(isfinite, intensity)) or intensity[0] >= intensity[1]):
            raise ValueError("intensity_range")
        if camera is not None and camera not in ("orbit", "top", "follow"):
            raise ValueError("camera")
        if ground_z is not None:
            if not isfinite(ground_z):
                raise ValueError("ground")
            self._ground = float(ground_z)
        if size != self._diameter:
            self._cancel_refinement()
            self._schedule_pages()
        self._diameter, self._color_mode = size, mode
        self._colors, self._height_range, self._fixed = gradient, z, fixed
        self._intensity_range = intensity or (0., 1.)
        if read_only is not None:
            self._read_only = bool(read_only)
            if self._read_only:
                self.revoke_intents()
        if camera is not None:
            self.set_camera(camera)
        self._refresh()

    def activate_session(self, source, session, *, epoch=0, clock_id="monotonic"):
        if type(epoch) is not int or epoch < 0:
            raise ValueError("epoch")
        scope = _key(source), _key(session), epoch, _key(clock_id)
        if self._session != scope:
            self.reset_stream()
            self._session = scope

    def reset_stream(self):
        self.revoke_intents()
        self._intent_state = type(self._intent_state)()
        self._reset_pages()
        self._last_submit_ns = self._last_submission = None
        self._gaussian_stats = {}
        self._session = None
        self._close_inbox()
        self._clear_dynamic()
        self._cancel_navigation()
        self.clear_selection()
        self._anchor = self._measurement = None
        self._hide_preview()
        self._follow_target = None
        self._camera = self.camera.with_pin(None).follow((0., 0., 0.))
        self._scene = SpatialScene(fixed_frame=self._fixed)
        self._draws = self._parts = ()
        self._fixed_parts = {}
        self._resync = False
        self._generation += 1
        self._sync_reason = self._rejection_reason = self._page_status = self._surface_warning = self._hint = ""
        self._loop_revision = None
        self._status_transition()
        self._update_feedback()
        self._refresh()

    def _prepare_scene(self, scene):
        if scene.fixed_frame != self._fixed:
            raise ValueError("fixed_frame")
        transforms = TransformTree(scene.transforms, root=scene.fixed_frame)
        # 只复用上一版的不可变原块。传感器坐标系仍逐次对齐，时间或 TF 改变时不能沿用旧投影。
        retained = {c.block: c for c in self._draws if c.block.frame_id == self._fixed}
        output = []
        for block in scene.clouds:
            if not block.deskewed:
                raise ValueError("deskew")
            if block in retained:
                output.append(retained[block])
                continue
            pose = transforms.matrix(block.frame_id, scene.stamp_ns)
            if len(block.xyz):
                output.append(CloudDraw.make(block, pose))
        # 无关节、跟踪或 TF 依赖的固定子树只能复用变换与包围盒。选点时间始终属于当前地图。
        fixed = None
        if (self._fixed_parts and scene.meshes == self.scene.meshes
                and scene.entities == self.scene.entities):
            fixed = {key: replace(part, stamp_ns=scene.stamp_ns) for key, part in self._fixed_parts.items()}
        parts = _transform_parts(scene, None, transforms, scene.stamp_ns, {}, {}, fixed)
        return tuple(output), parts

    def _same_cloud(self, hit, previous):
        if self._page_point(hit, self._pages):
            return True
        old = next((c for c in previous if c.block.block_id == hit.object_id), None)
        return any(c.same_geometry(old) for c in self._draws)

    def _carry_measurement(self, previous_draws, previous_parts, hold):
        """仅在同一固定坐标系下沿用未变的几何。对外已返回的测量仍是不可变快照。"""
        def endpoint(hit):
            if hit.dynamic:
                return hit if hold else None
            if hit.snap == "point" and not self._same_cloud(hit, previous_draws):
                return None
            stamp = self.scene.stamp_ns
            if hit.snap == "triangle":
                if not self._same_surface(hit, previous_parts, self._parts):
                    return None
                stamp = next(p.stamp_ns for p in self._parts if p.entity.entity_id == hit.object_id)
            return replace(hit, revision=self.scene.revision, stamp_ns=stamp)

        if self._anchor is not None:
            self._anchor = endpoint(self._anchor)
        if self._measurement is not None:
            start, end = (endpoint(s) for s in self._endpoints())
            self._measurement = Measurement(start, end) if start and end else None

    def set_scene(self, scene):
        self._install_scene(scene, loop_closure=False, replace_all=True)

    def _install_scene(self, scene, *, loop_closure, replace_all=False):
        self._check_thread()
        if not isinstance(scene, SpatialScene):
            raise TypeError("scene")
        if self._session is not None and scene.scope != self._session:
            raise ValueError("scope")
        if scene.revision < self.scene.revision or scene.stamp_ns < self.scene.stamp_ns:
            raise ValueError("revision")
        draws, parts = self._prepare_scene(scene)
        previous, previous_draws, previous_parts = self.scene, self._draws, self._parts
        if self._index is not None and (scene.scope != previous.scope or
                any(b.block_id in self._index.by_id for b in (*scene.clouds, *scene.gaussians))):
            raise ValueError("index")
        # 同修订的点云或外观替换不应把正在运动的关节树回退到静态位置。
        compatible = (scene.revision == previous.revision and scene.entities == previous.entities
                      and scene.meshes == previous.meshes and scene.transforms == previous.transforms)
        hold = self._frame is not None and compatible and self._frame.stamp_ns >= scene.stamp_ns
        if not hold:
            self._parts = parts
        # 共享静止根实例以及其静止子树。带独立姿态的帧不复用父级结果。
        self._fixed_parts = {}
        for part in parts:
            entity = part.entity
            if (not entity.tracked and not entity.frame_id and not entity.joint
                    and (not entity.parent or entity.parent in self._fixed_parts)):
                self._fixed_parts[entity.entity_id] = part
        self._scene, self._draws, self._session = scene, draws, scene.scope
        if previous.gaussians != scene.gaussians:
            self._gaussian_stats = {}
        if scene is not previous:
            # 普通增量可高频到达，不能令提示只闪一帧。完整快照和回环才切断旧拾取上下文。
            if replace_all or loop_closure or self._resync:
                self._hint = ""
            if self._frame is not None and not hold:
                self._clear_dynamic(reset_history=False)
            self._hide_preview()
            if loop_closure or self._resync:
                self._anchor = self._measurement = None
            elif self._anchor is not None or self._measurement is not None:
                self._carry_measurement(previous_draws, previous_parts, hold)
            hit = self.selection
            if hit is not None:
                if hit.snap in ("object", "triangle"):
                    same = compatible and any(p.entity.entity_id == hit.object_id for p in self._parts)
                elif hit.dynamic:
                    same = hold
                else:
                    same = self._same_cloud(hit, previous_draws)
                if not same:
                    self.clear_selection()
                elif hit.snap in ("object", "triangle"):
                    self._update_part_selection(self._parts)
                    if self.selection is not None and self.selection != hit:
                        self.selection_changed.emit(self.selection)
                elif not hit.dynamic and (hit.revision != scene.revision or hit.stamp_ns != scene.stamp_ns):
                    self._selection = replace(hit, revision=scene.revision, stamp_ns=scene.stamp_ns)
                    self.selection_changed.emit(self._selection)
        self._resync = False
        self._sync_reason = self._rejection_reason = ""
        self._loop_revision = scene.revision if loop_closure else None
        if loop_closure:
            self._segment += 1
        self._guard_intent()
        if self._follow_target is not None:
            self._track_camera()
        self._cancel_refinement()
        self._schedule_pages()
        self._refresh()
        self._status_transition()
        self._update_feedback()
        self.scene_changed.emit(scene.revision)

    def apply_delta(self, delta):
        if not isinstance(delta, SceneDelta):
            raise TypeError("delta")
        if self._resync:
            return False
        try:
            self._install_scene(delta.apply(self.scene), loop_closure=delta.loop_closure)
        except ValueError as error:
            self._require_resync(str(error))
            return False
        return True

    def set_layer_visible(self, layer, visible):
        key = _key(layer)
        if self.layer_visible(key) != bool(visible):
            (self._hidden.discard if visible else self._hidden.add)(key)
            self._hide_preview()
            if self._hint == "precise" and key not in ("axes", "scale", "legend", "ground", "labels"):
                self._hint = ""
            if not visible:
                def affected(hit):
                    return hit is not None and (hit.layer == key or key == "scan" and hit.dynamic)
                if affected(self.selection):
                    self.clear_selection()
                if any(affected(s) for s in self._endpoints()):
                    self._anchor = self._measurement = None
            self._cancel_refinement()
            self._update_feedback()
            self._schedule_pages()
            self._refresh()

    def layer_visible(self, layer):
        return layer not in self._hidden

    def set_depth_range(self, limits=None):
        """按相机中心沿观察者方向的有符号米数裁剪可见深度。None 恢复全场景。"""
        self._check_thread()
        pair = None
        if limits is not None:
            lo, hi = map(float, limits)
            if not all(map(isfinite, (lo, hi, hi-lo))) or hi-lo < 1.e-9:
                raise ValueError("depth_range")
            pair = lo, hi
        if self._depth_range != pair:
            self._hide_preview()
            self._depth_range = pair
            if self._hint in ("clipped", "precise"):
                self._hint = ""
            self._cancel_refinement()
            self._schedule_pages()
            self._anchor = self._measurement = None
            if self.selection and pair:
                z = self.camera.depth(self.selection.point)-self.camera.depth(self.camera.center)
                if not pair[0] <= z <= pair[1]:
                    self.clear_selection()
            self._update_feedback()
            self._refresh()

    @property
    def depth_range(self):
        return self._depth_range

    def set_gaussian_policy(self, policy):
        """设置透明合成阈值和容量。所有阈值变更都触发完整重绘。"""
        self._check_thread()
        if not isinstance(policy, GaussianPolicy):
            raise TypeError("policy")
        if self._gaussian_policy != policy:
            self._gaussian_policy = policy
            self._gaussian_stats = {}
            self._schedule_pages()
            self._refresh()

    @property
    def gaussian_policy(self):
        return self._gaussian_policy

    def _draw_gaussians(self):
        items = tuple(g for g in self.scene.gaussians if self.layer_visible(g.layer))
        return items + tuple(self._pages[k].payload for k in self._plan.display if k in self._pages
                             and hasattr(self._pages[k].payload, "centers")
                             and self.layer_visible(self._pages[k].payload.layer))

    def _draw_parts(self):
        return tuple(part for part in self._parts if self.layer_visible(part.entity.layer))

    def _draw_clouds(self):
        items = tuple(item for item in self._draws if self.layer_visible(item.block.layer))
        if self._scans and self.layer_visible("scan") and self._states["scan"].current:
            items += tuple(item for item in self._scans if self.layer_visible(item.block.layer))
        return items + self._indexed_clouds()

    def _bounds(self):
        bounds = extent(self._draw_clouds() + self._draw_parts() + self._draw_gaussians())
        pages = self._index.bounds(self._hidden) if self._index is not None else None
        if pages is None:
            return bounds
        if bounds is None:
            return pages
        return (tuple(map(min, bounds[0], pages[0])), tuple(map(max, bounds[1], pages[1])))

    def fit_scene(self):
        bounds = self._bounds()
        if bounds is None:
            return False
        self.set_camera(self.camera.fitted(*bounds))
        return True

    @property
    def follow_target(self):
        """跟随的实体 ID。None 使用当前帧的整体位姿。"""
        return self._follow_target

    def _follow_position(self):
        if self._follow_target is not None:
            part = next((p for p in self._parts if p.entity.entity_id == self._follow_target), None)
            if part is None:
                return None
            state = self._states.get(part.channel)
            if part.channel and not (state and state.current and state.sample_ns == part.stamp_ns):
                return None
            return tuple(map(float, part.transform[:3, 3]))
        return self.pose.translation if self._pose_current() else None

    def _pose_current(self):
        state = self._states.get("pose")
        return self.pose is not None and state is not None and state.current

    def set_follow_target(self, object_id=None):
        """按稳定 ID 选择要跟随的部件，不改变观察模式。未知 ID 拒绝替换当前目标。"""
        self._check_thread()
        if object_id is not None:
            _key(object_id)
        if object_id is not None and not any(e.entity_id == object_id for e in self.scene.entities):
            return False
        if self._follow_target == object_id:
            return True
        self._follow_target = object_id
        self._track_camera()
        self._status_transition()
        self._refresh()
        return True

    def _track_camera(self):
        position = self._follow_position()
        if position is not None:
            cam = self.camera.follow(position)
            if self.camera.camera == 2:
                self.set_camera(cam)
            else:
                self._camera = cam

    def set_camera(self, camera):
        if isinstance(camera, str):
            if camera not in ("orbit", "top", "follow"):
                raise ValueError("camera")
            camera = self.camera.view(("orbit", "top", "follow").index(camera))
            bounds = self._bounds() if camera.camera != 2 else None
            if bounds is not None:
                camera = camera.fitted(*bounds)
        if not isinstance(camera, Camera):
            raise TypeError("camera")
        current = camera.resized(self.width(), self.height())
        if current.camera == 2 and self._follow_target is not None:
            position = self._follow_position()
            current = current.follow(position if position is not None else (*self.camera.robot_xy, self.camera.robot_z))
        if current != self.camera:
            self._hide_preview()
            self._camera = current
            self._camera_revision += 1
            if self._hint == "clipped" or (self._hint == "parallel" and
                                           current.ground(0., 0., self._plane_z) is not None):
                self._hint = ""
                self._update_feedback()
            self._cancel_refinement()
            self._schedule_pages()
            self._refresh()
            self._status_transition()
            self.camera_changed.emit(current)

    def set_tool(self, tool, *, plane_z=0.):
        """选择、三维测距、固定高程测距或授权的目标预览。"""
        if tool not in ("select", "measure", "ground", "target") or not isfinite(plane_z):
            raise ValueError("tool")
        if tool == "target" and not self._guard_intent():
            return False
        if self._tool == "target" and tool != self._tool:
            self.cancel_draft()
        self._hide_preview()
        self._cancel_refinement()
        self._schedule_pages()
        self._tool = tool
        self._plane_z = float(plane_z)
        self._anchor = self._measurement = None
        self._hint = ""
        self._update_feedback()
        self.tool_changed.emit(tool)
        self._refresh()
        return True

    def _cancel_tool(self):
        if self.cancel_draft():
            return
        if self._anchor is not None or self._measurement is not None:
            self.set_tool(self._tool, plane_z=self._plane_z)
        elif self._tool != "select":
            self.set_tool("select")
        else:
            self.clear_selection()

    @property
    def selection(self):
        return self._selection

    @property
    def measurement(self):
        return self._measurement

    def clear_selection(self):
        self._cancel_refinement()
        self._schedule_pages()
        if self._selection is not None:
            self._selection = None
            self._update_feedback()
            self.selection_changed.emit(None)
            self._refresh()

    def select_object(self, object_id, *, focus=False):
        """为键盘或宿主树选择可见部件。对象中心是定位锚点，不用于表面测量。"""
        self._check_thread()
        part = next((p for p in self._draw_parts() if p.entity.entity_id == object_id), None)
        if part is None:
            return False
        point = tuple(float((lo+hi)*.5) for lo, hi in zip(*part.bounds))
        rev = part.mesh.revision if part.mesh is not None else 0
        if not self._depth_visible(point):
            return False
        self._cancel_refinement()
        self._schedule_pages()
        self._selection = Selection.at(self.scene, snapshot(self), part.entity.layer, object_id, rev, None,
                                       point, "object", approximate=True, stamp_ns=part.stamp_ns)
        self._update_feedback()
        self.selection_changed.emit(self._selection)
        if focus:
            self.focus_selection()
        self._refresh()
        return True

    def _depth_visible(self, point):
        if self.depth_range is None:
            return True
        z = self.camera.depth(point)-self.camera.depth(self.camera.center)
        return self.depth_range[0] <= z <= self.depth_range[1]

    def focus_selection(self):
        if self.selection is None:
            return False
        self.set_camera(replace(self.camera, camera=0, target=self.selection.point, pin=self.selection.point))
        return True

    def pick(self, x, y, *, radius=5.):
        """在视口局部逻辑坐标上查找可见原始点。"""
        if not all(map(isfinite, (x, y, radius))) or radius < 0:
            raise ValueError("position")
        if not (0 <= x < self.width() and 0 <= y < self.height()):
            return None
        frame = snapshot(self)
        dpr = self.devicePixelRatioF()
        cloud = pick_clouds(self.scene, frame, (x, y), radius, dpr)
        if cloud is not None and frame.parts:
            # 容差只用于空白处吸附。相邻样点不能盖住射线直接命中的表面，
            # 被网格遮住的点也不能从轮廓外侧选中。
            px, py = frame.camera.project(cloud.point)
            if max(abs(px-x), abs(py-y)) > frame.diameter/(2*dpr):
                direct = pick_parts(self.scene, frame, (x, y), None)
                if direct is not None:
                    return direct
                return cloud if pick_parts(self.scene, frame, (px, py), cloud) is cloud else None
        return pick_parts(self.scene, frame, (x, y), cloud)

    def _click(self, pos, middle):
        self._hide_preview()
        self._cancel_refinement()
        if middle:
            self._set_hit_hint("")
            hit = self.pick(*pos)
            self.set_camera(self.camera.with_pin(hit.point if hit else None))
            return
        if self._tool == "target":
            self._target_at(pos)
            return
        self._hint = ""
        if self._tool == "ground":
            p = self.camera.ground(*pos, self._plane_z)
            hit = (Selection.at(self.scene, snapshot(self), "ground", "", 0, None, p, "plane")
                   if p is not None else None)
            if hit is None:
                self._hint = "parallel"
            elif not self._depth_visible(p):
                self._hint = "clipped"
                hit = None
        else:
            hit = self.pick(*pos)
        if hit is not None and hit.approximate and hit.object_id in self._pages:
            self._refine = hit, pos, self._page_context(), self._tool
            self._hint = "partial"
            self._schedule_pages()
        self._accept_hit(hit)

    def _finish_refinement(self):
        coarse, pos, context, tool = self._refine
        if self._page_context() != context or self._tool != tool:
            self._cancel_refinement()
            return
        if coarse.object_id in self._plan.display or any(
                self._branch_contains(coarse.object_id, key) for key in self._plan.holes):
            return
        hit = self.pick(*pos)
        matches = self._page_point(hit, self._pages) and self._branch_contains(coarse.object_id, hit.object_id)
        if matches and hit.approximate:
            # 多级树会先给出中间父块，保持原始热区，直到叶块可用。
            return
        self._cancel_refinement()
        if matches:
            self._accept_hit(hit)
        else:
            self._hint = "precise"
            self._update_feedback()
            self._refresh()

    def _accept_hit(self, hit):
        if self._tool == "select":
            self._selection = hit
            self._schedule_pages()
            self.selection_changed.emit(hit)
        elif hit is None or hit.approximate:
            self._hint = self._hint or "precise"
        elif self._anchor is None:
            self._anchor, self._measurement = hit, None
        else:
            self._measurement = Measurement(self._anchor, hit)
            self._anchor = None
            self.measurement_finished.emit(self._measurement)
        self._update_feedback()
        self._refresh()

    def _gaussian_warning(self):
        if self._gaussian_stats.get("overflow") or self._gaussian_stats.get("invalid"):
            return "gsOverflow"
        return "gsUnavailable" if self._gaussian_stats.get("failure") else ""

    def _overlay(self, painter, frame):
        telemetry(self, painter, frame)
        if self.layer_visible("axes"):
            compass(self, painter, frame)
        if self.layer_visible("scale"):
            ruler(self, painter, frame)
        if self.layer_visible("legend") and self.layer_visible("cloud"):
            legend(self, painter, frame)
        if self._index is not None:
            status = self._text(self._page_status) if self._page_status else ""
            if self._pressure:
                note = self._text("adjusted", level=self._pressure)
                status = f"{status} · {note}" if status else note
            if status:
                box = QRectF(12, 48, min(420 if self._pressure else 270, max(0, self.width()-24)), 26)
                painter.fillRect(box, ink("bg.base", .92))
                label(painter, box, status, "text.primary", "sm")
        if frame.gaussians:
            status = self._gaussian_warning() or ("gsApproximate" if not frame.clouds
                                                   and not any(p.mesh is not None for p in frame.parts) else "")
            if status:
                box = QRectF(12, self.height()-38, min(322, max(0, self.width()-24)), 26)
                painter.fillRect(box, ink("bg.base", .92))
                label(painter, box, self._text(status), "text.primary", "sm")
        if (not self._draws and not self._frame and not self._parts and self._index is None
                and not self.scene.gaussians):
            label(painter, QRectF(self.rect()), self._text("empty"), "text.secondary")
        cam = frame.camera
        painter.setPen(pen("instrument.selected", 2))
        painter.setBrush(Qt.NoBrush)
        for position in (cam.pin, self.selection.point if self.selection else None,
                         self._anchor.point if self._anchor else None):
            if position is not None:
                painter.drawEllipse(disc(QPointF(*cam.project(position)), 6))
        start = end = None
        if (m := self._measurement) is not None:
            start, end = m.start.point, m.end.point
        elif self._anchor and self._hover_hit is not None:
            start, end = self._anchor.point, self._hover_hit
            painter.setPen(pen("instrument.draft", 2, dashed=True))
        if start is not None:
            a, b = (QPointF(*cam.project(point)) for point in (start, end))
            painter.drawLine(a, b)
            for pt in (a, b):
                painter.drawEllipse(disc(pt, 4))
            mid = (a+b)*.5
            box = QRectF(max(0., min(self.width()-110, mid.x()-55)),
                         max(0., min(self.height()-26, mid.y()-34)), 110, 26)
            painter.fillRect(box, ink("bg.base"))
            label(painter, box, self._text("distance", value=f"{dist(start, end):.2f}"), "instrument.selected")
        if self._hint and self._hint != self._page_status:
            label(painter, QRectF(0, 78, self.width(), 28), self._text(self._hint), "text.primary")
        if self._failure:
            box = QRectF(12, self.height()-78, max(0, min(self.width()-24, 380)), 26)
            painter.fillRect(box, ink("bg.base", .94))
            label(painter, box, self._text("fallback", reason=self._failure), "text.primary", "sm")

    def sizeHint(self):
        return QSize(960, 540)

    def minimumSizeHint(self):
        return QSize(240, 160)

    def _running(self):
        return self._active

    def _refresh(self):
        self._version += 1
        if self._active:
            if self._surface is not None:
                self._surface.request_frame()
            else:
                self.update()

    def on_ui_deactivated(self):
        self._active = False
        self._hide_pages()
        self.revoke_intents()
        self._timer.stop()
        self._hide_preview()
        self._cancel_navigation()

    def on_ui_activated(self):
        self._active = True
        self._schedule_pages()
        self.drain_inbox()
        self.refresh_sources()
        self._sync_timer()
        self._refresh()

    def _suspend(self):
        self.on_ui_deactivated()

    def _restore(self):
        self.on_ui_activated()

    def showEvent(self, event):
        super().showEvent(event)
        if self._activity.attach():
            self._restore()

    def hideEvent(self, event):
        activity = getattr(self, "_activity", None)
        if activity is not None and isValid(activity):
            activity.detach()
            self._suspend()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._surface is not None:
            self._surface.setGeometry(self.rect())
        self.set_camera(self.camera)
        self._refresh()

    def event(self, event):
        if hasattr(self, "_drag") and self._navigation_event(event):
            return True
        if event.type() == QEvent.DevicePixelRatioChange and hasattr(self, "_index"):
            self._cancel_refinement()
            self._update_feedback()
            self._schedule_pages()
            self._refresh()
        return super().event(event)

    def grab(self, *args):
        if args or self._surface is None:
            return super().grab(*args)
        image = self._surface.grabFramebuffer()
        image.setDevicePixelRatio(self.devicePixelRatioF())
        return QPixmap.fromImage(image)

    def paintEvent(self, event):
        if self._surface is not None:
            return
        frame = snapshot(self)
        dpr = self.devicePixelRatioF()
        self._gaussian_stats = {}
        image = software_image(frame, (round(self.width()*dpr), round(self.height()*dpr)), self._gaussian_stats)
        self._feedback_surface(self._gaussian_warning())
        image.setDevicePixelRatio(dpr)
        p = QPainter(self)
        try:
            p.drawImage(0, 0, image)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            self._overlay(p, frame)
        finally:
            p.end()
