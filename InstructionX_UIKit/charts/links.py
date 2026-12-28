# -*- coding: utf-8 -*-
"""数据域联动状态。范围是闭区间，类目使用全量下标，来源只作透传。"""

from math import isfinite
from numbers import Integral, Real
from weakref import WeakSet

from PySide6.QtCore import QPointF, Qt, SIGNAL
from PySide6.QtGui import QColor, QPen

from ..theme import T
from .axes import GridCoord, nice_ticks
from .frames import owned


def _valid(value, categorical):
    return (not isinstance(value, bool) and isinstance(value, Integral if categorical else Real)
            and isfinite(value))


def _limits(coord):
    axis = coord.x_axis
    if axis.type == "category":
        if axis._all_categories:
            return 0, len(axis._all_categories) - 1
        start, end = coord._full_x_range
        return int(start), int(end) - 1
    return coord._full_x_range


def _window(coord):
    axis = coord.x_axis
    if axis.type == "category":
        first = axis.window_offset()
        return first, first + axis._band_count() - 1
    return axis.vmin, axis.vmax


def describe(view, r, info):
    data = owned(info)
    index = r._series_index
    row = data.get("dataIndex", data.get("index"))
    data.update(series=r.name, seriesIndex=index, dataIndex=row,
                revision=view._frames.revisions.get(index, r._stream_revision))
    if isinstance(row, Integral):
        data.setdefault("sourceIndex", int(row) + view._frames.offsets.get(index, 0))
        source = r.data_view()
        if 0 <= row < len(source):
            data.setdefault("rawValue", owned(source[row]))
    if view._option.get("chartStyle"):
        source = r.opt.get("sourceIndices")
        if (source is not None and "sourceIndex" not in info
                and isinstance(row, Integral) and 0 <= row < len(source)):
            data["sourceIndex"] = source[row]
        if r.opt.get("type") == "pie" and r.opt.get("progressFrame") and isinstance(r.opt.get("progress"), dict):
            data.update(owned(r.opt["progress"]))
            data["rawValue"] = data.get("value")
            data["percent"] = None if data.get("ratio") is None else data["ratio"]*100.
        if isinstance(data.get("rawValue"), dict):
            item = data["rawValue"]
            for key in ("percent", "rawValue", "difference", "denominator", "category"):
                if key in item:
                    data[key] = item[key]
    data.setdefault("rawValue", owned(data.get("value")))
    return data


def pick(view, pos):
    if view._option.get("chartStyle"):
        from .components import MarkPointComponent
        for component in reversed(view.components):
            if type(component) is MarkPointComponent and component._visible():
                hit = component.hit_test(pos)
                if hit:
                    return describe(view, component._renderer(), hit)
    for renderer in reversed(view._series):
        if not renderer.visible:
            continue
        info = renderer.hit_test(pos)
        if info:
            return describe(view, renderer, info)
    return None


class Links:
    def __init__(self):
        self._emitting = set()
        self.follow = WeakSet()
        self.reset()

    def reset(self):
        self.bounds = None
        self.cursor = None
        self.press = None
        self.notified = None
        self.pointer = False

    def emit(self, view, key, origin=None, **fields):
        if key in self._emitting:
            return
        self._emitting.add(key)
        try:
            getattr(view, key).emit(dict(origin=origin, **fields))
        finally:
            self._emitting.discard(key)

    def range(self, view, start, end, origin):
        coord = view.primary_coord()
        if not isinstance(coord, GridCoord) or "view_range_changed" in self._emitting:
            return False
        category = coord.x_axis.type == "category"
        if not (_valid(start, category) and _valid(end, category)) or start > end:
            return False
        lo, hi = _limits(coord)
        bounds = max(start, lo), min(end, hi)
        if bounds[0] > bounds[1] or (not category and bounds[0] == bounds[1]):
            return False
        old = _window(coord)
        self.bounds = bounds
        self.apply(view)
        if bounds != old:
            view.invalidate_layout()
            view.update()
            self.notify(view, origin)
        return True

    def apply(self, view):
        coord = view.primary_coord()
        if self.bounds is None or not isinstance(coord, GridCoord):
            return
        lo, hi = _limits(coord)
        axis = coord.x_axis
        start, end = self.bounds
        if axis.type == "category":
            start, end = max(int(start), lo), min(int(end), hi)
            if end < start:
                return
            if axis._all_categories:
                axis._set_category_window(start, end + 1)
            else:
                axis.vmin, axis.vmax = start, end + 1
        else:
            axis.vmin, axis.vmax = start, end
            _, _, axis._ticks = nice_ticks(start, end)
        if getattr(axis, "logarithmic", False):
            from math import log
            start,end,lo,hi = map(log, (start,end,lo,hi))
        span = hi - lo + (axis.type == "category")
        if span > 0:
            for comp in view._components:
                if getattr(comp, "option_key", "") == "dataZoom":
                    if hasattr(comp, "_targets") and not any(c.x_axis is axis for c in comp._targets()):
                        continue
                    comp.start = 100 * (start - lo) / span
                    comp.end = 100 * (end - lo + (axis.type == "category")) / span

    def notify(self, view, origin=None):
        coord = view.primary_coord()
        if not isinstance(coord, GridCoord):
            return
        window = _window(coord)
        if window == self.notified:
            return
        self.notified = window
        self.emit(view, "view_range_changed", origin, start=window[0], end=window[1],
                  category=coord.x_axis.type == "category")

    def move(self, view, x, origin):
        coord = view.primary_coord()
        if "cursor_changed" in self._emitting:
            return False
        if x is not None:
            if not isinstance(coord, GridCoord) or not _valid(x, coord.x_axis.type == "category"):
                return False
            lo, hi = _limits(coord)
            if not lo <= x <= hi:
                return False
        if x != self.cursor:
            self.cursor = x
            view.update()
            self.emit(view, "cursor_changed", origin, x=x)
        return True

    def track(self, view, pos):
        if not view.receivers(SIGNAL("cursor_changed(PyObject)")):
            return
        coord = view._coord_at(pos)
        if (pos is not None and isinstance(coord, GridCoord) and coord.plot.contains(pos)
                and coord.x_axis is view.primary_coord().x_axis):
            x = coord.invert_x(pos)
            if coord.x_axis.type == "category":
                x += coord.x_axis.window_offset()
            self.pointer = True
            self.move(view, x, None)
        elif self.pointer:
            self.pointer = False
            self.move(view, None, None)

    def marker(self, view):
        return next(self.markers(view), None)

    def markers(self, view):
        primary = view.primary_coord()
        if self.cursor is None or not isinstance(primary, GridCoord):
            return
        for coord in view._coords:
            if (not isinstance(coord, GridCoord) or getattr(coord, "_right_axis", False)
                    or coord.x_axis is not primary.x_axis):
                continue
            plot = coord.plot
            x = coord.x_axis.map(self.cursor, plot.left(), plot.right())
            if plot.left() <= x <= plot.right():
                yield (QPointF(x, plot.top()), QPointF(x, plot.bottom()), QColor(T("color.primary")))

    def draw(self, view, painter):
        for marker in self.markers(view):
            a, b, color = marker
            painter.save()
            painter.setPen(QPen(color, 1, Qt.DashLine))
            painter.drawLine(a, b)
            painter.restore()
