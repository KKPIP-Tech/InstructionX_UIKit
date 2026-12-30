# -*- coding: utf-8 -*-
"""独立三维图表窗口，数据、相机和渲染设备分别管理版本。"""

import copy
from math import isfinite
import os

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QImage
from PySide6.QtWidgets import QWidget

from ...theme import T, ThemeManager
from .. import frames
from ..core import default_palette
from ..model import _deep_merge
from ..schema import validate_option_schema
from .camera import ChartCamera, Gesture, Pose, Projection
from .geometry import REGISTRY, build_object, union
from .grid import BoxGrid
from .navigator import ChartViewNavigator, handle_key
from .overlay import Overlay, annotations, reference, annotation_damage
from .picking import pick
from .hover import Hover


def _config(option):
    if not isinstance(option, dict):
        raise TypeError("option 需要映射")
    validate_option_schema(option)
    from ..readout import validate
    validate(option.get("tooltip"), "tooltip")
    grid = option.get("grid3D") or {}
    if not isinstance(grid, dict) or grid.get("up", "z") != "z":
        raise ValueError("grid3D.up 需要 z")
    scale = np.asarray(grid.get("scale", (1, 1, 1)), dtype=float)
    if scale.shape != (3,) or not np.isfinite(scale).all() or (scale <= 0).any():
        raise ValueError("grid3D.scale 需要三个有限正数")
    if "labels" in grid and (not isinstance(grid["labels"],(tuple,list)) or
                             not all(isinstance(s,str) for s in grid["labels"])):
        raise ValueError("grid3D.labels 需要由轴名组成的列表")
    if "axisUnits" in grid and (not isinstance(grid["axisUnits"], (tuple, list))
                                or len(grid["axisUnits"]) != 3
                                or not all(isinstance(s, str) for s in grid["axisUnits"])):
        raise ValueError("grid3D.axisUnits 需要三个轴单位")
    if "showTicks" in grid and type(grid["showTicks"]) is not bool:
        raise ValueError("grid3D.showTicks 需要布尔值")
    if "bounds" in grid:
        bounds = np.asarray(grid["bounds"], dtype=float)
        if (bounds.shape != (2, 3) or not np.isfinite(bounds).all()
                or (bounds[1] <= bounds[0]).any()):
            raise ValueError("grid3D.bounds 两端不递增")
    nav = option.get("viewNavigator", {})
    if not isinstance(nav, dict) or nav.get("position", "topRight") not in (
            "topRight", "topLeft", "bottomLeft", "bottomRight"):
        raise ValueError("viewNavigator.position 无效")
    frames.ordinal(nav.get("size", 128), "viewNavigator.size", 1)
    if not isinstance(nav.get("labels", {}), dict):
        raise ValueError("viewNavigator.labels 需要映射")
    if not isinstance(option.get("series", []), list):
        raise ValueError("series 需要列表")
    for i, series in enumerate(option.get("series", ())):
        validate(series, f"series[{i}]")
    brush = option.get("brush3D",{})
    if not isinstance(brush,dict) or any(type(brush.get(k,False)) is not bool for k in ("enabled","through")):
        raise ValueError("brush3D.enabled 和 through 需要布尔值")
    cam = option.get("camera", {})
    sensitivity = cam.get("sensitivity", .4)
    if not isfinite(sensitivity) or sensitivity <= 0:
        raise ValueError("camera.sensitivity 需要有限正数")
    return Pose().changed(cam)


