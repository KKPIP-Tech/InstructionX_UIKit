# -*- coding: utf-8 -*-
"""数据域联动状态。范围是闭区间，类目使用全量下标，来源只作透传。"""

from math import isfinite
from numbers import Integral, Real
from weakref import WeakSet, ref

from PySide6.QtCore import QObject, QPointF, QTimer, Qt, SIGNAL, Slot
from shiboken6 import isValid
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
    lo, hi = coord._full_x_range
    return (lo, hi) if lo <= hi else (hi, lo)


def _window(coord):
    axis = coord.x_axis
    if axis.type == "category":
        first = axis.window_offset()
        return first, first + axis._band_count() - 1
    return (axis.vmin, axis.vmax) if axis.vmin<=axis.vmax else (axis.vmax, axis.vmin)


def describe(view, r, info):
    data = owned(info)
    index = r._series_index
    row = data.get("dataIndex", data.get("index"))
    source = getattr(r, "_source_index", index)
    data.update(series=r.name, seriesIndex=index, dataIndex=row,
                sourceGeneration=view._frames.source_generation(source),
                revision=data.get("fieldRevision",view._frames.version(source, r._stream_revision)))
    if isinstance(row, Integral):
        offset = view._frames.offset(source)
        data.setdefault("sourceIndex", int(row) + offset)
        if data["sourceIndex"] is None and "sourceIndices" in data:
            data["sourceOffset"] = offset
        source = r.data_view()
        if "rawValue" not in data and 0 <= row < len(source):
            data["rawValue"] = owned(source[row])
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


def point_distance(pos, hit):
    pt = hit.get("pos")
    if pt is None:
        return float("inf")
    return (pt.x() - pos.x())**2 + (pt.y() - pos.y())**2


def measured_hit(view, r, pos, *, axis=False):
    from .series_cartesian import LineSeriesRenderer, ScatterSeriesRenderer
    from .template_path import Profile
    from .extensions import direct, TrailLayer
    from .projections import Smith
    if isinstance(r, TrailLayer) and direct(r):
        return r._trail_hit(pos)
    if type(r) in (LineSeriesRenderer, Profile, Smith):
        return r._stroke_hit(pos, view.coord_for(r.opt), axis=axis)
    hit = r.hit_test(pos)
    if hit:
        if isinstance(r, ScatterSeriesRenderer) or direct(r) and getattr(r, "_point_hits", False):
            return point_distance(pos, hit), hit
        return None, hit


def target(view, pos, states=None, *, tolerant=False):
    """图元遮挡按绘制顺序，同层的线和点按屏幕距离选择，等距才按绘制顺序。"""
    if view._option.get("chartStyle"):
        from .components import MarkPointComponent
        for component in reversed(view.components):
            if type(component) is MarkPointComponent and component._visible():
                r = component._renderer()
                if states is None or r._series_index in states:
                    hit = component.hit_test(pos)
                    if hit:
                        return r, hit
    from .series_cartesian import BarSeriesRenderer, PictorialBarSeriesRenderer
    nearest = padded = None
    distance = padding = float("inf")
    for renderer in reversed(view._series):
        if not renderer.visible or states is not None and renderer._series_index not in states:
            continue
        try:
            if type(renderer) in (BarSeriesRenderer, PictorialBarSeriesRenderer):
                bar = renderer._bar_hit(pos)
                if bar:
                    gap, info = bar
                    if gap == 0:
                        return nearest or (renderer, info)
                    if gap < padding:
                        padded, padding = (renderer, info), gap
                continue
            result = measured_hit(view, renderer, pos)
        except Exception:
            if tolerant:
                continue
            raise
        if result:
            key, info = result
            if key is None:
                return nearest or (renderer, info)
            if key < distance:
                nearest, distance = (renderer, info), key
                if not key:
                    break
    return nearest or padded


def pick(view, pos):
    match = target(view, pos)
    return describe(view, *match) if match else None


class Links:
    def __init__(self):
        self._emitting = set()
        self._following = WeakSet()
        self.relay = False
        self.reset()

    @property
    def follow(self):
        # 持有已删除 Qt 包装的调用方不应令旧图永久走联动分支。
        return any(isValid(group) for group in self._following)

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
        reverse = False
        if axis.type == "category":
            start, end = max(int(start), lo), min(int(end), hi)
            if end < start:
                return
            if axis._all_categories:
                axis._set_category_window(start, end + 1)
            else:
                axis.vmin, axis.vmax = start, end + 1
        else:
            # 对外的数值区间始终从小到大，屏幕与滑块保留初始坐标的方向。
            reverse = coord._full_x_range[0] > coord._full_x_range[1]
            axis.vmin, axis.vmax = (end, start) if reverse else (start, end)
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
                    if reverse:
                        comp.start, comp.end = 100*(hi-end)/span, 100*(hi-start)/span
                    else:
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


def _compatible(a, b):
    """数值轴和对数轴共用原值。时间与数值分开，类目按整列顺序匹配。"""
    if a.type=="category" or b.type=="category":
        return a.type==b.type and a._all_categories==b._all_categories
    return bool(getattr(a,"temporal",False))==bool(getattr(b,"temporal",False))


