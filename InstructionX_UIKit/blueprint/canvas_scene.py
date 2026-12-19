# -*- coding: utf-8 -*-
"""Blueprint 网格、边、节点装饰与临时线的 Canvas 原生场景。"""

from functools import lru_cache
from itertools import islice
import math
from typing import NamedTuple
import weakref

from PySide6.QtCanvasPainter import QCanvasPainter, QCanvasPath
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QRegion, QTransform
from shiboken6 import isValid

from ..theme import T, ThemeManager
from ..charts.canvas_paths import dashed_paths, line_path, path_from_qpainter
from ..charts.canvas_static import CanvasStaticScene, _text
from .canvas import GRID_DOT_R, VIEW_CULL_MARGIN
from .node_widget import (
    BODY_LINE_H,
    PAD_X,
    PIN_DOT_R,
    PIN_ROW_H,
    SPINNER_SIZE,
    TITLE_H,
    _text_on,
)
from .registry import pin_color

__all__ = ["build_blueprint_scenes", "build_blueprint_flow",
           "blueprint_scene_key", "blueprint_flow_key"]


class _RestNodeScene(CanvasStaticScene):
    """大图的静止节点层。保留原始命令，设备或几何不匹配时直接绘制。"""

    def __init__(self, commands, key, view_size, spans, bounds):
        super().__init__(commands, key)
        self.view_size = view_size
        self.image = None
        self.destination = None
        self.pieces = self.foreground = None
        self.spans = spans
        self.bounds = bounds

    def draw(self, painter):
        if self.image is None:
            super().draw(painter)
        elif self.pieces is not None:
            for source, target in self.pieces:
                painter.drawImage(self.image, source, target)
            self.foreground.draw(painter)
        else:
            painter.drawImage(self.image, self.destination)

    def _changed_selection(self, new):
        """只有一个可见节点的选中标志改变时，才可沿用其他节点的命令与边界。"""
        old = self.key
        if old.revision != new.revision or old.view != new.view:
            return None
        changed = set(old.selection[0]) ^ set(new.selection[0])
        if len(changed) != 1 or len(old.nodes) != len(new.nodes):
            return None
        node_id, = changed
        if any(a != b and (a[0] != node_id or a[:-1] != b[:-1])
               for a, b in zip(old.nodes, new.nodes)):
            return None
        return node_id if node_id in self.spans else None

    def with_selection(self, canvas, key):
        node_id = self._changed_selection(key)
        if node_id is None:
            return None
        span = self.spans[node_id]
        changed = []
        _node(changed, canvas, canvas._node_widgets[node_id])
        if len(changed) != span.stop - span.start:
            return None
        commands = self.commands[:span.start] + tuple(changed) + self.commands[span.stop:]
        return _RestNodeScene(commands, key, self.view_size, self.spans, self.bounds)

    def reuse_selection(self, source, size):
        """旧纹理仍是完整静止画面，只在选中状态变化的原位置补绘一个节点。"""
        if (source.key.revision == self.key.revision and source.key.view == self.key.view
                and source.key.nodes == self.key.nodes):
            return True
        node_id = source._changed_selection(self.key)
        if node_id is None or node_id not in self.spans:
            return False
        pieces = source._exclude(node_id, size)
        if pieces is None:
            return False
        # 使用这一帧同步的命令，不读取活控件。
        self.foreground = CanvasStaticScene(self.commands[self.spans[node_id]], None)
        self.pieces = pieces
        return True

    def moving_node(self, state):
        """确认只移动一个普通节点，其他节点的内容和次序均未改变。"""
        if (state is None or len(state.front) != 1 or state.view != self.key.view
                or state.revision != self.key.revision):
            return None
        node_id, rev, status = state.front[0]
        if (status != "idle"
                or tuple(row for row in self.key.nodes if row[0] != node_id) != state.fixed
                or not any(row[0] == node_id and row[1] == rev for row in self.key.nodes)):
            return None
        return node_id if node_id in self.spans else None

    def without_node(self, state, size):
        node_id = self.moving_node(state)
        return None if node_id is None else self._exclude(node_id, size)

    def _exclude(self, node_id, size):
        rect = self.bounds.get(node_id)
        if rect is None:
            return None
        sx = size.width() / self.view_size.width()
        sy = size.height() / self.view_size.height()
        # 引脚可能带多选外圈，留出描边与抗锯齿。上下边只有节点轮廓。
        # 先取整到真实像素再反算目标，切缝两侧不能对文字做二次采样。
        xpad = (PIN_DOT_R + 4) * self.key.view[2] + 1 / sx
        ypad = self.key.view[2] + 1 / sy
        box = rect.adjusted(-xpad, -ypad, xpad, ypad)
        x, y = math.floor(box.left() * sx), math.floor(box.top() * sy)
        right, bottom = math.ceil(box.right() * sx), math.ceil(box.bottom() * sy)
        guard = QRectF(x / sx, y / sy, (right - x) / sx, (bottom - y) / sy)
        guard = guard.adjusted(-xpad, -ypad, xpad, ypad)
        if any(guard.intersects(other) for nid, other in self.bounds.items() if nid != node_id):
            return None
        full = QRect(0, 0, size.width(), size.height())
        hole = QRect(x, y, right - x, bottom - y).intersected(full)
        if hole.isEmpty():
            return None
        pieces = QRegion(full).subtracted(QRegion(hole))
        return tuple((QRectF(r), QRectF(r.x() / sx, r.y() / sy, r.width() / sx, r.height() / sy))
                     for r in pieces)