class Chart3DWidget(QWidget):
    """每个窗口一套相机、一个绘制目标，按系列名或序号接收多列数据。"""

    camera_changed = Signal(object)
    item_clicked = Signal(object)
    selection_changed = Signal(object)
    backend_changed = Signal(object)
    frame_submitted = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_AcceptTouchEvents)
        self.setMinimumSize(220, 180)
        self._option = {}
        self._frames = frames.FrameState()
        self._geometry_version = 0
        self._objects, self._candidate = [], None
        self._selected = self._gesture = self._grid = self._marquee = None
        self._brush_points = ()
        self._bounds = np.array([[-1.]*3, [1.]*3])
        self._ui_active = True
        self.camera = ChartCamera(self)
        self._surface = None
        self._fallback_reason = ""
        if (QGuiApplication.platformName() not in ("offscreen", "minimal")
                and os.environ.get("UIKIT_CHART3D_BACKEND") != "raster"):
            from .device import Surface
            self._surface = Surface(self)
            self._surface.failure.connect(self._fallback, Qt.QueuedConnection)
            self._surface.frameSubmitted.connect(self._submitted)
        else:
            self._fallback_reason = "software-reference"
        self._overlay = Overlay(self)
        self.tooltip = Hover(self)
        self.navigator = ChartViewNavigator(self, camera=self.camera)
        self.navigator.installEventFilter(self)
        self.camera.changed.connect(self._camera_change)
        ThemeManager.instance().theme_changed.connect(self._theme)
        self._layout_children()

    def _fallback(self, reason):
        self._fallback_reason = str(reason)
        if self._surface is not None:
            self._surface.hide()
            self._surface.deleteLater()
            self._surface = None
        self.backend_changed.emit(self.capabilities())
        self._request()

    def _submitted(self):
        if self._surface is not None:
            self.frame_submitted.emit(dict(self._surface.stats))

    def capabilities(self):
        info = self._surface.stats if self._surface is not None else {}
        return dict(series=tuple(sorted(REGISTRY)), backend=info.get("backend", "software-reference"),
                    deviceActive=bool(info.get("frames") and self.isVisible()),
                    fallbackReason=self._fallback_reason, projections=("orthographic", "perspective"),
                    schemaVersions=(1,), options=("set_series_data", "append_series_data", "patch_series_data",
                                                 "submit_frame", "patch_frame", "update_series", "data_channel",
                                                 "export_image", "save_png", "export_data", "create_data_table",
                                                 "points_in_rect","path_sample"))

    def diagnostics(self):
        result = dict(self._surface.stats) if self._surface else {}
        result.update(data=self.data_status(), camera=self.camera.snapshot(),
                      cameraRevision=self.camera.revision, geometryRevision=self._geometry_version,
                      capabilities=self.capabilities(),
                      volume=[o.meta["rays"].parameters() for o in self._visible() if "rays" in o.meta])
        return result

    def option(self):
        return copy.deepcopy(self._option)

    def _volume_patch(self, index, data, blocks):
        from .volume_cache import stage
        return stage(self,index,data,blocks)

    def _volume_sequence(self, index, data, patches, revision):
        from .volume_cache import stage_sequence
        return stage_sequence(self,index,data,patches,revision)

    def _build(self, option, changes=None, *, style_only=False):
        objects = []
        prepared = getattr(changes, "prepared", {})
        volumes = {id(state["volume"].source):state["volume"] for state,_ in prepared.values()}
        blocks = getattr(changes, "blocks", {})
        for index, touched in blocks.items():
            previous = self._objects[index].meta.get("volume")
            if previous is not None and previous.source is self._option["series"][index].get("data"):
                from .volume_data import Volume
                raw = option["series"][index]["data"]
                current = volumes.get(id(raw))
                if current is None:
                    current = volumes[id(raw)] = Volume(raw, previous=previous, touched=touched)
                if index in changes.pools:
                    current._pool = changes.pools[index]
                    current._pool.seal(current)
        for obj in self._objects:
            if "volume" in obj.meta:
                volume = obj.meta["volume"]
                volumes[id(volume.source)] = volume
        palette = option.get("color") or default_palette()
        for index, item in enumerate(option.get("series", [])):
            if not isinstance(item, dict):
                raise ValueError(f"series[{index}] 需要配置映射")
            if changes is not None and index not in changes and not item.get("fieldRef"):
                objects.append(self._objects[index])
                continue
            source = item
            refs = set()
            while "fieldRef" in source:
                name = source["fieldRef"]
                if not name or name in refs or source.get("data") is not None:
                    raise ValueError("fieldRef 缺失或循环")
                refs.add(name)
                matches = [s for s in option["series"] if s.get("name") == name]
                if len(matches) != 1:
                    raise ValueError("fieldRef 目标不存在或重名")
                source = matches[0]
            previous = self._objects[index] if changes is not None and index < len(self._objects) else None
            raw = source.get("data")
            volume = None
            if item.get("type") in ("slice3D", "isosurface3D", "volume3D") and raw is not None:
                volume = volumes.get(id(raw))
            obj = build_object(index, item, palette, raw, previous=previous, volume=volume,
                               prepared=prepared.get(index))
            if "volume" in obj.meta:
                volumes[id(raw)] = obj.meta["volume"]
            if refs:
                obj.meta["sourceIndex"] = next(j for j, s in enumerate(option["series"]) if s is source)
            origin = obj.meta.get("sourceIndex",index)
            # 重连后仅调整外观仍在展示上一数据源。新快照到达后才切换读数和选区。
            replaced = not style_only and changes is not None and origin in changes
            obj.meta["generation"] = (self._frames.generation if replaced
                                      else self._frames.source_generation(origin))
            objects.append(obj)
        return objects

    def set_option(self, option):
        pose = _config(option)
        candidate = frames.owned(option)
        objects = self._build(candidate)
        self.cancel_gesture()
        self.tooltip.clear()
        self._frames.reset()
        for obj in objects:
            obj.meta["generation"] = self._frames.generation
        self._selected = None
        self._option = candidate
        self._install(objects)
        self.camera.set_camera({**(candidate.get("camera") or {}), "pivot": pose.pivot,
                                "yaw": pose.yaw, "tilt": pose.tilt,
                                "projection": pose.projection, "zoom": pose.zoom})
        self._configure()

    def update_option(self, option):
        if not isinstance(option, dict):
            raise TypeError("option 需要映射")
        validate_option_schema(option)
        candidate = {k: copy.deepcopy(v) if k != "series" else v for k, v in self._option.items()}
        _deep_merge(candidate, option)
        _config(candidate)
        objects = self._build(candidate) if any(k in option for k in ("series", "color", "grid3D")) else None
        if "series" in option:
            self._frames.reset()
            for obj in objects:
                obj.meta["generation"] = self._frames.generation
            self._selected = None
        self._option = candidate
        if objects is not None:
            self._install(objects)
        if "camera" in option:
            self.camera.set_camera(option["camera"])
        self._configure()

    def update_series(self, series, patch):
        if not isinstance(patch, dict):
            raise TypeError("patch 需要映射")
        index = frames._index(self, series)
        if index is None:
            return False
        target = self._option["series"][index]
        for key in ("name", "type", "coordinateSystem"):
            if key in patch and patch[key] != target.get(key):
                raise ValueError(f"series[{index}].{key} 需要全量更新")
        from ..readout import validate
        validate(patch, f"series[{index}]")
        item = {k: copy.deepcopy(v) for k, v in target.items() if k != "data"}
        _deep_merge(item, patch)
        if "data" in target and "data" not in patch:
            item["data"] = target["data"]
        options = list(self._option["series"])
        options[index] = item
        candidate = dict(self._option, series=options)
        objects = self._build(candidate, {index}, style_only="data" not in patch)
        if "data" in patch:
            self._frames.drop(index)
        self._option = candidate
        self._install(objects,changed={index} if "data" in patch else ())
        return True

    def _configure(self):
        self.tooltip.set_option(self._option.get("tooltip"))
        nav = self._option.get("viewNavigator", {})
        self.camera.sensitivity = self._option.get("camera", {}).get("sensitivity", .4)
        self.navigator.configure(size=nav.get("size", 128),
                                 show_projection=nav.get("showProjection", True),
                                 labels=nav.get("labels", {}))
        self.navigator.setVisible(nav.get("show", True))
        self._layout_children()
        self._request()

    def set_series_data(self, series, data, *, revision=None):
        """替换单个系列的完整快照。按渲染器序号或唯一名称定位。"""
        return frames.replace(self, series, data, revision)

    def append_series_data(self, series, rows, *, sequence, capacity=None):
        """向有容量上限的行窗口追加一个连续批次，拒绝重复或缺号。"""
        return frames.append(self, series, rows, sequence, capacity)

    def patch_series_data(self, series, patch, *, base_revision, revision):
        """以源版本为条件修订若干行、对象或网格块。"""
        return frames.patch_data(self, series, patch, base_revision, revision)

    def patch_frame(self, patches, *, base_revision, revision, sequence, timestamp_ns):
        """按同一帧号修订多个系列。基准版本可为统一整数或按名称给出的映射。"""
        return frames.patch_frame(self, patches, base_revision, revision, sequence, timestamp_ns)

    def submit_frame(self, frame, *, sequence, timestamp_ns):
        """同一时刻的系列快照整体通过或拒绝。时间戳使用同源单调纳秒。"""
        return frames.submit(self, frame, sequence, timestamp_ns)

    def data_status(self):
        """返回独立的已接收版本及拒绝原因，实际呈现需另行测量。"""
        return self._frames.snapshot()

    def export_data(self, scope="raw", *, series=None):
        """导出原始数据、索引、单位与相机版本。可见空间随遮挡变化，故只接受 raw。"""
        from .table import snapshot
        return snapshot(self, scope, series)

    def create_data_table(self, parent=None, *, scope="raw", series=None, headers=None):
        """为当前三维数据建立只读表格。按需读取单元格，调用 refresh() 取新版。"""
        from .table import SpatialTable
        return SpatialTable(self, parent, scope, series, headers)

    def reset_data_source(self):
        """切换至新序号域，保留上一幅完整画面。"""
        return self._frames.reconnect(obj.index for obj in self._objects if "sourceIndex" not in obj.meta)


    def data_channel(self, series=None, *, mode="snapshot", capacity=None, max_batches=32,
                     max_bytes=128 << 20, first_sequence=None, max_gap_ms=200, stale_ms=None):
        """在界面线程开通一路有界输入。生产线程只调用返回对象的 post。"""
        if any(obj.kind=="isosurface3D" for obj in self._objects):
            from .surface_channel import SurfaceChannel as DataChannel
        else:
            from ..channel import DataChannel
        return DataChannel(self, series=series, mode=mode, capacity=capacity,
                           max_batches=max_batches, max_bytes=max_bytes,
                           first_sequence=first_sequence, max_gap_ms=max_gap_ms,
                           stale_ms=stale_ms)

    def _frame_targets(self):
        return [(o.index, o.name) for o in self._objects]

    def _validate_batch(self, changes):
        series = list(self._option["series"])
        for index, (value, _) in changes.items():
            frames.validate_container(value, index)
            series[index] = dict(series[index], data=value)
        candidate = dict(self._option, series=series)
        objects = self._build(candidate, changes)
        for index in changes:
            old, new = self._objects[index].meta, objects[index].meta
            if (self._objects[index].kind == "streamline3D" and "fieldRevision" in old
                    and old.get("generation")==self._frames.generation
                    and new.get("fieldRevision",-1)<old["fieldRevision"]):
                raise ValueError(f"series[{index}] 拒绝过期流线")
        self._candidate = candidate, objects

    def _accept_batch(self, changes):
        self._option, objects = self._candidate
        self._candidate = None
        self._install(objects,changed=changes,frame=True)

    def _theme(self, *_):
        if self._surface is not None:
            self._surface.refresh_background()
        self._grid = None
        self._install(self._build(self._option))

    def _visible(self):
        return [o for o in self._objects if self._option["series"][o.index].get("visible", True)]

    def _install(self, objects, *, changed=(), frame=False):
        previous = self._objects
        can_reuse = (frame and not self._selected and not self._brush_points and self._marquee is None
                     and self._surface is not None)
        self._brush_points = ()
        self._objects = objects
        if self._selected:
            index = self._selected["seriesIndex"]
            obj = objects[index]
            if (not self._option["series"][index].get("visible",True)
                    or previous[index].meta.get("generation")!=obj.meta.get("generation")):
                self._selected = None
            elif obj.kind=="network3D":
                self._network_focus()
            elif (index in changed or obj.meta.get("sourceIndex") in changed
                  or (obj.kind=="scatter3D" and obj is not previous[index] and obj.meta.get("stableIds"))):
                from .picking import tracked_point
                self._selected = (tracked_point(obj,self._selected)
                                  if previous[index].meta.get("stableIds") else None)
        grid = self._option.get("grid3D", {})
        box = (np.asarray(grid["bounds"],float) if "bounds" in grid else
               union(o.bounds() for o in self._visible()))
        if box is None:
            box = np.array([[-1.]*3, [1.]*3])
        if not np.array_equal(box, self._bounds) or self._grid is None:
            can_reuse = False
            self._bounds = np.array(box, dtype=float)
            self._grid = BoxGrid(self._bounds)
        self._geometry_version += 1
        self._update_anchor()
        if self._selected:
            obj = objects[self._selected["seriesIndex"]]
            source = obj.meta.get("sourceIndex",obj.index)
            self._selected.update(revision=self._frames.version(source),unit=grid.get("unit",""),
                                  geometryRevision=self._geometry_version)
            self._project_selection()
        self._request(damage=annotation_damage(self,previous) if can_reuse else None)

    def _has_scale(self):
        return (self._option.get("colorScale", {}).get("show", True)
                and any(o.scale is not None for o in self._visible()))

    def projection(self):
        side = 88 if self._has_scale() else 18
        top = 34 if self._option.get("title") else 12
        rect = QRectF(16, top, max(8, self.width()-side-16), max(8, self.height()-top-28))
        return Projection(self.camera.pose, rect, self._bounds,
                          scale=self._option.get("grid3D", {}).get("scale", (1., 1., 1.)))

    def _draw_batches(self, *, resident=False):
        if self._grid and self._option.get("grid3D", {}).get("show", True):
            yield from self._grid.batches(self.projection(), resident)
        for obj in self._visible():
            for i, batch in enumerate(obj.batches):
                yield (obj.index, i), batch

    def _request(self, *, damage=None):
        self.tooltip.request()
        if damage is None:
            self._overlay.invalidate_axes()
        if not self._ui_active:
            return
        if self._surface is not None:
            if damage is not None:
                self._surface.refresh()
                if not damage.isEmpty():
                    self._overlay.update(damage)
                return
            self._surface.refresh_all()
        else:
            self.update()
        self._overlay.update()

    def _update_anchor(self):
        self.camera._anchor = None
        if self._selected:
            q = self.projection()
            self.camera._anchor = (np.asarray(self._selected["world"])-q.origin, q.scale, q.radius)

    def _project_selection(self):
        if self._selected:
            depth = self.projection().project(self._selected["world"])[2]
            self._selected.update(depth=float(depth),cameraRevision=self.camera.revision)

    def _camera_change(self, state):
        self._brush_points = ()
        self._marquee = None
        self._project_selection()
        self._request()
        self.camera_changed.emit(state)

    def _layout_children(self):
        if self._surface is not None:
            self._surface.setGeometry(self.rect())
        self._overlay.setGeometry(self.rect())
        nav = self.navigator
        pos = self._option.get("viewNavigator", {}).get("position", "topRight")
        s = nav.sizeHint().boundedTo(self.size()/2)
        s = s.expandedTo(nav.minimumSizeHint())
        nav.setGeometry(self.width()-s.width()-6 if pos.endswith("Right") else 6,
                        6 if pos.startswith("top") else self.height()-s.height()-6,
                        s.width(), s.height())

    def resizeEvent(self, event):
        self._brush_points = ()
        self._marquee = None
        super().resizeEvent(event)
        self._layout_children()
        self.tooltip.request()

    def _reference(self,painter):
        q = self.projection()
        rays = [o.meta["rays"] for o in self._visible() if "rays" in o.meta]
        if rays:
            from .volume_reference import reference_volume
            reference_volume(painter,q,self._draw_batches(),rays)
        else:
            reference(painter,q,self._draw_batches())

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor(T("color.bg.base")))
            if self._surface is None:
                p.setRenderHint(QPainter.Antialiasing)
                self._reference(p)
        finally:
            p.end()

    def on_ui_deactivated(self):
        self.tooltip.clear()
        self._ui_active = False
        self._frames.set_active(False)
        self.cancel_gesture()
        self.navigator.cancel()

    def on_ui_activated(self):
        self._ui_active = not self.window().isMinimized()
        self._frames.set_active(self._ui_active)
        self._request()

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.on_ui_deactivated()
        for channel in tuple(self._frames.channels):
            channel.close()
        super().closeEvent(event)

    def project(self, position):
        """物理坐标映射到窗口逻辑像素。"""
        return QPointF(*self.projection().project(position)[:2])

    def selected_item(self):
        """返回当前版本的选中项快照。稳定点标识可以跨帧跟踪，切换数据源后失效。"""
        return copy.deepcopy(self._selected)

    def item_at(self, pos):
        """按当前画面和数据版本拾取最近可见对象。"""
        hit = pick(self._visible(), self.projection(), QPointF(pos), self._frames.display_versions())
        if hit is not None:
            obj = self._objects[hit["seriesIndex"]]
            hit.update(sourceGeneration=self._frames.source_generation(obj.meta.get("sourceIndex",obj.index)),
                       cameraRevision=self.camera.revision, geometryRevision=self._geometry_version,
                       unit=self._option.get("grid3D", {}).get("unit", ""))
            if "axisUnits" in self._option.get("grid3D", {}):
                hit.setdefault("axisUnits", list(self._option["grid3D"]["axisUnits"]))
        return hit

    def points_in_rect(self, rect, *, through=False, series=None):
        """按逻辑像素矩形查询散点中心。默认只取可见点，through=True 可穿透实体。"""
        if type(through) is not bool:
            raise TypeError("through 需要布尔值")
        from .selection import points_in_rect
        return points_in_rect(self,rect,through,series)

    def volume_probe(self, position, *, series=0, method=None):
        """按物理坐标读取原始体。缺测和体外返回 None。"""
        index = frames._index(self, series)
        if index is None:
            return None
        obj = self._objects[index]
        volume = obj.meta.get("volume")
        if volume is None:
            return None
        hit = volume.probe(position, method or obj.meta.get("method", "linear"))
        if hit is not None:
            origin = obj.meta.get("sourceIndex", index)
            hit.update(revision=self._frames.version(origin), seriesIndex=index,
                       sourceGeneration=self._frames.source_generation(origin),
                       series=obj.name, sourceIndex=origin)
        return hit

    def volume_section(self, plane, *, shape, series=0):
        """从同一可见版本提取任意切面，附平面基向量和物理坐标。"""
        index = frames._index(self, series)
        if index is None:
            return None
        obj = self._objects[index]
        section = obj.meta.get("sections", {}).get(plane)
        if section is None:
            return None
        data = section.section(shape)
        origin = obj.meta.get("sourceIndex", index)
        data.update(revision=self._frames.version(origin), sourceGeneration=self._frames.source_generation(origin))
        return data

    def set_slice_cursor(self, position, *, series=0, world=False):
        """在索引或物理坐标上移动三张切面。移动平面不改变体版本。"""
        index = frames._index(self, series)
        if index is None or "sections" not in self._objects[index].meta:
            return False
        volume = self._objects[index].meta["volume"]
        cursor = volume.index(position) if world else position
        return self.update_series(series, {"cursor": np.asarray(cursor).tolist()})

    def spectrum(self, time, *, series=0):
        """按精确采集时刻取得频谱切片，不为缺帧生成推断值。"""
        index = frames._index(self, series)
        src = None if index is None else self._objects[index].meta.get("spectra")
        if src is None:
            return None
        f, t, values = src
        i = int(np.searchsorted(t, time))
        if i >= len(t) or t[i] != time:
            return None
        return dict(time=time, frequency=f.copy(), values=values[i].copy(),
                    sourceGeneration=self._frames.source_generation(index),revision=self._frames.version(index))

    def surface_section(self, path, *, step, series=0):
        """沿二维物理路径返回距离、采样位置和未夸张的实际高度。"""
        index = frames._index(self, series)
        f = None if index is None else self._objects[index].meta.get("field")
        if f is None:
            return None
        distance, points, values = f.section(path, step)
        return dict(distance=distance, points=points, values=values, unit=f.unit,
                    sourceGeneration=self._frames.source_generation(index),revision=self._frames.version(index))

    def path_sample(self, time, *, series=0):
        """查询时刻对应的原始位置。缺测或断流返回 None，尾迹长度不影响查询。"""
        from .trajectory import probe
        index = frames._index(self,series)
        if index is None:
            return None
        obj = self._objects[index]
        result = probe(obj,time)
        if result is not None:
            offset = self._frames.offset(index)
            result.update(seriesIndex=index,series=obj.name,revision=self._frames.version(index),
                          sourceGeneration=self._frames.source_generation(index),
                          sourceRows=[offset+r for r in result["rowRange"]])
        return result

    def path_length(self, series=0):
        """原始轨迹的物理长度，断点、显示倍率和投影不进入计算。"""
        index = frames._index(self, series)
        return None if index is None else self._objects[index].meta.get("length")

    def measure(self, first, second):
        """两点的物理距离，选中变形对象时优先使用未变形坐标。"""
        def position(item):
            if isinstance(item, dict):
                item = item.get("original", item["world"])
            a = np.asarray(item, dtype=float)
            if a.shape != (3,) or not np.isfinite(a).all():
                raise ValueError("测量需要三维物理坐标")
            return a
        return float(np.linalg.norm(position(first) - position(second)))

    def _begin(self, point, modifiers, pointer=None):
        self.tooltip.clear()
        if self._gesture is not None:
            return
        self.setFocus(Qt.MouseFocusReason)
        mode = ("pan" if modifiers & Qt.ShiftModifier else
                "zoom" if modifiers & (Qt.ControlModifier | Qt.MetaModifier) else "rotate")
        self._gesture = Gesture(self.camera.pose, point, mode, self.projection(), pointer,
                                anchor=self.camera._anchor)

    def cancel_gesture(self):
        if self._marquee is not None:
            self._marquee = None
            self._overlay.update()
        old, self._gesture = self._gesture, None
        if old:
            old.cancel(self.camera)

    def _network_focus(self):
        from .network import emphasize
        selected = self._selected or {}
        changed = False
        for obj in self._objects:
            if obj.kind!="network3D":
                continue
            if selected.get("seriesIndex")==obj.index:
                fields = emphasize(obj,selected.get("role"),selected.get("id"))
                if fields is None:
                    self._selected = None
                else:
                    selected.update(fields,revision=self._frames.version(obj.index),
                                    geometryRevision=self._geometry_version+1)
            else:
                emphasize(obj,None,None)
            changed = True
        return changed

    def _finish(self, point, select=True):
        gesture, self._gesture = self._gesture, None
        if gesture is None:
            return
        gesture.drag(self.camera, point)
        if gesture.dragged or not select:
            return
        self._brush_points = ()
        self._selected = self.item_at(point)
        if self._network_focus():
            self._geometry_version += 1
            if self._selected:
                self._selected["geometryRevision"] = self._geometry_version
                self._project_selection()
            self._request()
        self._update_anchor()
        self._overlay.update()
        if self._selected:
            self.item_clicked.emit(copy.deepcopy(self._selected))
        self.selection_changed.emit({"items": [copy.deepcopy(self._selected)] if self._selected else []})

    def eventFilter(self, watched, event):
        if watched is self.navigator and event.type() == QEvent.Enter:
            self.tooltip.clear()
        return super().eventFilter(watched, event)

    def leaveEvent(self, event):
        self.tooltip.clear()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self.tooltip.clear()
        if event.button() == Qt.RightButton:
            self.cancel_gesture()
        elif event.button() in (Qt.LeftButton, Qt.MiddleButton):
            brush = self._option.get("brush3D",{})
            if (event.button()==Qt.LeftButton and brush.get("enabled") and
                    event.modifiers()==Qt.AltModifier and self.projection().plot.contains(event.position())):
                from .selection import Marquee
                self.setFocus(Qt.MouseFocusReason)
                self._marquee = Marquee(event.position(), brush.get("through",False))
            elif not self._marquee:
                self._begin(event.position(), event.modifiers())
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._marquee is not None:
            self._marquee.move(event.position())
            self._overlay.update()
        elif self._gesture is not None:
            self._gesture.drag(self.camera, event.position())
        else:
            if not event.buttons():
                self.tooltip.move(event.position())
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._marquee is not None and event.button()==Qt.LeftButton:
            drag, self._marquee = self._marquee,None
            drag.move(event.position())
            items = self.points_in_rect(drag.rect(),through=drag.through) if drag.dragged else []
            q = self.projection()
            xyz = [item["world"] for item in items[:1024]]
            self._brush_points = tuple(QPointF(x,y) for x,y,_ in q.project(xyz)) if xyz else ()
            self._overlay.update()
            self.selection_changed.emit(dict(kind="brush3D",items=items,through=drag.through,
                                             cameraRevision=self.camera.revision,
                                             geometryRevision=self._geometry_version))
            return
        self._finish(event.position(), select=event.button() == Qt.LeftButton)

    def mouseDoubleClickEvent(self, event):
        hit = self.item_at(event.position())
        if hit:
            self.camera.set_camera({"pivot": np.asarray(hit["world"])-self.projection().origin})

    def wheelEvent(self, event):
        if not self.projection().plot.contains(event.position()):
            event.ignore()
            return
        delta = event.pixelDelta().y()
        steps = delta/(18 if event.modifiers() & Qt.ControlModifier else 100) if delta else (
            event.angleDelta().y() / 120)
        if not steps:
            event.ignore()
            return
        q = self.projection()
        point = event.position()
        pose = self.camera.pose
        zoom = max(.25, min(8., pose.zoom * 1.2**max(-3., min(3., steps))))
        if zoom != pose.zoom:
            hit = self.item_at(point) if q.p else None
            pivot = q.zoom_anchor(point, zoom, hit["depth"] if hit else 0.)
            self.camera.set_camera({"zoom": zoom, "pivot": pivot})
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if not self._marquee and not self._gesture and self._brush_points:
                self._brush_points = ()
                self._overlay.update()
                self.selection_changed.emit(dict(kind="brush3D",items=[]))
            self.cancel_gesture()
        elif not handle_key(self.camera, event):
            super().keyPressEvent(event)

    def event(self, event):
        kind = event.type()
        if kind == QEvent.WindowDeactivate and hasattr(self, "tooltip"):
            self.tooltip.clear()
        if kind in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            for point in event.points():
                if kind == QEvent.TouchBegin:
                    self._begin(point.position(), event.modifiers(), point.id())
                elif self._gesture and point.id() == self._gesture.pointer:
                    if kind == QEvent.TouchUpdate:
                        self._gesture.drag(self.camera, point.position())
                    else:
                        self._finish(point.position())
            event.accept()
            return True
        if kind in (QEvent.TouchCancel, QEvent.WindowDeactivate, QEvent.FocusOut,
                    QEvent.UngrabMouse) and (getattr(self, "_gesture", None) or
                                             getattr(self, "_marquee", None)):
            self.cancel_gesture()
        return super().event(event)

    def export_image(self, *, include_navigator=False):
        """按当前 DPR 导出，元数据包含相机、数据版本与实际后端。"""
        import json
        if self._surface is not None and self.isVisible():
            image = self._surface.grabFramebuffer()
            if image.isNull():
                raise RuntimeError("无法读取当前三维画面")
            image.setDevicePixelRatio(self.devicePixelRatioF())
            backend = self._surface.stats["backend"]
        else:
            image = QImage(self.size()*self.devicePixelRatioF(), QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(self.devicePixelRatioF())
            image.fill(QColor(T("color.bg.base")))
            backend = "software-reference"
        p = QPainter(image)
        try:
            p.setRenderHint(QPainter.Antialiasing)
            if backend == "software-reference":
                self._reference(p)
            annotations(p, self)
            if include_navigator and not self.navigator.isHidden():
                p.drawPixmap(self.navigator.pos(), self.navigator.grab())
        finally:
            p.end()
        metadata = dict(
            backend=backend, camera=json.dumps(self.camera.snapshot()), cameraRevision=str(self.camera.revision),
            legend=json.dumps([o.meta["legend"] for o in self._visible() if "legend" in o.meta]),
            areaLegends=json.dumps([o.meta["areaLegend"] for o in self._visible() if "areaLegend" in o.meta]),
            colorScales=json.dumps([dict(series=o.name,unit=str(o.scale.unit),mode=o.scale.mode,
                                         domain=list(map(float,o.scale.domain)))
                                    for o in self._visible() if o.scale is not None]),
            volume=json.dumps([o.meta["rays"].parameters() for o in self._visible() if "rays" in o.meta]),
            dataRevisions=json.dumps(self._frames.display_versions()),
            retainedSources=json.dumps(self.data_status()["retainedSources"]),
            sourceGeneration=str(self._frames.display_generation()),
            unit=str(self._option.get("grid3D", {}).get("unit", "")),
        )
        for key, value in metadata.items():
            image.setText(key, value)
        return image

    def save_png(self, filename, *, include_navigator=False):
        return self.export_image(include_navigator=include_navigator).save(str(filename), "PNG")