class ChartLink(QObject):
    """宿主持有的多图联动。使用主坐标系，范围与游标用实际横坐标，框选可选 x 或 xy。

    仅引用已经创建的视图，不保管数据。游标移动合并至下一次调度，清除游标立即生效。
    一个控件可加入多个独立组，接收到的联动不会再传播给其他组。
    """

    def __init__(self, *views, parent=None, cursor=True, ranges=True, brush="x", interval=12):
        super().__init__(parent)
        if brush not in (None,"x","xy"):
            raise ValueError("brush 需要 x、xy 或 None")
        if isinstance(interval,bool) or not isinstance(interval,int) or not 0<=interval<=2147483647:
            raise ValueError("interval 需要非负毫秒数")
        self._cursor = cursor
        self._ranges = ranges
        self._brush = brush
        self._members = {}
        self._pending = self._source = None
        self._targets = WeakSet()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(interval)
        self._timer.timeout.connect(self.flush)
        for view in views:
            self.add(view)

    def add(self,view):
        """加入已创建的图表。同一对象只连接一次。"""
        from .core import ChartWidget
        if not isinstance(view,ChartWidget) or not isValid(view):
            raise TypeError("需要有效的 ChartWidget")
        self._destroyed()
        if id(view) in self._members:
            return False
        connections = [view.destroyed.connect(self._destroyed)]
        if self._cursor:
            connections.append(view.cursor_changed.connect(self._move))
        if self._ranges:
            connections.append(view.view_range_changed.connect(self._zoom))
        if self._brush:
            view._links._following.add(self)
            connections.append(view.selection_changed.connect(self._select))
        self._members[id(view)] = ref(view),connections
        return True

    def remove(self,view):
        """仅解除当前组的订阅，不影响宿主和其他组。"""
        pair = self._members.pop(id(view),None)
        if pair is None:
            return False
        if isValid(view):
            for c in pair[1]:
                QObject.disconnect(c)
            view._links._following.discard(self)
            self._clear_peer(view)
        self._release(id(view))
        return True

    def clear(self):
        for view in self.views():
            self.remove(view)
        self._destroyed()

    def views(self):
        return tuple(v for wr,_ in self._members.values() if (v:=wr()) is not None and isValid(v))

    @Slot()
    def _destroyed(self):
        # destroyed 时 PySide 可能已经给 sender 重建了另一个 QObject 包装。
        for key,(wr,_) in tuple(self._members.items()):
            view = wr()
            if view is None or not isValid(view):
                self._members.pop(key,None)
                self._release(key)

    def _release(self,key):
        if self._pending and self._pending[0]==key:
            self._pending = None
            self._timer.stop()
        if self._source==key:
            self._source = None
            for peer in tuple(self._targets):
                self._clear_peer(peer)

    def _clear_peer(self,peer):
        if peer in self._targets:
            if isValid(peer) and peer._links.cursor is not None:
                self._send(peer,"cursor",dict(x=None))
            self._targets.discard(peer)

    def _send(self,peer,kind,event):
        from .selection import select
        if not isValid(peer) or peer._links.relay:
            return
        origin = event.get("origin")
        peer._links.relay = True
        try:
            if kind=="range":
                peer.set_view_range(event["start"],event["end"],origin=origin)
            elif kind=="cursor":
                if event["x"] is None and peer not in self._targets:
                    return
                if not peer.set_cursor(event["x"],origin=origin):
                    if peer in self._targets:
                        self._targets.discard(peer)
                        peer.set_cursor(None,origin=origin)
                elif event["x"] is not None:
                    self._targets.add(peer)
                else:
                    self._targets.discard(peer)
            else:
                x,y = event.get("domain") or (None,None)
                select(peer,x,y if self._brush=="xy" else None,origin,linked=True)
        finally:
            peer._links.relay = False

    def _route(self,view,kind,event):
        if view is None or not isValid(view) or view._links.relay:
            return
        src = view.primary_coord()
        if not isinstance(src,GridCoord):
            return
        for peer in self.views():
            if not isValid(self):
                return
            if peer is view or not isValid(peer):
                continue
            dest = peer.primary_coord()
            if not isinstance(dest,GridCoord) or not _compatible(src.x_axis,dest.x_axis):
                if kind=="cursor":
                    self._clear_peer(peer)
                continue
            if kind=="brush" and self._brush=="xy" and not _compatible(src.y_axis,dest.y_axis):
                continue
            self._send(peer,kind,event)

    @Slot(object)
    def _zoom(self,event):
        self._route(self.sender(),"range",event)

    @Slot(object)
    def _select(self,event):
        if event.get("primary"):
            self._route(self.sender(),"brush",event)

    @Slot(object)
    def _move(self,event):
        source = self.sender()
        if source is None or source._links.relay:
            return
        self._targets.discard(source)
        self._pending = (id(source), event["x"], event.get("origin"))
        if event["x"] is None or not self._timer.interval():
            self.flush()
        elif not self._timer.isActive():
            self._timer.start()

    @Slot()
    def flush(self):
        """立即分发尚未处理的最后一个游标位置。"""
        self._timer.stop()
        pending,self._pending = self._pending,None
        if pending is not None and pending[0] in self._members:
            key,x,origin = pending
            source = self._members[key][0]()
            if source is None or not isValid(source) or source._links.cursor!=x:
                return
            self._source = key if x is not None else None
            self._route(source,"cursor",dict(x=x,origin=origin))