class _DragNodeScene(CanvasStaticScene):
    """静止节点在透明层合成，上层节点按当前坐标直接绘制。"""

    def __init__(self, background, commands, key, view_size):
        super().__init__(commands, key)
        self.background = background
        self.view_size = view_size
        self.image = None
        self.destination = None
        self.pieces = None

    def draw(self, painter):
        if self.image is None:
            self.background.draw(painter)
        elif self.pieces is not None:
            for source, target in self.pieces:
                painter.drawImage(self.image, source, target)
        else:
            painter.drawImage(self.image, self.destination)
        super().draw(painter)


class _PanNodeScene(_DragNodeScene):
    """静止节点层只按物理整像素平移，回退时用原可见区矢量命令。"""

    def __init__(self, background, key, size, delta, margin, direct):
        super().__init__(background, direct, key, size)
        self.delta = delta
        self.margin = margin

    def draw(self, painter):
        if self.image is None:
            CanvasStaticScene.draw(self, painter)
        else:
            painter.drawImage(self.image, self.destination)


def _stroke(commands, path, color, width=1.0, cap=QCanvasPainter.LineCap.Square,
            join=QCanvasPainter.LineJoin.Miter):
    commands.append(("stroke_pen", path, QColor(color), float(width), cap, join))


def _circle(commands, center, radius, fill=None, stroke=None, width=1.0):
    path = QCanvasPath(2)
    path.ellipse(QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2))
    if fill is not None:
        commands.append(("fill", path, QColor(fill)))
    if stroke is not None:
        _stroke(commands, path, stroke, width)


_DASH_CACHE = weakref.WeakKeyDictionary()
_DASH_CACHE_MAX_PHASES = 32


def _dashed(commands, path, color, width, pattern, offset=0.0):
    for dash in dashed_paths(path, pattern, offset):
        _stroke(commands, dash, color, width, cap=QCanvasPainter.LineCap.Round)


def _cached_dashed(commands, edge):
    """按边几何、主题色与周期相位复用既有弧长虚线路径。"""
    color = QColor(T("color.primary"))
    phase = round(edge._dash_offset % 6.0, 9)
    if phase >= 6.0:
        phase = 0.0
    path = edge.path()
    geometry = edge._geo_key
    color_key = color.rgba()
    entry = _DASH_CACHE.get(edge)
    if entry is None or entry[0] != geometry or entry[1] != color_key:
        entry = (geometry, color_key, {})
        _DASH_CACHE[edge] = entry
    phases = entry[2]
    stroke = phases.get(phase)
    if stroke is None:
        if len(phases) >= _DASH_CACHE_MAX_PHASES:
            phases.clear()
        # 每段仍以 moveTo 开始，保留圆头、间隔及独立的子路径。只合并
        # 同一条边的描边，交叠边之间的顺序与合成次数保持不变。
        stroke = QCanvasPath()
        for dash in dashed_paths(path, (3.0, 3.0), phase):
            stroke.addPath(dash)
        phases[phase] = stroke
    if not stroke.isEmpty():
        _stroke(commands, stroke, color, 2.4, cap=QCanvasPainter.LineCap.Round)


class _SceneKey(NamedTuple):
    """同一轮同步共用一份不可变的几何和边状态，避免在各层重复遍历图。"""

    revision: int
    view: tuple
    nodes: tuple
    selection: tuple
    active_edges: tuple
    wire: tuple | None
    target: str
    band: str
    dragging: bool
    panning: bool
    zooming: bool


def _node_states(canvas):
    """在 GUI 线程复制坐标值，避免可变 QPointF 回写已经准备好的帧。"""
    states = []
    for node_id, widget in canvas._node_widgets.items():
        node = widget.node
        x, y = node.pos.toTuple()
        states.append((node_id, widget._layout_rev, widget._pulse,
                       x, y, node.status, widget._selected))
    return tuple(states)


def blueprint_scene_key(canvas):
    wire = canvas._wire
    return _SceneKey(
        canvas.graph.revision,
        (canvas.width(), canvas.height(), canvas._zoom, canvas._offset.x(),
         canvas._offset.y(), ThemeManager.instance().mode),
        _node_states(canvas),
        (tuple(canvas._selected_nodes), tuple(canvas._selected_edges)),
        canvas._active_edge_states(),
        None if wire is None else (
            wire.start.x(), wire.start.y(), wire.end.x(), wire.end.y(),
            wire.magnet, wire.reverse, wire.data_type),
        repr(canvas._wire_target), repr(canvas._band), canvas._drag_moved,
        canvas._gesture_deferred and (canvas._panning or canvas._rpan),
        canvas._gesture_deferred and canvas._zooming,
    )


def blueprint_flow_key(canvas, scene=None):
    active = []
    states = canvas._active_edge_states() if scene is None else scene.active_edges
    for edge_id, _, _, flowing in states:
        if flowing:
            edge = canvas._edge_widgets[edge_id]
            edge.path()
            active.append((edge_id, edge._dash_offset, edge._geo_key))
    if not active:
        return ()
    return (canvas._zoom, canvas._offset.x(), canvas._offset.y(),
            canvas.width(), canvas.height(), T("color.primary"), tuple(active))


def _grid_scene(canvas):
    step = canvas._grid_spacing()
    ox, oy = canvas._offset.x() % step, canvas._offset.y() % step
    geometry = (step, canvas.width(), canvas.height())
    key = (geometry, ox, oy, T("color.border"), T("color.bg.base"))
    cached = getattr(canvas, "_canvas_grid_scene", None)
    if cached is not None and cached.key == key:
        return cached
    # 各方向多画一格，平移时只改变小数偏移。按列复制矢量命令，
    # 间距或视口大小改变才重建，画布只持有最新的一份几何。
    if cached is not None and cached.key[0] == geometry:
        path = cached.commands[1][2]
    else:
        column = QCanvasPath()
        y = -step
        while y <= canvas.height() + step:
            column.ellipse(QRectF(-GRID_DOT_R, y - GRID_DOT_R,
                                  GRID_DOT_R * 2, GRID_DOT_R * 2))
            y += step
        path = QCanvasPath()
        x = -step
        while x <= canvas.width() + step:
            path.addPath(column, QTransform.fromTranslate(x, 0.0))
            x += step
    commands = [
        ("fill_rect", QRectF(canvas.rect()).adjusted(-1, -1, 1, 1),
         QColor(T("color.bg.base"))),
        ("grid_pattern", QRectF(canvas.rect()), path, ox, oy, step, QColor(T("color.border"))),
    ]
    canvas._canvas_grid_scene = CanvasStaticScene(commands, key)
    return canvas._canvas_grid_scene


