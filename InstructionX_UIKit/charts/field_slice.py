# -*- coding: utf-8 -*-
"""可拖动、可直接设置路径的场剖面。两张图按同一数据版本提交。"""

from collections.abc import Mapping

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..theme import T
from . import frames
from .core import ChartWidget
from .field_data import Field
from .primitives import ink, path_of
from .series_field import _axes


class _SliceChart(ChartWidget):
    def __init__(self, host):
        super().__init__(host)
        self._profile = host
        self._drag = None

    def _section_overlay(self, layer, geom):
        pts = [layer._coord.map_point(*p) for p in self._profile._path]
        if len(pts) < 2:
            return
        light, dark = ink(T("color.bg.elevated")), ink(T("color.text.primary"))
        geom.line(pts, light, 4.)
        geom.polyline(pts, {"type": "dashed", "width": 2.}, dark)
        for point in pts:
            geom.dot(point, 5., light, dark, 2.)
        if self._profile._marker is not None:
            geom.dot(layer._coord.map_point(*self._profile._marker), 5., ink(T("color.primary")), light, 2.)

    def _point(self, event):
        self._layout_all()
        coord = self.primary_coord()
        if not coord:
            return None
        return np.asarray(_axes(coord, event.position()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._profile._field is not None:
            from PySide6.QtGui import QPainterPathStroker
            point = self._point(event)
            if point is not None:
                pos = event.position()
                path = self._profile._path
                pts = [self.primary_coord().map_point(*p) for p in path]
                handle = next((i for i, p in enumerate(pts) if (p-pos).manhattanLength() < 14), None)
                stroke = QPainterPathStroker()
                stroke.setWidth(16)
                if handle is not None or stroke.createStroke(path_of(pts)).contains(pos):
                    self._drag = point, handle, path.copy()
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            start, index, original = self._drag
            target = self._point(event)
            if target is not None:
                path = original.copy()
                limits = np.asarray(self._profile._field.bounds())
                if index is None:
                    delta = np.clip(target-start, limits[0]-path.min(axis=0), limits[1]-path.max(axis=0))
                    path += delta
                else:
                    path[index] = np.clip(target, *limits)
                self._profile.set_path(path)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag is not None and event.button() == Qt.LeftButton:
            self.mouseMoveEvent(event)
            self._drag = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def on_ui_deactivated(self):
        self._drag = None
        super().on_ui_deactivated()


class FieldSliceWidget(QWidget):
    """上图显示标量场，下图横轴为路径累计距离。端点与中间转角均可拖动。"""

    section_changed = Signal(object)
    probe_changed = Signal(object)

    def __init__(self, parent=None, *, name="", distance_unit="", color_scale=None, line_style=None):
        super().__init__(parent)
        self._path = np.empty((0, 2))
        self._field = self._marker = self._data = None
        self._revision = -1
        self._visible_revision = self._visible_generation = None
        self._step = None
        self._samples = None
        self.field_chart = _SliceChart(self)
        self.profile_chart = ChartWidget(self)
        layout = QVBoxLayout(self)
        layout.setSpacing(T("layout.card.gap"))
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.field_chart, 3)
        layout.addWidget(self.profile_chart, 2)
        base = dict(animation=False, chartStyle={"preset": "analysis"}, legend={"show": False},
                    tooltip={"trigger": "axis"})
        self.field_chart.set_option(dict(base, series=[dict(type="scalarField", name=name,
                                         colorScale=dict(color_scale or {}))]))
        self.profile_chart.set_option(dict(base, xAxis=dict(type="value", name=distance_unit, unit=distance_unit),
                                         series=[dict(type="line", name=name, showSymbol=False,
                                                      unit=(color_scale or {}).get("unit"),
                                                      lineStyle=dict(line_style or {}))]))
        self.profile_chart.cursor_changed.connect(self._cursor)

    def set_data(self, data, *, path=None, step=None, revision=None):
        """在一次 GUI 事件中验证并提交场和剖线；重复版本不影响当前可见结果。"""
        revision = self._revision+1 if revision is None else frames.ordinal(revision, "revision")
        if revision <= self._revision:
            return False
        data = frames.owned(data)
        f = Field.read(data)
        if path is None:
            path = self._path
            if not len(path):
                y = (f.y[0]+f.y[-1])*.5
                path = np.stack(f.world(f.x[[0, -1]], y), axis=1)
        if step is None:
            step = self._step or min(np.diff(f.x).min(), np.diff(f.y).min())
        samples = f.section(path, step)
        if not self.field_chart.set_series_data(0, data, revision=revision):
            return False
        self._revision, self._data, self._field = revision, data, f
        self._visible_revision, self._visible_generation = revision, self.field_chart._frames.generation
        self._commit(path, step, samples)
        return True

    def reset_data_source(self):
        """换源后可从第零帧继续。保留当前剖线位置和采样步长。"""
        self._revision = -1
        return self.field_chart.reset_data_source(), self.profile_chart.reset_data_source()

    def patch_data(self, patch, *, base_revision, revision):
        """只在剖线采样邻域受影响时重算曲线。坐标或方向变更会重算全线。"""
        base_revision = frames.ordinal(base_revision, "base_revision")
        revision = frames.ordinal(revision, "revision")
        state = self.field_chart._frames
        if self._field is None or 0 in state.retained:
            return state.reject("snapshot-required")
        if (base_revision != self._revision or revision <= self._revision
                or state.revisions.get(0) != base_revision):
            return state.reject("stale-revision")
        if not isinstance(patch, Mapping) or "blocks" not in patch:
            raise ValueError("剖面场修订需要 blocks")
        try:
            data = frames.revise(self._data, patch)
        except frames._IncompleteBlocks:
            return state.reject("incomplete-blocks")
        field = Field.read(data)
        affected = False
        xy = self._samples[1]
        u, v = field._map(*xy.T, field.direction.T)
        i, j = field.source(np.searchsorted(field.x, u).clip(1, len(field.x)-1),
                            np.searchsorted(field.y, v).clip(1, len(field.y)-1))
        for block in patch["blocks"]:
            if block.get("field", "values") not in ("values", "Z", "mask", "valid"):
                affected = True
                break
            top, left = block["start"]
            h, w = np.shape(block["values"])
            if np.any((i >= left-1) & (i <= left+w) & (j >= top-1) & (j <= top+h)):
                affected = True
                break
        if affected:
            return self.set_data(data, revision=revision)
        if not self.field_chart.set_series_data(0, data, revision=revision):
            return False
        self._revision, self._data, self._field = revision, data, field
        self._visible_revision, self._visible_generation = revision, state.generation
        self.section_changed.emit(self.section())
        return True

    def set_path(self, path, *, step=None):
        if self._field is None:
            return False
        step = self._step if step is None else step
        if step == self._step and np.array_equal(path, self._path):
            return True
        self._commit(path, step, self._field.section(path, step))
        return True

    def _commit(self, path, step, samples):
        self._samples = samples
        self._step, self._path = step, np.array(path, dtype=float, copy=True)
        self._marker = None
        distance, _, values = samples
        self.profile_chart.set_series_data(0, [[float(x), float(y) if np.isfinite(y) else None]
                                               for x, y in zip(distance, values)])
        self._invalidate()
        self.section_changed.emit(self.section())

    def _invalidate(self):
        self.field_chart.invalidate_layout()
        self.field_chart.invalidate_series_layer()
        self.field_chart.update()

    def _cursor(self, event):
        x = event["x"]
        self._marker = None
        if x is not None and self._samples is not None:
            dist, xy, _ = self._samples
            if dist[0] <= x <= dist[-1]:
                self._marker = [float(np.interp(x, dist, axis)) for axis in xy.T]
        self._invalidate()
        self.probe_changed.emit(None if self._marker is None else self._field.probe(*self._marker))

    def section(self):
        if self._samples is None:
            return None
        d, p, z = self._samples
        return frames.owned(dict(revision=self._visible_revision,
                                 sourceGeneration=self._visible_generation,
                                 distance=d, points=p, values=z, path=self._path,
                                 unit=self._field.unit))

    def on_ui_deactivated(self):
        for v in (self.field_chart, self.profile_chart):
            v.on_ui_deactivated()

    def on_ui_activated(self):
        for v in (self.field_chart, self.profile_chart):
            v.on_ui_activated()