def _selection_glow(commands, canvas):
    if not canvas._selected_nodes:
        return
    visible_scene = canvas._visible_scene_rect()
    spec = ThemeManager.instance().tokens["shadow.md"]
    red, green, blue, alpha = spec["color"]
    blur = float(spec["blur"])
    ox, oy = spec["offset"]
    steps = max(3, int(blur / 2))
    base_radius = float(T("radius.lg")) * canvas._zoom
    for node_id in canvas._selected_nodes:
        node = canvas.graph.node(node_id)
        if node is None or not visible_scene.intersects(QRectF(node.pos, node.size)):
            continue
        top_left = canvas.scene_to_view(node.pos)
        rect = QRectF(top_left, node.size * canvas._zoom)
        rect.translate(float(ox), float(oy))
        for index in range(steps):
            fraction = (index + 0.5) / steps
            grow = fraction * blur * 0.75
            opacity = int(alpha * (1.0 - fraction) * 0.9)
            if opacity <= 0:
                continue
            radius = base_radius + grow
            _stroke(commands, _rounded(rect.adjusted(-grow, -grow, grow, grow), radius),
                    QColor(red, green, blue, opacity), max(1.0, blur / steps + 0.5))


def _rounded(rect, radius):
    path = QCanvasPath(4)
    path.roundRect(QRectF(rect), radius)
    return path


def _groups(commands, canvas):
    groups = canvas.graph.groups()
    if not groups:
        return
    visible_scene = canvas._visible_scene_rect()
    fill = QColor(T("color.primary"))
    fill.setAlpha(16)
    border = QColor(T("color.primary"))
    border.setAlpha(120)
    text_color = QColor(T("color.text.secondary"))
    radius = float(T("radius.lg"))
    commands.append(("save",))
    commands.append(("translate", QPointF(canvas._offset)))
    commands.append(("scale", canvas._zoom, canvas._zoom))
    for group in groups:
        rect = canvas.group_bounds(group.id)
        if rect.isNull() or not visible_scene.intersects(rect):
            continue
        commands.append(("round_rect_border", QRectF(rect), radius,
                         fill, border, 1.2 / max(canvas._zoom, 0.01)))
        if group.title:
            widget = next((canvas._node_widgets.get(node_id)
                           for node_id in group.node_ids
                           if canvas._node_widgets.get(node_id) is not None), None)
            if widget is not None:
                _text(commands, group.title,
                      rect.adjusted(8.0, 4.0, -8.0, -rect.height() + 22.0),
                      widget._title_font(), text_color,
                      QCanvasPainter.TextAlign.Left,
                      QCanvasPainter.TextBaseline.Middle)
    commands.append(("restore",))


def _edge_entry(edge):
    # EdgeWidget 在任一端点或引脚布局改变时替换 QPainterPath。
    source = edge.path()
    cached = getattr(edge, "_canvas_path", None)
    if cached is None or cached[0] is not source:
        cached = (source, path_from_qpainter(source))
        edge._canvas_path = cached
    color = QColor(T("color.primary")) if edge.selected else edge._color()
    width = 2.8 if edge.selected else (3.2 if edge.hovered else 2.0)
    return ((color, width, QCanvasPainter.LineCap.Round, QCanvasPainter.LineJoin.Miter),
            cached[1])


def _edge_paths(commands, canvas, edge_ids, flowing, *, previous=None, current=None):
    """按原始次序合并连续同样式路径。"""
    batch_key = None
    batch_path = None

    def flush_batch():
        nonlocal batch_key, batch_path
        if batch_path is not None:
            _color, _width, _cap, _join = batch_key
            _stroke(commands, batch_path, _color, _width, _cap, _join)
            batch_key = None
            batch_path = None

    for edge_id in edge_ids:
        # 只有场景内容和边状态均不变、仅视口区域变化时才传入上一片的数据。
        entry = previous.get(edge_id) if previous is not None else None
        if entry is None:
            edge = canvas._edge_widgets.get(edge_id)
            if edge is None or (flowing is not None and edge.flowing != flowing):
                continue
            if edge.flowing:
                flush_batch()
                _cached_dashed(commands, edge)
                continue
            entry = _edge_entry(edge)
        if current is not None:
            current[edge_id] = entry
        key, path = entry
        if batch_key != key:
            flush_batch()
            batch_key = key
            batch_path = QCanvasPath()
        batch_path.addPath(path)
    flush_batch()


def _edge_geometry(scene, moving=()):
    """只复制影响端点的布局和位置。选中节点、脉冲与运行状态不改变连线。"""
    return tuple((nid, rev, x, y) for nid, rev, _, x, y, _, _ in scene.nodes
                 if nid not in moving)


def _drag_edge_runs(canvas, visible_scene, moving, scene):
    """将静止路径按运动边分段，保留重叠处先后顺序和跨视口进出的边。"""
    if scene is None:
        scene = blueprint_scene_key(canvas)
    fixed = _edge_geometry(scene, moving)
    key = (scene.revision, scene.view, visible_scene, tuple(moving), fixed, scene.active_edges)
    cache = getattr(canvas, "_canvas_drag_edges", None)
    if cache is not None and cache[0] == key:
        return cache[1]
    # 第一次移动前视图已有静止路径。仅复用不接触移动节点、几何和样式
    # 仍匹配的部分。运动边始终走实时路径，静止批次也保留原来的绘制顺序。
    view = getattr(canvas, "_canvas_view_edges", None)
    canvas._canvas_view_edges = None
    previous = None
    if view is not None:
        revision, geometry, states, mode = view[0]
        if (revision == scene.revision and mode == scene.view[-1] and states == scene.active_edges
                and tuple(row for row in geometry if row[0] not in moving) == fixed):
            previous = view[3]
    dynamic = {e.id for nid in moving for e in canvas.graph.edges_of(nid)}
    # 运动边即使暂时在屏幕外也要占据原来的顺序，逐帧再核对实际可见性。
    visible = canvas._edge_spatial_index._query_including(visible_scene, dynamic)
    runs = []
    batch = []

    def flush():
        if batch:
            paths = []
            _edge_paths(paths, canvas, batch, False, previous=previous)
            runs.append((tuple(paths), None))
            batch.clear()

    for eid in visible:
        if eid in dynamic:
            flush()
            if not runs or runs[-1][0] is not None:
                runs.append((None, []))
            runs[-1][1].append(eid)
        else:
            batch.append(eid)
    flush()
    canvas._canvas_drag_edges = (key, runs)
    return runs


def _view_edge_key(scene):
    return scene.revision, _edge_geometry(scene), scene.active_edges, scene.view[-1]


def _edge_area(visible_scene):
    margin = min(visible_scene.width(), visible_scene.height()) / 8
    return visible_scene.adjusted(-margin, -margin, margin, margin)


def _prepare_edge_batches(viewport, batch_size):
    """仅为正常绘制可复用的静止区域准备路径。未完成时不替换原缓存。"""
    canvas = viewport._canvas
    if len(canvas._edge_widgets) < 128 or canvas._drag is not None:
        return
    key = _view_edge_key(blueprint_scene_key(canvas))
    visible = canvas._visible_scene_rect()
    cached = getattr(canvas, "_canvas_view_edges", None)
    if cached is not None and cached[0] == key and cached[1].contains(visible):
        return
    area = _edge_area(visible)
    ids = canvas._edge_spatial_index.query(area)
    entries = {}
    geometry = {nid: (rev, (x, y)) for nid, rev, x, y in key[1]}
    for start in range(0, len(ids), batch_size):
        group = ids[start:start + batch_size]
        checked = set()
        for edge_id in group:
            edge = canvas._edge_widgets.get(edge_id)
            if edge is not None and not edge.flowing:
                # 节点可能在两批之间移走又移回。逐批只核对本批实际端点。
                for nid in (edge.edge.from_node, edge.edge.to_node):
                    if nid not in checked:
                        widget = canvas._node_widgets.get(nid)
                        if (widget is None or geometry.get(nid)
                                != (widget._layout_rev, widget.node.pos.toTuple())):
                            return
                        checked.add(nid)
                entries[edge_id] = _edge_entry(edge)
        yield "edges", start + len(group), len(ids)
        if (not isValid(canvas) or not isValid(viewport) or viewport is not canvas._viewport
                or canvas._drag is not None or canvas._visible_scene_rect() != visible
                or canvas.graph.revision != key[0] or canvas._active_edge_states() != key[2]
                or ThemeManager.instance().mode != key[3]):
            return
    if _view_edge_key(blueprint_scene_key(canvas)) != key:
        return
    commands = []
    _edge_paths(commands, canvas, ids, False, previous=entries)
    canvas._canvas_view_edges = (key, area, tuple(commands), entries)


def _view_edge_paths(canvas, visible_scene, scene):
    """复用一片覆盖视口及预取边距的场景路径，变换仍逐帧应用。"""
    # 不缓存屏幕像素或变换结果。图、节点几何、主题和任意边状态变动时
    # 必须重新取路径。仅保留最近一个区域，边数上限为当前画布的边数。
    key = _view_edge_key(scene)
    cached = getattr(canvas, "_canvas_view_edges", None)
    previous = None
    if cached is not None and cached[0] == key:
        if cached[1].contains(visible_scene):
            return cached[2]
        previous = cached[3]
    area = _edge_area(visible_scene)
    paths = []
    current = {}
    _edge_paths(paths, canvas, canvas._edge_spatial_index.query(area), False,
                previous=previous, current=current)
    canvas._canvas_view_edges = (key, area, tuple(paths), current)
    return canvas._canvas_view_edges[2]


def _edges(commands, canvas, flowing=None, moving=(), scene=None):
    visible_scene = canvas._visible_scene_rect()
    commands.append(("save",))
    commands.append(("translate", QPointF(canvas._offset)))
    commands.append(("scale", canvas._zoom, canvas._zoom))
    if canvas._drag_moved and canvas._drag is not None:
        moving = canvas._drag[1]
    if flowing is True:
        visible = (eid for eid, _, _, active in canvas._active_edge_states()
                   if active and visible_scene.intersects(canvas._edge_widgets[eid].bounding_rect()))
        _edge_paths(commands, canvas, visible, True)
    elif flowing is False and moving and len(canvas._edge_widgets) >= 128:
        for batch, ids in _drag_edge_runs(canvas, visible_scene, moving, scene):
            if batch is not None:
                commands.extend(batch)
            else:
                visible = (eid for eid in ids
                           if visible_scene.intersects(canvas._edge_widgets[eid].bounding_rect()))
                _edge_paths(commands, canvas, visible, False)
    elif flowing is False and scene is not None and len(canvas._edge_widgets) >= 128:
        canvas._canvas_drag_edges = None
        commands.extend(_view_edge_paths(canvas, visible_scene, scene))
    else:
        if flowing is False:
            canvas._canvas_drag_edges = None
            canvas._canvas_view_edges = None
        _edge_paths(commands, canvas, canvas._edge_spatial_index.query(visible_scene), flowing)
    commands.append(("restore",))


def _node(commands, canvas, widget):
    """每节点只缓存一组局部绘制命令，位置与缩放始终取当前视图。"""
    commands.append(("save",))
    commands.append(("translate", canvas.scene_to_view(widget.node.pos)))
    commands.append(("scale", canvas._zoom, canvas._zoom))
    commands.extend(_local_commands(widget))
    commands.append(("restore",))


def _local_commands(widget):
    key = (widget._layout_rev, widget._selected, widget.node.status, widget._pulse,
           ThemeManager.instance().mode)
    cached = getattr(widget, "_canvas_local", None)
    if cached is None or cached[0] != key:
        local = []
        _node_content(local, widget)
        cached = (key, tuple(local))
        widget._canvas_local = cached
    return cached[1]


@lru_cache(maxsize=64)
def _node_paths(width, height, radius):
    """相同几何的节点共用只读路径，颜色、状态和位置仍逐节点计算。"""
    source = QPainterPath()
    source.addRoundedRect(QRectF(1.0, 1.0, width - 2.0, height - 2.0), radius, radius)
    path = path_from_qpainter(source)
    band = QPainterPath()
    band.addRoundedRect(QRectF(1.0, 1.0, width - 2.0, TITLE_H + radius), radius, radius)
    clip = QPainterPath()
    clip.addRect(QRectF(1.0, 1.0, width - 2.0, TITLE_H))
    divider = line_path([QPointF(1.0, TITLE_H), QPointF(width - 1.0, TITLE_H)])
    return path, path_from_qpainter(band.intersected(clip)), divider


def _node_content(commands, widget):
    node = widget.node
    width, height = node.size.width(), node.size.height()
    path, band, divider = _node_paths(width, height, float(T("radius.lg")))
    accent = widget.accent_color()
    status = node.status
    commands.append(("fill", path, QColor(T("color.bg.elevated"))))
    commands.append(("fill", band, QColor(accent)))
    _stroke(commands, divider, QColor(T("color.border")))
    _text(commands, node.title, QRectF(PAD_X, 0.0, width - 2 * PAD_X - 24.0, TITLE_H),
          widget._title_font(), _text_on(accent), QCanvasPainter.TextAlign.Left,
          QCanvasPainter.TextBaseline.Middle)
    if status == "done":
        text = widget.elapsed_text()
        if text:
            rect = widget.badge_rect()
            commands.append(("round_rect", QRectF(rect), rect.height() / 2,
                             QColor(T("color.bg.muted"))))
            font = widget._pin_font()
            _text(commands, text, QRectF(rect), font, QColor(T("color.text.secondary")),
                  QCanvasPainter.TextAlign.Center, QCanvasPainter.TextBaseline.Middle)
    elif status == "error":
        center = QPointF(width - 6.0 - SPINNER_SIZE / 2, TITLE_H / 2)
        radius = SPINNER_SIZE / 2
        _circle(commands, center, radius, fill=QColor(T("color.danger")))
        delta = radius * 0.42
        for start, end in ((QPointF(center.x() - delta, center.y() - delta),
                            QPointF(center.x() + delta, center.y() + delta)),
                           (QPointF(center.x() - delta, center.y() + delta),
                            QPointF(center.x() + delta, center.y() - delta))):
            _stroke(commands, line_path([start, end]), QColor(T("color.on.primary")),
                    1.8, cap=QCanvasPainter.LineCap.Round)
    pin_font = widget._pin_font()
    for pin in node.inputs:
        center = widget.pin_logical_center(pin)
        color = QColor(pin_color(pin.data_type))
        _circle(commands, center, PIN_DOT_R, fill=color)
        if pin.multi:
            _circle(commands, center, PIN_DOT_R + 3.0, stroke=color, width=1.4)
        _text(commands, pin.name,
              QRectF(center.x() + 10.0, center.y() - PIN_ROW_H / 2, width / 2, PIN_ROW_H),
              pin_font, QColor(T("color.text.secondary")), QCanvasPainter.TextAlign.Left,
              QCanvasPainter.TextBaseline.Middle)
    for pin in node.outputs:
        center = widget.pin_logical_center(pin)
        color = QColor(pin_color(pin.data_type))
        _circle(commands, center, PIN_DOT_R, fill=color)
        if pin.multi:
            _circle(commands, center, PIN_DOT_R + 3.0, stroke=color, width=1.4)
        _text(commands, pin.name,
              QRectF(center.x() - 10.0 - width / 2, center.y() - PIN_ROW_H / 2,
                     width / 2, PIN_ROW_H),
              pin_font, QColor(T("color.text.secondary")), QCanvasPainter.TextAlign.Right,
              QCanvasPainter.TextBaseline.Middle)
    if widget._body is None and node.properties:
        y = TITLE_H + max(len(node.inputs), len(node.outputs)) * PIN_ROW_H + 4.0
        for key, value in node.properties.items():
            _text(commands, f"{key}: {value}",
                  QRectF(PAD_X, y, width - 2 * PAD_X, BODY_LINE_H),
                  pin_font, QColor(T("color.text.tertiary")), QCanvasPainter.TextAlign.Left,
                  QCanvasPainter.TextBaseline.Middle)
            y += BODY_LINE_H
    border_color = QColor(T("color.border"))
    border_width = 1.2
    if status == "done":
        border_color = QColor(T("color.success"))
        border_width = 2.0
    elif status == "error":
        border_color = QColor(T("color.danger"))
        border_width = 2.0
    elif status == "running":
        pulse = 0.55 + 0.45 * math.sin(widget._pulse * 2 * math.pi / 0.32)
        border_color = QColor(accent)
        border_color.setAlpha(int(120 + 135 * pulse))
        border_width = 2.0
    if widget._selected:
        border_color = QColor(T("color.primary"))
        border_width = 2.0
    _stroke(commands, path, border_color, border_width)


def _overlay_scene(canvas):
    commands = []
    if canvas._wire is not None:
        wire = canvas._wire
        color = QColor(pin_color(wire.data_type))
        commands.append(("save",))
        commands.append(("translate", QPointF(canvas._offset)))
        commands.append(("scale", canvas._zoom, canvas._zoom))
        path = wire.path()
        if wire.magnet:
            _stroke(commands, path_from_qpainter(path), color, 3.0,
                    cap=QCanvasPainter.LineCap.Round)
        else:
            _dashed(commands, path, color, 2.0, [4.0, 3.0])
        _circle(commands, wire.end, 3.5, fill=color)
        if canvas._wire_target is not None:
            node_id, pin = canvas._wire_target
            center = canvas.pin_scene_pos(node_id, pin.id, pin.direction)
            _circle(commands, center, 9.0, stroke=QColor(T("color.primary")), width=2.0)
        commands.append(("restore",))
    if canvas._band is not None:
        rect = QRectF(canvas._band[0], canvas._band[1]).normalized()
        fill = QColor(T("color.primary"))
        fill.setAlpha(28)
        border = QColor(T("color.primary"))
        border.setAlpha(140)
        commands.append(("fill", _rounded(rect, 0.0), fill))
        _stroke(commands, _rounded(rect, 0.0), border, 1.2)
    if not commands:
        return None
    return CanvasStaticScene(commands, ("overlay", repr(canvas._wire_target), repr(canvas._band)))


def build_blueprint_flow(canvas, key=None):
    if key is None:
        key = blueprint_flow_key(canvas)
    if not key:
        return None
    commands = []
    _edges(commands, canvas, flowing=True)
    return CanvasStaticScene(commands, key)


def _clip_live_content(canvas, widget):
    """只裁剪真实子控件被上层节点遮住的部分，避免它们透过节点框显示。"""
    region = QRegion(widget.rect())
    bounds = QRectF(widget.node.pos, widget.node.size)
    radius = float(T("radius.lg")) * canvas._zoom
    for other_id in canvas._spatial_index.query(bounds):
        other = canvas._node_widgets.get(other_id)
        if other is None or other._stack_order <= widget._stack_order:
            continue
        origin = canvas.scene_to_view(other.node.pos) - QPointF(widget.pos())
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(origin, other.node.size * canvas._zoom), radius, radius)
        region -= QRegion(shape.toFillPolygon().toPolygon())
    # 空 QRegion 会解除遮罩。完全遮住时使用控件边界外的非空区域。
    if region.isEmpty():
        region = QRegion(QRect(-2, -2, 1, 1))
    if region == QRegion(widget.rect()):
        if widget._canvas_clipped:
            widget.clearMask()
            widget._canvas_clipped = False
    elif region != widget.mask():
        widget.setMask(region)
        widget._canvas_clipped = True


_NODE_PAD = PIN_DOT_R + 6.0


def _separated_nodes(widgets):
    """仅合并相互隔开的普通节点。预留引脚、描边和抗锯齿外沿。"""
    pad = _NODE_PAD
    bounds = []
    for widget in widgets:
        node = widget.node
        # 大坐标合并后再平移会丢失单精度路径的局部精度，沿用原来的局部坐标。
        if (widget._body is not None or node.status != "idle"
                or abs(node.pos.x()) > 32768 or abs(node.pos.y()) > 32768):
            return False
        rect = QRectF(node.pos, node.size).adjusted(-pad, -pad, pad, pad)
        bounds.append((rect.left(), rect.right(), rect.top(), rect.bottom()))
    active = []
    for left, right, top, bottom in sorted(bounds):
        active = [other for other in active if other[0] > left]
        if any(y1 < bottom and y2 > top for _, y1, y2 in active):
            return False
        active.append((right, top, bottom))
    return True


def _batch_node_commands(widgets):
    """同序号且同样式的命令跨节点合并，每个节点内部仍保持原次序。"""
    # 按局部命令序号分桶，避免不同引脚数的节点改变命令执行先后。
    layers = []
    for widget in widgets:
        pos = widget.node.pos
        bounds = QRectF(pos, widget.node.size)
        shift = QTransform.fromTranslate(pos.x(), pos.y())
        for index, command in enumerate(_local_commands(widget)):
            if len(layers) == index:
                layers.append({})
            layer = layers[index]
            kind = command[0]
            if kind == "text":
                _, label, rect, font, color, align, baseline = command
                if "\n" in label or "\r" in label:
                    return None
                style = (kind, font, color.rgba(), align, baseline)
                run = layer.get(style)
                if run is None:
                    run = layer[style] = ("node_labels", [], font, color, align, baseline)
                # 单侧长引脚名可能超过排版框的一半，按整个节点裁剪。
                run[1].append((bounds, (label, rect.translated(pos))))
            elif kind in ("stroke_pen", "fill"):
                style = (kind, command[2].rgba(), *command[3:])
                run = layer.get(style)
                if run is None:
                    run = layer[style] = (kind, QCanvasPath(), *command[2:])
                run[1].addPath(command[1], shift)
            else:
                return None
    return tuple((cmd[0], tuple(cmd[1]), *cmd[2:]) if cmd[0] == "node_labels" else cmd
                 for layer in layers for cmd in layer.values())


def _gesture_vectors(canvas, key, widgets):
    """手势中只缓存一片矢量命令。缩放与小数平移仍在当前分辨率绘制。"""
    state = (key.revision, key.nodes, key.selection[0], key.view[-1])
    cache = getattr(canvas, "_canvas_node_vectors", None)
    if cache is not None and cache[0] == state:
        # 预取的节点在视口外也会产生命令，避免放大时长期重放过大的区域。
        area, commands = cache[1:]
        visible = canvas._visible_scene_rect(_NODE_PAD * canvas._zoom)
        if (area.contains(visible) and area.width() < visible.width() * 2.5
                and area.height() < visible.height() * 2.5):
            return commands
    if len(widgets) < 64:
        canvas._canvas_node_vectors = None
        return None
    # 首帧复用静止视图已准备的节点。连续移动越出此范围后才扩大预取区。
    limit = VIEW_CULL_MARGIN if cache is None else VIEW_CULL_MARGIN * 2
    margin = max(_NODE_PAD * canvas._zoom, min(limit, min(canvas.width(), canvas.height()) // 5))
    area = canvas._visible_scene_rect(margin)
    candidates = [canvas._node_widgets[nid] for nid in canvas._spatial_index.query(area)
                  if nid in canvas._node_widgets]
    commands = _batch_node_commands(candidates) if _separated_nodes(candidates) else None
    canvas._canvas_node_vectors = (state, area, commands)
    return commands


def _vector_commands(canvas, commands):
    """仅提交与本帧视口相交的节点文字，保留局部坐标原始精度和整行字形。"""
    intersects = canvas._visible_scene_rect(_NODE_PAD * canvas._zoom).intersects
    result = [("save",), ("translate", QPointF(canvas._offset)),
              ("scale", canvas._zoom, canvas._zoom)]
    for command in commands:
        if command[0] == "node_labels":
            labels = tuple(item for rect, item in command[1] if intersects(rect))
            if labels:
                result.append(("text_run", labels, *command[2:]))
        else:
            result.append(command)
    result.append(("restore",))
    return tuple(result)


def _aligned_pan(canvas, delta):
    """相对手势起点或上次缓存按实际目标像素判断，不调整鼠标坐标。"""
    target = getattr(canvas._viewport, "renderTarget", None)
    target = target() if target is not None else None
    if target is None or canvas.size().isEmpty():
        return False
    size = target.pixelSize()
    dx = delta.x() * size.width() / canvas.width()
    dy = delta.y() * size.height() / canvas.height()
    return not size.isEmpty() and abs(dx - round(dx)) <= 1e-6 and abs(dy - round(dy)) <= 1e-6


def _pan_nodes(canvas, key, visible):
    """只保留当前视口与短距离预取区，离开时按相同密度重建。"""
    cache_key = (key.revision, key.nodes, key.selection[0], key.view[:3], key.view[-1])
    margin = min(96, min(canvas.width(), canvas.height()) // 8)
    cached = getattr(canvas, "_canvas_pan_nodes", None)
    if cached is not None and cached[0].key != cache_key:
        cached = None
    origin = cached[1] if cached is not None else canvas._offset_start
    delta = canvas._offset - origin
    aligned = _aligned_pan(canvas, delta)
    # 整像素只准备静止层，连续小数位移只准备矢量命令。
    # 短暂离开像素边界时保留已经命中的层，下一帧可继续使用。
    vectors = None if aligned else _gesture_vectors(canvas, key, visible)
    if vectors is not None:
        direct = _vector_commands(canvas, vectors)
    else:
        direct = []
        for widget in visible:
            _node(direct, canvas, widget)
    if cached is not None and max(abs(delta.x()), abs(delta.y())) <= margin:
        return _PanNodeScene(cached[0], key, canvas.size(), delta, margin, direct)
    if not aligned:
        canvas._canvas_pan_nodes = None
        return CanvasStaticScene(direct, key)
    # 节点层只需要覆盖预取范围和边界引脚，不能把视口预取区再叠加一遍。
    scene = canvas._visible_scene_rect(margin + (PIN_DOT_R + 5) * canvas._zoom)
    widgets = [canvas._node_widgets[nid] for nid in canvas._spatial_index.query(scene)
               if nid in canvas._node_widgets]
    widgets.sort(key=lambda item: item._stack_order)
    commands = []
    for widget in widgets:
        _node(commands, canvas, widget)
    background = CanvasStaticScene(commands, cache_key)
    canvas._canvas_pan_nodes = (background, QPointF(canvas._offset))
    return _PanNodeScene(background, key, canvas.size(), QPointF(), margin, direct)


class _DragNodeState(NamedTuple):
    revision: int
    view: tuple
    fixed: tuple
    front: tuple


def _drag_node_state(key, moving):
    """普通节点按叠放顺序置顶后，仅移动节点的位置允许逐帧变化。"""
    split = len(key.nodes) - len(moving)
    if not moving or split < 48 or key.panning or key.zooming:
        return None
    front = key.nodes[split:]
    if not all(row[0] in moving for row in front):
        # 手势中新增了前景节点，仍需按完整的叠放顺序判断遮挡。
        return None
    return _DragNodeState(
        key.revision, key.view, key.nodes[:split],
        tuple((nid, rev, status) for nid, rev, _, _, _, status, _ in front))


def _node_scenes(canvas, key, moving=()):
    visible_scene = canvas._visible_scene_rect()
    if canvas._drag_moved and canvas._drag is not None:
        moving = canvas._drag[1]
    state = _drag_node_state(key, moving) if canvas._band is None else None
    background = getattr(canvas, "_canvas_drag_background", None)
    previous = getattr(canvas._viewport, "_component_scene", None)
    if isinstance(previous, _RestNodeScene) and canvas._band is None:
        if not moving and not key.panning and not key.zooming:
            selected = previous.with_selection(canvas, key)
            if selected is not None:
                return selected
        elif state is not None:
            node_id = previous.moving_node(state)
            if node_id is not None:
                # 首次移动直接移走原有命令段，保留完整矢量命令供纹理失效时回退。
                span = previous.spans[node_id]
                fixed = previous.commands[:span.start] + previous.commands[span.stop:]
                background = CanvasStaticScene(fixed, None)
                background.drag_state = state
                canvas._canvas_drag_background = background
    if state is not None and getattr(background, "drag_state", None) == state:
        # 复用上次查询的静止层。前景逐个判断进出视口，保持原有层级。
        commands = []
        for nid, _, _ in state.front:
            widget = canvas._node_widgets[nid]
            if canvas._node_in_visible_scene(widget.node, visible_scene):
                _node(commands, canvas, widget)
        return _DragNodeScene(background, commands, key, canvas.size())
    widgets = [canvas._node_widgets[nid] for nid in canvas._spatial_index.query(visible_scene)
               if nid in canvas._node_widgets]
    widgets.sort(key=lambda item: item._stack_order)
    for widget in widgets:
        if (widget._body is not None or widget.node.status == "running"
                or widget._canvas_clipped):
            state = None
            _clip_live_content(canvas, widget)
    if (key.panning and not key.dragging and canvas._band is None and not moving
            and (len(widgets) >= 48 or getattr(canvas, "_canvas_pan_nodes", None))
            and not canvas._zooming and not any(w.node.status == "running" for w in widgets)):
        canvas._canvas_drag_background = None
        return _pan_nodes(canvas, key, widgets)
    canvas._canvas_pan_nodes = None
    if key.zooming and not key.dragging and canvas._band is None and not moving:
        vectors = _gesture_vectors(canvas, key, widgets)
        if vectors is not None:
            canvas._canvas_drag_background = None
            return CanvasStaticScene(_vector_commands(canvas, vectors), key)
    else:
        canvas._canvas_node_vectors = None
    # 拖动开始后，移动节点按原顺序置顶。若期间又创建了新节点，
    # 新节点也保留在前景，以免合成改变重叠次序。
    split = 0
    if canvas._band is not None and not moving:
        # 框选仅改变最上层矩形，节点与框选开始时的选中描边均保持不动。
        split = len(widgets)
    elif moving and len(widgets) >= 48:
        split = next((i for i, w in enumerate(widgets) if w.node.id in moving),
                     len(widgets))
    commands = []
    if split < 48:
        canvas._canvas_drag_background = None
        rest = (not moving and not key.panning and not key.zooming and canvas._band is None
                and 128 <= len(widgets) <= 2048 and _separated_nodes(widgets))
        spans = {}
        for widget in widgets:
            start = len(commands)
            _node(commands, canvas, widget)
            if rest:
                spans[widget.node.id] = slice(start, len(commands))
        if rest and not any(cmd[0] == "text" and ("\n" in cmd[1] or "\r" in cmd[1])
                            for cmd in commands):
            bounds = {
                w.node.id: QRectF(canvas.scene_to_view(w.node.pos), w.node.size * canvas._zoom)
                for w in widgets
            }
            return _RestNodeScene(commands, key, canvas.size(), spans, bounds)
        return CanvasStaticScene(commands, key)

    fixed = widgets[:split]
    cache_key = (canvas.graph.revision, canvas.width(), canvas.height(),
                 canvas._zoom, canvas._offset.x(), canvas._offset.y(),
                 ThemeManager.instance().mode,
                 tuple((w.node.id, w._layout_rev, w.node.pos.x(), w.node.pos.y(),
                        w._pulse, w.node.status, w._selected) for w in fixed))
    if background is None or background.key != cache_key:
        fixed_commands = []
        for widget in fixed:
            _node(fixed_commands, canvas, widget)
        background = CanvasStaticScene(fixed_commands, cache_key)
        canvas._canvas_drag_background = background
    # 从屏外拖入的节点也可能含真实子控件，不能跳过后续遮罩更新。
    if state is not None:
        for nid in moving:
            widget = canvas._node_widgets[nid]
            if widget._body is not None or widget.node.status == "running" or widget._canvas_clipped:
                state = None
                break
    background.drag_state = state
    for widget in widgets[split:]:
        _node(commands, canvas, widget)
    return _DragNodeScene(background, commands, key, canvas.size())


# 网格路径组使用 1 至 8，连线按手势单独维护。
_EDGE_GROUP_IDS = range(9, 25)


def _groupable_edges(canvas, key):
    """收集手势内的大段静止连线，保留原命令及次序以便直接回退。"""
    if key.zooming or not (key.panning or key.dragging or canvas._band is not None):
        return
    # 超大坐标仍沿用原变换，避免预先缩放带来的单精度损失。
    if max(abs(key.view[3]), abs(key.view[4])) >= 32768:
        return
    view = getattr(canvas, "_canvas_view_edges", None)
    drag = getattr(canvas, "_canvas_drag_edges", None)
    if view:
        batches = (view[2],)
    elif drag:
        batches = (batch for batch, _ in drag[1] if batch)
    else:
        return
    for batch in batches:
        for command in batch:
            if command[0] == "stroke_pen" and command[1].commandsSize() >= 128:
                yield command[1]


def build_blueprint_scenes(canvas, key=None, *, settling=()):
    if key is None:
        key = blueprint_scene_key(canvas)
    static = _grid_scene(canvas)
    static_commands = list(static.commands)
    _groups(static_commands, canvas)
    _selection_glow(static_commands, canvas)
    _edges(static_commands, canvas, flowing=False, moving=settling, scene=key)
    static = CanvasStaticScene(static_commands, (static.key, key))
    static.edge_paths = tuple(islice(_groupable_edges(canvas, key), len(_EDGE_GROUP_IDS)))
    component = _node_scenes(canvas, key, settling)
    return static, component, _overlay_scene(canvas), key
