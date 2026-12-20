# -*- coding: utf-8 -*-
"""蓝图画布（BP_SPEC §5）。

``BlueprintCanvas`` 是节点图编辑器的主控件：

- 平移：中键拖拽 / 空格+左键拖拽 / 右键拖拽空白（右键抬起位移 <4px
  弹 ``NodeCreationMenu``）；
- 缩放：滚轮以光标为中心，0.25x–2.5x；
- 背景：主题感知点阵网格，间距随缩放自适应疏密；
- 选择：Ctrl+点选多选、空白左键橡皮筋框选（半透明）；
- Delete 删除选中节点（连带边）与选中边；
- 连线：引脚按下拖出贝塞尔临时线 → 磁吸高亮兼容引脚 → 松开经
  ``graph.add_edge`` 校验建边；拖到空白松开 → 创建菜单，创建后自动连接；
- 边：hover 加粗、点击选中、running 路径 flowing 虚线动画；
- 序列化：``to_dict`` / ``from_dict``（含节点位置与画布 zoom/offset）。

节点为真实子控件（``NodeWidget``，挂在内部绘制视口之下）；边、临时线、
网格、选中发光与节点外观由 RHI 视口统一承载。离屏平台使用软件视口
验证相同绘制语义，见 ``viewport.py``。
"""

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

import math
import os

from ..theme import T, ThemeManager
from .._resize_preview import ResizePreview
from .edge_widget import (
    EdgeWidget,
    TempWire,
    _cached_color,
    _cached_pen,
)
from .execution import ExecutionController
from .menu import NodeContextMenu, NodeCreationMenu
from .model import BlueprintGraph, BlueprintNode, PinDirection, _pair, types_compatible
from .node_widget import PIN_DOT_R, NodeWidget, PinHandle
from .registry import NodeRegistry
from .spatial_index import SpatialIndex
from .visual import GraphNodeVisualRegistry
from .viewport import create_viewport

__all__ = ["BlueprintCanvas"]

#: 缩放范围
ZOOM_MIN, ZOOM_MAX = 0.25, 2.5
#: 磁吸半径（视图像素）
MAGNET_R = 22.0
#: 右键抬起判定为点击的位移阈值（px）
CLICK_TOL = 4.0
#: 背景网格点半径（视图像素）
GRID_DOT_R = 1.3
#: 节点与连线可见裁剪的视图边距，避免边缘对象因描边或动画被截断。
VIEW_CULL_MARGIN = 64.0


class BlueprintCanvas(QWidget):
    """蓝图画布控件。

    参数:
        graph: ``BlueprintGraph`` 数据图（节点 / 边变化自动同步到界面）。
        parent: 父控件。
        owner: 注册表命名空间标识（缺省 ``None`` 保持旧行为）；给定时
            节点创建 / 创建菜单 / 节点体解析范围均为「该 owner + 全局」，
            多插件同名节点类型因此互不干扰。
        visual_registry: 可选 ``GraphNodeVisualRegistry``。节点类型通过
            ``visual_id`` 关联视觉贡献后，由该注册表创建节点体。

    信号:
        node_moved(str, QPointF): 节点拖动结束（节点 id + 新场景坐标）。
        node_rename_requested(str): 宿主可打开指定节点的标题编辑器。
        node_properties_requested(str): 宿主可展示指定节点属性。
        edge_created(object): 新边建立（``Edge``，含菜单自动连接产生的）。
        edge_reconnected(object): 已有连线改接（``Edge``，保持原 ID）。
        edge_removed(str): 边被移除（边 id）。
        selection_changed(list): 选区变化时发送最终节点 ID，边可由 selected_edges() 读取。
        selection_settled(list): 选区变化后发送，拖动选中时优先等落点帧提交。

    交互注记：``body_builder`` 注入的节点体容器被画布整体置为鼠标透明
    （``WA_TransparentForMouseEvents``），保证节点体区域按下仍能拖动
    节点 / 框选，代价是体内部件不接收鼠标事件。需要可交互节点体的
    开发者可自行清除该属性（``canvas.node_widget(id)._body.setAttribute(
    Qt.WA_TransparentForMouseEvents, False)``，此后该区域不再触发节点
    拖动），或在外部面板编辑 ``node.properties``（demo 蓝图页做法）。

    示例::

        graph = BlueprintGraph()
        canvas = BlueprintCanvas(graph)
        a = canvas.add_node_at("start", QPointF(60, 120))
        canvas.fit_view()
    """

    node_moved = Signal(str, QPointF)
    node_rename_requested = Signal(str)
    node_properties_requested = Signal(str)
    edge_created = Signal(object)
    edge_reconnected = Signal(object)
    edge_removed = Signal(str)
    selection_changed = Signal(list)
    selection_settled = Signal(list)

    def __init__(
        self,
        graph: BlueprintGraph,
        parent=None,
        owner: str = None,
        *,
        visual_registry: GraphNodeVisualRegistry | None = None,
    ):
        super().__init__(parent)
        if graph is None:
            graph = BlueprintGraph()
        self.graph = graph
        self._owner = owner
        if visual_registry is not None and not isinstance(
            visual_registry, GraphNodeVisualRegistry
        ):
            raise TypeError("visual_registry 必须是 GraphNodeVisualRegistry")
        self._visual_registry = visual_registry
        self._zoom = 1.0
        self._offset = QPointF(0.0, 0.0)
        self._node_widgets = {}
        self._stack_order = 0
        self._edge_widgets = {}
        self._edge_order = 0
        self._active_edge_ids = set()
        self._edge_states = ()
        self._spatial_index = SpatialIndex()
        self._edge_spatial_index = SpatialIndex()
        self._selected_nodes = []
        self._selected_edges = []
        self._selection_pending = False
        self._selection_unsettled = False
        self._selection_timer = QTimer(self)
        self._selection_timer.setSingleShot(True)
        self._selection_timer.timeout.connect(self._settle_selection)

        # 网格平铺纹理缓存（键：间距档位 / 颜色 / DPR）
        self._grid_tile_cache = None
        self._grid_tile_key = None

        # 交互状态
        self._panning = False
        self._pan_button = Qt.NoButton
        self._pan_start = QPointF()
        self._offset_start = QPointF()
        self._space_down = False
        self._rpress = None
        self._rpan = False
        self._drag = None          # (start_view, {node_id: start_scene_pos})
        self._drag_moved = False
        self._band = None          # (start_view, current_view)
        self._band_additive = False
        self._wire = None          # TempWire
        self._wire_src = None      # (node_id, Pin)
        self._wire_target = None   # (node_id, Pin)
        self._wire_edge = None     # 改接中的原始连线，松手前不改模型
        self._pending_wire = None  # 菜单创建后自动连接用
        # 视图手势（平移 / 滚轮缩放）中跳过的节点几何落位待补偿标记
        self._gesture_deferred = False
        self._gesture_visible_ids = None

        self._ui_active = True
        self._flow_timer = QTimer(self)
        # 流动虚线按固定步长推进，粗粒度定时器在部分桌面会持续慢于目标周期。
        self._flow_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._flow_timer.setInterval(50)
        self._flow_timer.timeout.connect(self._tick_flow)

        # 滚轮缩放手势标记：手势期间 RHI 代理节点位图按纹理缩放（不重建
        # 缓存），手势结束 150ms 后触发一次全量重建恢复清晰
        self._zooming = False
        self._zoom_window = None
        self._zoom_settle = QTimer(self)
        self._zoom_settle.setSingleShot(True)
        self._zoom_settle.setInterval(150)
        self._zoom_settle.timeout.connect(self._end_zoom_gesture)

        self._execution = ExecutionController(self)
        self._resize_preview = ResizePreview(
            self, on_settle=self._finish_resize_preview)
        self._preview_nodes = {}
        self._preview_flow = False
        self._preview_capturing = False

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(320, 240)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

        # RHI 视口与画布 1:1 重合，真实节点控件挂在其下。
        self._viewport = create_viewport(self)
        self._viewport.setGeometry(self.rect())
        self._viewport.show()

        graph.node_added.connect(self._on_node_added)
        graph.node_removed.connect(self._on_node_removed)
        graph._items_removed.connect(self._flush_removed_selection)
        graph.edge_added.connect(self._on_edge_added)
        graph.edge_reconnected.connect(self._on_edge_reconnected)
        graph.edge_removed.connect(self._on_edge_removed)
        graph.group_added.connect(self._on_group_added)
        graph.group_removed.connect(self._on_group_removed)
        # 绑定方法连接：receiver（本画布）销毁时 PySide 自动断连，
        # 单例信号上不会残留死对象包装（lambda 连接无法自动清理）
        ThemeManager.instance().theme_changed.connect(self._retheme)

        for node in graph.nodes():
            self._on_node_added(node)
        for edge in graph.edges():
            self._on_edge_added(edge)

    # ------------------------------------------------------------------
    # 公共 API
    # ------------------------------------------------------------------
    def add_node_at(self, type_name: str, scene_pos: QPointF) -> BlueprintNode:
        """经注册表创建节点并放置到场景坐标，返回 ``BlueprintNode``。

        按画布 ``owner`` 解析类型（「本 owner + 全局」范围）。

        示例::

            node = canvas.add_node_at("start", QPointF(80, 100))
        """
        node = NodeRegistry.instance().create(type_name, owner=self._owner)
        node.pos = QPointF(scene_pos)
        self.graph.add_node(node)
        return node

    def add_node(self, node: BlueprintNode, scene_pos: QPointF = None) -> BlueprintNode:
        """直接把既有 ``BlueprintNode`` 放入图（可选指定场景坐标）。"""
        if scene_pos is not None:
            node.pos = QPointF(scene_pos)
        self.graph.add_node(node)
        return node

    def set_zoom(self, z: float) -> None:
        """设置缩放（夹在 0.25–2.5），视图中心保持不变。"""
        z = max(ZOOM_MIN, min(ZOOM_MAX, float(z)))
        if abs(z - self._zoom) < 1e-6:
            return
        center_scene = self.view_to_scene(QPointF(self.width() / 2, self.height() / 2))
        self._zoom = z
        self._offset = QPointF(self.width() / 2, self.height() / 2) - center_scene * z
        self._update_view()
        # 程序化连续缩放同样按手势处理：期间节点缓存位图拉伸显示，
        # 停顿 150ms 后统一重建（避免每帧全量离屏重渲染）
        self._zooming = True
        self._zoom_settle.start()

    def zoom(self) -> float:
        """当前缩放系数。"""
        return self._zoom

    def iter_prepare_view(self, batch_size: int = 64):
        """按批准备当前视野内的原生引脚和可用的矢量缓存，返回进度迭代器。

        在 GUI 线程中按需迭代，每次返回（阶段、已处理数、该阶段总数）。
        阶段为 nodes 或 edges。调用方负责调度，可随时停止或关闭迭代器。
        图结构变化或画布销毁后停止，未完成的准备不影响正常显示。
        """
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("batch_size 必须为正整数")
        return self._prepare_view_batches(batch_size)

    def _prepare_view_batches(self, batch_size):
        if not isValid(self):
            return
        viewport = self._viewport
        revision = self.graph.revision
        ids = self._spatial_index.query(self._visible_scene_rect())
        prepare_node = getattr(viewport, "_prepare_node_commands", None)
        for start in range(0, len(ids), batch_size):
            if not isValid(self) or viewport is not self._viewport or revision != self.graph.revision:
                return
            group = ids[start:start + batch_size]
            for node_id in group:
                widget = self._node_widgets.get(node_id)
                if widget is not None:
                    widget._ensure_handles()
                    if prepare_node is not None:
                        prepare_node(widget)
            yield "nodes", start + len(group), len(ids)
        if (isValid(self) and viewport is self._viewport and revision == self.graph.revision
                and hasattr(viewport, "_prepare_edge_batches")):
            yield from viewport._prepare_edge_batches(batch_size)

    def center_on(self, node_id: str) -> None:
        """把视图中心对准某节点（缩放不变）。

        先结算遗留的视图手势（若位移 / 缩放手势被提前打断未结算，
        节点仍冻结于手势位图代理，直接落位会按新视图拉伸冻结位图）。
        """
        self._settle_view_gesture()
        node = self.graph.node(node_id)
        if node is None:
            return
        center = node.pos + QPointF(node.size.width() / 2, node.size.height() / 2)
        self._offset = QPointF(self.width() / 2, self.height() / 2) - center * self._zoom
        self._update_view()

    def search_nodes(self, query: str = "") -> list:
        """搜索当前图节点，返回模型节点列表。"""
        return self.graph.search_nodes(query)

    def focus_node(self, node_id: str, select: bool = True) -> bool:
        """将视图定位到节点，可选中该节点并返回是否找到。"""
        if self.graph.node(node_id) is None:
            return False
        self.center_on(node_id)
        if select:
            self.select_nodes([node_id])
        return True

    def align_nodes(self, mode: str, node_ids=None) -> bool:
        """按几何边界对齐节点，并作为一次操作写入撤销历史。

        ``mode`` 支持 ``left``、``right``、``top``、``bottom``、
        ``hcenter`` 和 ``vcenter``。未传 ``node_ids`` 时使用当前选中
        节点。对齐只读取节点几何信息，不触碰 ``properties`` 或边。
        返回值表示是否实际改变了节点位置。
        """
        mode = str(mode or "").strip().casefold()
        modes = {"left", "right", "top", "bottom", "hcenter", "vcenter"}
        if mode not in modes:
            raise ValueError(f"未知节点对齐模式: {mode!r}")

        if node_ids is None:
            ids = list(self._selected_nodes)
        else:
            if isinstance(node_ids, str):
                node_ids = [node_ids]
            ids = []
            for node_id in node_ids:
                node_id = str(node_id)
                if node_id in ids or self.graph.node(node_id) is None:
                    continue
                ids.append(node_id)
        nodes = [self.graph.node(node_id) for node_id in ids]
        if len(nodes) < 2:
            return False

        self._settle_view_gesture()
        left = min(node.pos.x() for node in nodes)
        top = min(node.pos.y() for node in nodes)
        right = max(node.pos.x() + node.size.width() for node in nodes)
        bottom = max(node.pos.y() + node.size.height() for node in nodes)
        hcenter = (left + right) / 2.0
        vcenter = (top + bottom) / 2.0
        before = {node.id: QPointF(node.pos) for node in nodes}
        after = {}
        for node in nodes:
            x, y = node.pos.x(), node.pos.y()
            if mode == "left":
                x = left
            elif mode == "right":
                x = right - node.size.width()
            elif mode == "top":
                y = top
            elif mode == "bottom":
                y = bottom - node.size.height()
            elif mode == "hcenter":
                x = hcenter - node.size.width() / 2.0
            else:
                y = vcenter - node.size.height() / 2.0
            position = QPointF(x, y)
            after[node.id] = position
            if position != node.pos:
                node.pos = position
                node.changed.emit()

        changed = self.graph.record_node_positions(before, after)
        if changed:
            self._update_view()
        return changed

    def visible_grid_size(self) -> float:
        """返回当前点阵的场景坐标间距，供宿主吸附到画布可见的网格。"""
        return self._grid_spacing() / self._zoom

    def snap_nodes(self, grid_size: float = 20.0, node_ids=None,
                   origin: QPointF = None) -> bool:
        """将节点左上角吸附到最近的场景网格位置。

        未传 ``node_ids`` 时使用当前选中节点。``origin`` 是网格原点，
        缺省为场景原点。吸附只读取节点位置，不触碰 ``properties`` 或边，
        每次实际移动作为一条撤销记录。返回值表示是否发生移动。
        """
        grid = float(grid_size)
        if not math.isfinite(grid) or grid <= 0.0:
            raise ValueError("grid_size 必须为有限正数")

        if node_ids is None:
            ids = list(self._selected_nodes)
        else:
            if isinstance(node_ids, str):
                node_ids = [node_ids]
            ids = []
            for node_id in node_ids:
                node_id = str(node_id)
                if node_id in ids or self.graph.node(node_id) is None:
                    continue
                ids.append(node_id)
        nodes = [self.graph.node(node_id) for node_id in ids]
        if not nodes:
            return False

        self._settle_view_gesture()
        grid_origin = QPointF() if origin is None else QPointF(origin)

        def snap(value: float, base: float) -> float:
            return base + math.floor((value - base) / grid + 0.5) * grid

        before = {node.id: QPointF(node.pos) for node in nodes}
        after = {
            node.id: QPointF(
                snap(node.pos.x(), grid_origin.x()),
                snap(node.pos.y(), grid_origin.y()),
            )
            for node in nodes
        }
        changed_nodes = []
        for node in nodes:
            position = after[node.id]
            if position == node.pos:
                continue
            node.pos = position
            changed_nodes.append(node)
        for node in changed_nodes:
            node.changed.emit()

        changed = self.graph.record_node_positions(before, after)
        if changed:
            self._update_view()
        return changed

    def group_nodes(self, node_ids=None, title: str = "",
                    group_id: str = None):
        """创建节点分组，未传 ID 时使用当前选中节点。"""
        ids = list(self._selected_nodes) if node_ids is None else node_ids
        if not ids:
            return None
        return self.graph.create_group(ids, title=title, group_id=group_id)

    def ungroup_nodes(self, group_id: str = None) -> bool:
        """解散分组，未传 ID 时要求当前选择属于同一分组。"""
        if group_id is None:
            groups = {
                group.id for node_id in self._selected_nodes
                for group in [self.graph.group_for_node(node_id)]
                if group is not None
            }
            if len(groups) != 1:
                return False
            group_id = next(iter(groups))
        return self.graph.remove_group(group_id)

    def group_bounds(self, group_id: str, padding: float = 20.0) -> QRectF:
        """返回分组节点外接矩形（含标题边距），空组返回空矩形。"""
        group = self.graph.group(group_id)
        if group is None:
            return QRectF()
        rect = None
        for node_id in group.node_ids:
            node = self.graph.node(node_id)
            if node is None:
                continue
            node_rect = QRectF(node.pos, node.size)
            rect = node_rect if rect is None else rect.united(node_rect)
        if rect is None:
            return QRectF()
        margin = max(0.0, float(padding))
        return rect.adjusted(-margin, -margin - 22.0, margin, margin)

    def _group_at_view(self, view_pos: QPointF):
        """命中组框空白区域时返回最上层分组 ID。"""
        scene_pos = self.view_to_scene(view_pos)
        for group in reversed(self.graph.groups()):
            rect = self.group_bounds(group.id)
            if not rect.contains(scene_pos):
                continue
            if any(
                QRectF(node.pos, node.size).contains(scene_pos)
                for node_id in group.node_ids
                for node in [self.graph.node(node_id)]
                if node is not None
            ):
                continue
            return group.id
        return None

    def move_group(self, group_id: str, delta: QPointF) -> bool:
        """按场景位移平移整组节点，并作为一次位置历史记录。"""
        group = self.graph.group(group_id)
        if group is None:
            return False
        nodes = [self.graph.node(node_id) for node_id in group.node_ids]
        nodes = [node for node in nodes if node is not None]
        delta = QPointF(delta)
        if not nodes or delta.isNull():
            return False

        self._settle_view_gesture()
        before = {node.id: QPointF(node.pos) for node in nodes}
        after = {
            node.id: QPointF(node.pos + delta)
            for node in nodes
        }
        for node in nodes:
            node.pos = after[node.id]
        for node in nodes:
            node.changed.emit()
        changed = self.graph.record_node_positions(before, after)
        if changed:
            self._update_view()
        return changed

    def fit_view(self) -> None:
        """适应视图：全部节点居中可见（含边距，缩放夹在合法范围）。

        复用 ``set_zoom`` 的手势防抖路径：缩放可能大幅变化，先置缩放
        手势标记（节点缓存位图按纹理拉伸显示，停顿 150ms 后统一按
        最终缩放重建），避免大量节点时单帧同步重建全部位图卡顿。
        """
        self._settle_view_gesture()
        nodes = self.graph.nodes()
        if not nodes:
            self._zoom = 1.0
            self._offset = QPointF(0.0, 0.0)
        else:
            rect = None
            for node in nodes:
                r = QRectF(node.pos, node.size)
                rect = r if rect is None else rect.united(r)
            margin = 60.0
            rect = rect.adjusted(-margin, -margin, margin, margin)
            vw, vh = max(1, self.width()), max(1, self.height())
            z = min(vw / max(rect.width(), 1.0), vh / max(rect.height(), 1.0))
            self._zoom = max(ZOOM_MIN, min(ZOOM_MAX, z))
            self._offset = (QPointF(vw / 2, vh / 2)
                            - rect.center() * self._zoom)
        self._update_view()
        self._zooming = True
        self._zoom_settle.start()

    def execution(self) -> ExecutionController:
        """返回运行指示控制器（画布持有唯一实例）。"""
        return self._execution

    # -- 部件访问 ---------------------------------------------------------
    def node_widget(self, node_id: str):
        """按节点 id 取 ``NodeWidget``，不存在返回 ``None``。"""
        return self._node_widgets.get(node_id)

    def edge_widget(self, edge_id: str):
        """按边 id 取 ``EdgeWidget``，不存在返回 ``None``。"""
        return self._edge_widgets.get(edge_id)

    def pin_scene_pos(self, node_id: str, pin_id: str, direction=None) -> QPointF:
        """引脚圆心的场景坐标（找不到时回退节点左上角）。

        参数:
            direction: 可选 ``PinDirection``；输入 / 输出同名 id 时必须
                指定（``EdgeWidget`` 与拖线逻辑均显式传入）。
        """
        widget = self._node_widgets.get(node_id)
        node = self.graph.node(node_id)
        if widget is not None and node is not None:
            pin = node.pin(pin_id, direction)
            if pin is not None:
                return node.pos + widget.pin_logical_center(pin)
        return QPointF(node.pos) if node is not None else QPointF()

    def selected_nodes(self) -> list:
        """当前选中节点 id 列表。"""
        return list(self._selected_nodes)

    def selected_edges(self) -> list:
        """当前选中边 id 列表。"""
        return list(self._selected_edges)

    # -- 坐标换算 ---------------------------------------------------------
    def scene_to_view(self, pt: QPointF) -> QPointF:
        """场景坐标 → 视图（控件）坐标。"""
        return pt * self._zoom + self._offset

    def view_to_scene(self, pt: QPointF) -> QPointF:
        """视图（控件）坐标 → 场景坐标。"""
        return (QPointF(pt) - self._offset) / self._zoom

    def _visible_scene_rect(self, margin: float = VIEW_CULL_MARGIN) -> QRectF:
        """返回当前视口对应的场景矩形，带有限的视图像素预取边距。"""
        margin = max(0.0, float(margin))
        view_rect = QRectF(self.rect()).adjusted(-margin, -margin, margin, margin)
        return QRectF(
            self.view_to_scene(view_rect.topLeft()),
            self.view_to_scene(view_rect.bottomRight()),
        ).normalized()

    def _node_in_visible_scene(self, node: BlueprintNode,
                               visible_scene: QRectF = None) -> bool:
        """判断节点逻辑矩形是否进入当前可见场景区域。"""
        if visible_scene is None:
            visible_scene = self._visible_scene_rect()
        return visible_scene.intersects(QRectF(node.pos, node.size))

    def _update_node_visibility(self, visible_scene: QRectF = None, *, node_ids=None) -> None:
        """按可见场景区域切换节点 QWidget，保留节点对象和模型状态。"""
        # 尺寸变化、模型通知或手势结算可能在两次输入之间改变可见范围。
        self._gesture_visible_ids = None
        if visible_scene is None:
            visible_scene = self._visible_scene_rect()
        ids = self._node_widgets if node_ids is None else node_ids
        for node_id in ids:
            widget = self._node_widgets.get(node_id)
            if widget is None:
                continue
            visible = self._node_in_visible_scene(widget.node, visible_scene)
            if widget.isHidden() == visible:
                widget.setVisible(visible)

    def _update_gesture_visibility(self) -> None:
        """大图平移和缩放时只切换出入预取区的控件，收尾仍按模型核对。"""
        if len(self._node_widgets) < 64:
            self._update_node_visibility()
            return
        previous = self._gesture_visible_ids
        if previous is None:
            previous = {nid for nid, widget in self._node_widgets.items()
                        if not widget.isHidden()}
        visible = set(self._spatial_index.query(self._visible_scene_rect()))
        self._gesture_visible_ids = visible
        for nid in previous ^ visible:
            widget = self._node_widgets.get(nid)
            if widget is not None:
                widget.setVisible(nid in visible)

    # -- 序列化 -----------------------------------------------------------
    def to_dict(self) -> dict:
        """序列化整张图与视图状态：``{"graph": ..., "view": {...}}``。"""
        return {
            "graph": self.graph.to_dict(),
            "view": {
                "zoom": self._zoom,
                "offset": [self._offset.x(), self._offset.y()],
            },
        }

    def from_dict(self, data: dict) -> None:
        """从 ``to_dict`` 结果恢复：重建节点 / 边并还原 zoom 与 offset。"""
        if not isinstance(data, dict):
            raise ValueError("蓝图文件需要对象")
        loaded = BlueprintGraph.from_dict(data.get("graph", data))
        view = data.get("view", {})
        if not isinstance(view, dict):
            raise ValueError("视图状态需要对象")
        try:
            zoom = float(view.get("zoom", 1.0))
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError("缩放比例需要有限数值") from exc
        if not math.isfinite(zoom):
            raise ValueError("缩放比例需要有限数值")
        zoom = max(ZOOM_MIN, min(ZOOM_MAX, zoom))
        offset = QPointF(*_pair(view.get("offset", [0.0, 0.0]), "视图偏移"))
        for node in loaded.nodes():
            # QWidget.setGeometry 需要有符号 int 坐标。
            pos = node.pos * zoom + offset
            if max(abs(pos.x()), abs(pos.y())) > 2**31 - 1:
                raise ValueError(f"节点坐标超出可显示范围: {node.id}")
            if node.accent and not node.accent.startswith(("#", "rgb")):
                try:
                    T(f"color.{node.accent}")
                except KeyError as exc:
                    raise ValueError(f"未知节点强调色: {node.accent}") from exc
        # 完成验证后才改变当前选择、历史和图形。失败时可继续原有编辑。
        self._cancel_drag()
        self._cancel_wire()
        self._pending_wire = None
        self._stop_view_input()
        self.clear_selection()
        self._execution.reset()
        self.graph.clear()
        self._zoom, self._offset = zoom, offset
        for node in loaded.nodes():
            self.graph.add_node(node)
        for edge in loaded.edges():
            self.graph._add_edge_raw(edge)
        for group in loaded.groups():
            self.graph._add_group_raw(group)
        self.graph.clear_history()
        self._update_view()

    # ------------------------------------------------------------------
    # 图信号 → 界面同步
    # ------------------------------------------------------------------
    def _on_node_added(self, node: BlueprintNode) -> None:
        widget = NodeWidget(
            node,
            self._viewport,
            owner=self._owner,
            visual_registry=self._visual_registry,
        )
        widget.installEventFilter(self)
        if widget._body is not None:
            widget._body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        widget.apply_view(self.scene_to_view(node.pos), self._zoom)
        self._spatial_index.insert(
            node.id, QRectF(node.pos, node.size))
        self._node_widgets[node.id] = widget
        self._stack_order += 1
        widget._stack_order = self._stack_order
        self._update_node_visibility(node_ids=(node.id,))
        self.update()

    def _on_node_removed(self, node_id: str) -> None:
        if (self._rpress is not None and self._rpress[1] is not None
                and self._rpress[1] is self._node_widgets.get(node_id)):
            self._stop_view_input()
        if any(item is not None and item[0] == node_id
               for item in (self._wire_src, self._wire_target)):
            self._cancel_wire()
        if self._pending_wire is not None and self._pending_wire[0] == node_id:
            self._pending_wire = None
        if self._drag is not None and node_id in self._drag[1]:
            # 图模型保存着刚移除的节点供撤销，先还原其未提交的位移。
            if node_id in self._selected_nodes:
                self._selection_pending = True
            self._cancel_drag()
        self._spatial_index.remove(node_id)
        if self._gesture_visible_ids is not None:
            self._gesture_visible_ids.discard(node_id)
        widget = self._node_widgets.pop(node_id, None)
        if widget is not None:
            widget.removeEventFilter(self)
            self._execution._discard_node(widget.node)
            widget.release_visual()
            widget.hide()
            widget.deleteLater()
        if node_id in self._selected_nodes:
            self._selected_nodes.remove(node_id)
            self._selection_pending = True
            if not self.graph._removal_depth:
                self._flush_removed_selection()
        self.update()

    def _flush_removed_selection(self) -> None:
        if self._selection_pending:
            self._selection_pending = False
            self._notify_selection()
        else:
            self._settle_selection()

    def _on_edge_added(self, edge) -> None:
        widget = EdgeWidget(self, edge, self)
        self._edge_order += 1
        widget._draw_order = self._edge_order
        self._edge_widgets[edge.id] = widget
        self._edge_spatial_index.insert(edge.id, widget.bounding_rect())
        self._execution._refresh_path()
        self.edge_created.emit(edge)
        self.update()

    def _on_edge_reconnected(self, edge) -> None:
        if self._wire_edge is edge:
            self._cancel_wire()
        widget = self._edge_widgets[edge.id]
        widget.invalidate_color()
        self._edge_spatial_index.update(edge.id, widget.bounding_rect())
        self._execution._refresh_path()
        self.edge_reconnected.emit(edge)
        self.update()

    def _on_edge_removed(self, edge_id: str) -> None:
        if self._wire_edge is not None and self._wire_edge.id == edge_id:
            self._cancel_wire()
        self._edge_spatial_index.remove(edge_id)
        widget = self._edge_widgets.pop(edge_id, None)
        if edge_id in self._active_edge_ids:
            self._active_edge_ids.remove(edge_id)
            self._edge_states = None
        if widget is not None:
            widget.deleteLater()
        if edge_id in self._selected_edges:
            self._selected_edges.remove(edge_id)
            self._selection_pending = True
            if not self.graph._removal_depth:
                self._flush_removed_selection()
        self._execution._refresh_path()
        self.edge_removed.emit(edge_id)
        self.update()

    def _on_group_added(self, _group) -> None:
        self.update()

    def _on_group_removed(self, _group_id: str) -> None:
        self.update()

    def _node_layout_changed(self, node_widget: NodeWidget) -> None:
        """节点尺寸变化（属性 / 引脚变化）后重新落位。"""
        if self._node_widgets.get(node_widget.node.id) is not node_widget:
            return
        for endpoint in (self._wire_src, self._wire_target):
            if endpoint is not None and endpoint[0] == node_widget.node.id:
                pin = endpoint[1]
                if node_widget.node.pin(pin.id, pin.direction) is not pin:
                    self._cancel_wire()
                    break
        node_widget.apply_view(self.scene_to_view(node_widget.node.pos), self._zoom)
        self._spatial_index.update(
            node_widget.node.id,
            QRectF(node_widget.node.pos, node_widget.node.size),
        )
        self._refresh_edge_spatial_index(node_widget.node.id)
        self._update_node_visibility(node_ids=(node_widget.node.id,))

    def _refresh_edge_spatial_index(self, node_id: str) -> None:
        """更新与节点相连的边索引，保持场景几何查询准确。"""
        for edge in self.graph.edges_of(str(node_id)):
            widget = self._edge_widgets.get(edge.id)
            if widget is not None:
                self._edge_spatial_index.update(
                    edge.id, widget.bounding_rect())

    def _retheme(self) -> None:
        self._settle_view_gesture()
        for widget in self._node_widgets.values():
            widget.refresh_theme()
        # 边基础色按引脚类型惰性缓存，主题切换后须失效重建（实时取色）
        for ew in self._edge_widgets.values():
            ew.invalidate_color()
        self._update_view()

    def _place_view_node(self, widget: NodeWidget) -> QRectF:
        """视图平移不改变场景索引，位置或布局变化时同步节点与边。"""
        node = widget.node
        previous = widget._placed_rev
        widget.apply_view(self.scene_to_view(node.pos), self._zoom)
        bounds = QRectF(node.pos, node.size)
        moved = not self._spatial_index._matches(node.id, bounds)
        if moved:
            self._spatial_index.update(node.id, bounds)
        if moved or widget._layout_rev != previous:
            self._refresh_edge_spatial_index(node.id)
        return bounds

    def _update_view(self) -> None:
        self._gesture_visible_ids = None
        visible_scene = self._visible_scene_rect()
        changes = []
        for widget in self._node_widgets.values():
            bounds = self._place_view_node(widget)
            visible = visible_scene.intersects(bounds)
            if widget.isHidden() == visible:
                changes.append((widget, visible))
        # 所有节点就位后才派发显隐事件，避免显示回调拿到半更新的几何。
        for widget, visible in changes:
            widget.setVisible(visible)
        self.update()

    def _view_changed(self, gesture: bool = False) -> None:
        """视图变换（zoom / offset 变化）后的界面同步。

        ``gesture=True``（平移拖拽 / 滚轮缩放进行中）且视口支持节点位图
        代理时：跳过**全部**节点的逐帧几何落位，仅重绘视口——节点由视口
        按场景坐标实时绘制缓存位图，视觉不受控件几何滞后影响。带可见
        自定义体的节点在手势开始时被临时切换为位图代理
        （``NodeWidget.begin_gesture_proxy``）：实测 RHI视口上逐帧对
        真实子控件树做落位 + 重绘的合成开销极高（最大化窗口 11 节点
        约 76ms/帧，切换后约 15ms/帧）。被跳过的几何与真实控件在手势
        结束时由 ``_settle_view_gesture`` 统一补偿恢复。
        """
        if gesture and getattr(self._viewport, "supports_node_proxy", False):
            if getattr(self._viewport, "live_node_children", False):
                for widget in self._node_widgets.values():
                    if widget._body is not None or widget.node.status == "running":
                        self._place_view_node(widget)
            elif not self._gesture_deferred:
                for widget in self._node_widgets.values():
                    widget.begin_gesture_proxy()
            self._gesture_deferred = True
            self._update_gesture_visibility()
            self.update()
            return
        self._update_view()

    def _settle_view_gesture(self) -> None:
        """视图手势结束（平移释放 / 缩放防抖到点）：恢复真实控件并补偿几何落位。"""
        if self._gesture_deferred:
            self._gesture_deferred = False
            for widget in self._node_widgets.values():
                widget.end_gesture_proxy()
            self._update_view()

    # ------------------------------------------------------------------
    # 选择
    # ------------------------------------------------------------------
    def _set_selection(self, node_ids, edge_ids) -> None:
        """按传入顺序保留有效 ID，只切换差集并在操作完成后通知一次。"""
        nodes = dict.fromkeys(nid for nid in node_ids if nid in self._node_widgets)
        edges = dict.fromkeys(eid for eid in edge_ids if eid in self._edge_widgets)
        next_nodes, next_edges = list(nodes), list(edges)
        if next_nodes == self._selected_nodes and next_edges == self._selected_edges:
            return
        for nid in nodes.keys() ^ set(self._selected_nodes):
            widget = self._node_widgets.get(nid)
            if widget is not None:
                widget.set_selected(nid in nodes)
        for eid in edges.keys() ^ set(self._selected_edges):
            edge = self._edge_widgets.get(eid)
            if edge is not None:
                edge.selected = eid in edges
        self._selected_nodes = next_nodes
        self._selected_edges = next_edges
        self._notify_selection()
        self.update()

    def _notify_selection(self) -> None:
        self._selection_timer.stop()
        self._selection_unsettled = True
        self.selection_changed.emit(self.selected_nodes())
        self._settle_selection()

    def _settle_selection(self) -> None:
        # 按下至松手期间只保留一次通知，不缓存对象或过时的节点列表。
        if (self._selection_unsettled and self._drag is None
                and not self._selection_timer.isActive()
                and not self._selection_pending and not self.graph._removal_depth):
            self._selection_unsettled = False
            self.selection_settled.emit(self.selected_nodes())

    def clear_selection(self) -> None:
        """清空节点与边的选中态。"""
        if self._selected_nodes or self._selected_edges:
            self._set_selection((), ())

    def select_nodes(self, node_ids, additive: bool = False) -> None:
        """选中节点（``additive`` 为 Ctrl 语义：并入现有选择）。"""
        if additive:
            self._set_selection([*self._selected_nodes, *node_ids], self._selected_edges)
        else:
            self._set_selection(node_ids, ())

    def toggle_node_selected(self, node_id: str) -> None:
        """Ctrl 点选：切换单个节点的选中态。"""
        nodes = list(self._selected_nodes)
        if node_id in nodes:
            nodes.remove(node_id)
        else:
            nodes.append(node_id)
        self._set_selection(nodes, self._selected_edges)

    def _select_edge(self, edge_id: str, additive: bool) -> None:
        if additive:
            self._set_selection(self._selected_nodes, [*self._selected_edges, edge_id])
        else:
            self._set_selection((), (edge_id,))

    # ------------------------------------------------------------------
    # 事件过滤（节点控件 / 引脚热区）
    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):
        etype = event.type()
        if etype == QEvent.ChildAdded and isinstance(obj, NodeWidget):
            # 拖动中若宿主插入控件，必须在首次显示之前恢复原生绘制。
            obj._resume_drag_updates()
            return False
        # 回收画布时，节点和引脚可能在 Python 属性清空后才收到隐藏或销毁事件。
        if etype not in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                         QEvent.MouseMove, QEvent.MouseButtonDblClick):
            return False
        if not hasattr(self, "_zoom_window"):
            return False
        if obj is self._zoom_window:
            if etype in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
                # 在 Qt 按子控件几何命中之前恢复节点和引脚的实际位置。
                self._end_zoom_gesture()
            return False
        if etype == QEvent.MouseButtonDblClick:
            return False
        if isinstance(obj, (PinHandle, NodeWidget)):
            if etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                # 上层节点的外半个引脚可能盖在下层节点或其热区上。
                node = obj.node_widget if isinstance(obj, PinHandle) else obj
                handle = self._pin_dot_at(self.view_pos_of_event(obj, event), node._stack_order)
                if handle is None and isinstance(obj, PinHandle):
                    handle = obj
                if handle is not None:
                    self._begin_wire(handle, reconnect=bool(event.modifiers() & Qt.ShiftModifier))
                    return True
            if self._wire is not None:
                if etype == QEvent.MouseMove:
                    self._update_wire(self.view_pos_of_event(obj, event))
                    return True
                if etype == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                    self._finish_wire(self.view_pos_of_event(obj, event))
                    return True
            if isinstance(obj, PinHandle):
                return False
        if isinstance(obj, NodeWidget):
            if etype == QEvent.MouseButtonPress:
                view_pos = self.view_pos_of_event(obj, event)
                if event.button() == Qt.LeftButton:
                    self._node_press(obj, view_pos, event.modifiers())
                    return True
                if event.button() == Qt.RightButton:
                    self._rpress = (view_pos, obj)
                    self._rpan = False
                    self._pan_start = QPointF(view_pos)
                    self._offset_start = QPointF(self._offset)
                    return True
            if etype == QEvent.MouseMove:
                view_pos = self.view_pos_of_event(obj, event)
                if self._rpress is not None and not event.buttons() & Qt.RightButton:
                    self._stop_view_input()
                    return True
                if self._drag is not None:
                    self._continue_drag(view_pos, event.buttons())
                    return True
                if self._rpress is not None and event.buttons() & Qt.RightButton:
                    # 节点上右键拖拽平移：与空画布右键拖拽行为一致
                    # （位移阈值判拖 / 换光标 / 同步 offset / 手势防抖）
                    start, _target = self._rpress
                    if (QPointF(view_pos) - start).manhattanLength() > CLICK_TOL:
                        self._rpan = True
                        self.setCursor(Qt.ClosedHandCursor)
                    if self._rpan:
                        self._offset = self._offset_start + (QPointF(view_pos) - self._pan_start)
                        self._view_changed(gesture=True)
                    return True
            if etype == QEvent.MouseButtonRelease:
                view_pos = self.view_pos_of_event(obj, event)
                if event.button() == Qt.LeftButton and self._drag is not None:
                    self._end_drag(view_pos)
                    return True
                if event.button() == Qt.RightButton and self._rpress is not None:
                    target_node = self._rpress[1]
                    if not self._finish_right_press(view_pos) and target_node is obj:
                        self._open_node_menu(obj, event.globalPosition().toPoint())
                    return True
        return False

    def view_pos_of_event(self, obj, event) -> QPointF:
        """把子控件上的事件坐标换算为画布视图坐标。"""
        # 小数缩放下，按下和移动若分别取整会把不足阈值的移动误判为拖动。
        return obj.mapTo(self, event.position())

    # -- 节点拖动 ---------------------------------------------------------
    def _node_press(self, widget: NodeWidget, view_pos: QPointF, modifiers) -> None:
        if self._drag is not None:
            self._cancel_drag()
        self.setFocus(Qt.MouseFocusReason)
        nid = widget.node.id
        additive = bool(modifiers & Qt.ControlModifier)
        if additive and nid in self._selected_nodes:
            self.toggle_node_selected(nid)
            return
        if nid in self._selected_nodes:
            self._begin_node_drag(view_pos, self._selected_nodes)
        else:
            ids = [*self._selected_nodes, nid] if additive else [nid]
            self._begin_node_drag(view_pos, ids)
            self.select_nodes([nid], additive=additive)

    def _begin_node_drag(self, view_pos, node_ids) -> bool:
        # 在发出选区通知之前登记手势。宿主可能在同步回调中移除节点。
        starts = {nid: QPointF(node.pos) for nid in node_ids
                  if (node := self.graph.node(nid)) is not None}
        if not starts:
            return False
        self._selection_timer.stop()
        self._drag = (QPointF(view_pos), starts)
        self._drag_moved = False
        return True

    def _continue_drag(self, view_pos: QPointF, buttons) -> None:
        # 窗口外松手可能丢失释放事件，下一次无按键移动不能继续带着节点走。
        if buttons & Qt.LeftButton:
            self._drag_to(view_pos)
        else:
            self._end_drag()

    def _cancel_drag(self) -> None:
        """放弃尚未提交的整组位移，同时恢复模型、输入热区和边索引。"""
        if self._drag is None:
            return
        _, starts = self._drag
        self._drag = None
        if not self._drag_moved:
            self._settle_selection()
            return
        self._drag_moved = False
        for nid, start in starts.items():
            widget = self._node_widgets.get(nid)
            if widget is None:
                continue
            widget.node.pos = QPointF(start)
            widget.end_gesture_proxy()
            point = self.scene_to_view(start)
            widget.move(int(point.x()), int(point.y()))
            widget._resume_drag_updates()
            self._spatial_index.update(nid, QRectF(start, widget.node.size))
        for nid in starts:
            self._refresh_edge_spatial_index(nid)
        self._update_node_visibility(node_ids=starts)
        self.update()
        self._settle_selection()

    def _drag_to(self, view_pos: QPointF) -> None:
        start_view, starts = self._drag
        delta = (QPointF(view_pos) - start_view) / self._zoom
        live_children = getattr(self._viewport, "live_node_children", False)
        if not self._drag_moved and delta.manhattanLength() * self._zoom < 2.0:
            return
        if self._drag_moved:
            if all(node is None or node.pos == start_pos + delta
                   for nid, start_pos in starts.items()
                   for node in (self.graph.node(nid),)):
                return
        else:
            # 只在真正开始移动时调整一次层级。保持组内原有顺序，
            # QWidget、显式快照的命中顺序和直接 Canvas 使用同一叠放次序。
            moving = [self._node_widgets[nid] for nid in starts if nid in self._node_widgets]
            for widget in sorted(moving, key=lambda item: item._stack_order):
                nid = widget.node.id
                self._node_widgets.pop(nid)
                self._node_widgets[nid] = widget
                self._stack_order += 1
                widget._stack_order = self._stack_order
                if live_children:
                    # 透明输入层置顶也会触发窗口重绘。在首次改变层级之前
                    # 暂停普通节点刷新，保留真实正文、运行指示器和宿主控件。
                    widget._pause_drag_updates()
                widget.raise_()
        self._drag_moved = True
        defer = bool(getattr(self._viewport, "supports_node_proxy", False))
        # 受影响边（两端任一在被拖节点上）的旧包围盒仅软件模式的局部
        # 重绘需要；RHI代理模式整幅重绘，跳过该统计开销
        affected = {}
        old_rects = []
        for nid in starts:
            for edge in self.graph.edges_of(nid):
                widget = self._edge_widgets.get(edge.id)
                if widget is not None:
                    affected[edge.id] = widget
        if not defer:
            old_rects = [ew.bounding_rect() for ew in affected.values()]
            old_rects.extend(self._drag_decoration_rects(starts))
        for nid, start_pos in starts.items():
            node = self.graph.node(nid)
            if node is None:
                continue
            node.pos = start_pos + delta
            w = self._node_widgets.get(nid)
            if w is not None and live_children:
                # 直接 Canvas 不消费手势位图。仅平移真实子控件的容器，
                # 不重排布局，不抓图或隐藏自定义节点体与运行指示器。
                point = self.scene_to_view(node.pos)
                w.move(int(point.x()), int(point.y()))
            elif w is not None and defer:
                w.begin_gesture_proxy()
            elif w is not None:
                w.apply_view(self.scene_to_view(node.pos), self._zoom)
            self._spatial_index.update(
                nid, QRectF(node.pos, node.size))
        # 多选时先写完所有位置再更新连线，两端读取同一帧的几何。
        for edge_id, widget in affected.items():
            self._edge_spatial_index.update(edge_id, widget.bounding_rect())
        # 多选拖动时允许原本在视口外的自定义体进入，单个节点不在
        # 按下期间隐藏，保留 Qt 的鼠标抓取直到松手。
        if len(starts) > 1:
            visible_scene = self._visible_scene_rect()
            for nid in starts:
                widget = self._node_widgets.get(nid)
                if (widget is not None and widget.isHidden()
                        and self._node_in_visible_scene(widget.node, visible_scene)):
                    widget.show()
        if defer:
            self.update()
        else:
            old_rects.extend(ew.bounding_rect() for ew in affected.values())
            old_rects.extend(self._drag_decoration_rects(starts))
            self._update_scene_rects(old_rects)

    def _drag_decoration_rects(self, starts):
        """软件视口还需擦除旧选中光晕与随节点移动的组框。"""
        shadow = ThemeManager.instance().tokens["shadow.md"]
        pad = (float(shadow["blur"]) + max(map(abs, shadow["offset"]))) / self._zoom
        for nid in starts:
            node = self.graph.node(nid)
            if node is not None:
                yield QRectF(node.pos, node.size).adjusted(-pad, -pad, pad, pad)
        for group in self.graph.groups():
            if any(nid in starts for nid in group.node_ids):
                yield self.group_bounds(group.id)

    def _end_drag(self, view_pos: QPointF | None = None) -> None:
        # 系统可能合并最后一批移动事件。把松手坐标纳入同一条撤销记录。
        if view_pos is not None:
            self._drag_to(view_pos)
        _, starts = self._drag
        self._drag = None
        if not self._drag_moved:
            self._settle_selection()
            return
        self._drag_moved = False
        # 节点拖动不改变视图或控件尺寸。只恢复被拖动的代理控件和
        # 引脚热区，避免在松手时对整张图重排布局和重建空间索引。
        after = {}
        for nid in starts:
            widget = self._node_widgets.get(nid)
            if widget is None:
                continue
            after[nid] = QPointF(widget.node.pos)
            widget.end_gesture_proxy()
            point = self.scene_to_view(widget.node.pos)
            widget.move(int(point.x()), int(point.y()))
            widget._resume_drag_updates()
        self._update_node_visibility(node_ids=after)
        finish = getattr(self._viewport, "finish_node_drag", None)
        if finish is not None:
            finish(starts)
        if self.graph.record_node_positions(starts, after):
            for nid, position in after.items():
                self.node_moved.emit(nid, QPointF(position))
            if (self._selection_unsettled and self._drag is None and self._ui_active
                    and self._viewport.isVisible() and finish is not None):
                # 默认视口在同步落点并提交后将计时器改为下一轮派发。
                # 窗口被遮挡、设备重建等情况可能没有提交，保留有界等待。
                self._selection_timer.start(80)
        self._settle_selection()

    # ------------------------------------------------------------------
    # 连线（引脚拖拽）
    # ------------------------------------------------------------------
    def _pin_dot_at(self, view_pos: QPointF, above: int = -1) -> PinHandle | None:
        """补足被父控件矩形裁掉的引脚圆点，优先命中最上层可见节点。"""
        if above == self._stack_order:
            return None
        point = self.view_to_scene(view_pos)
        # 空间索引只计有面积的相交，粗筛需包含恰好相切的外沿。
        radius = PIN_DOT_R + 1e-6
        probe = QRectF(point, point).adjusted(-radius, -radius, radius, radius)
        result = None
        for nid in self._spatial_index.query(probe):
            widget = self._node_widgets.get(nid)
            if (widget is None or widget._stack_order <= above
                    or not widget.isVisibleTo(self) or not widget.isEnabled()):
                continue
            local = point - widget.node.pos
            pins = widget.node.inputs if local.x() < radius else widget.node.outputs
            for pin in pins:
                delta = widget.pin_logical_center(pin) - local
                if QPointF.dotProduct(delta, delta) <= PIN_DOT_R * PIN_DOT_R:
                    handle = widget.pin_widget(pin.id, pin.direction)
                    if handle is not None and handle.isVisibleTo(self) and handle.isEnabled():
                        result = handle
                        above = widget._stack_order
                    break
        return result

    def _reconnect_candidate(self, node_id, pin):
        """多条边共用引脚时只允许改接唯一选中的那条边。"""
        if pin.direction is PinDirection.Input:
            edges = [e for e in self.graph.edges_of(node_id)
                     if e.to_node == node_id and e.to_pin == pin.id]
        else:
            edges = [e for e in self.graph.edges_of(node_id)
                     if e.from_node == node_id and e.from_pin == pin.id]
        if len(edges) > 1:
            edges = [e for e in edges if e.id in self._selected_edges]
        return edges[0] if len(edges) == 1 else None

    def _begin_wire(self, handle: PinHandle, *, reconnect=False) -> None:
        self._cancel_wire()
        self.setFocus(Qt.MouseFocusReason)
        pin = handle.pin
        node = handle.node_widget.node
        if reconnect:
            edge = self._reconnect_candidate(node.id, pin)
            if edge is None:
                return
            if pin.direction is PinDirection.Input:
                node = self.graph.node(edge.from_node)
                pin = node.pin(edge.from_pin, PinDirection.Output) if node else None
            else:
                node = self.graph.node(edge.to_node)
                pin = node.pin(edge.to_pin, PinDirection.Input) if node else None
            if pin is None:
                return
            self._wire_edge = edge
        start = self.pin_scene_pos(node.id, pin.id, pin.direction)
        self._wire = TempWire(start, pin.data_type, parent=self)
        self._wire.reverse = pin.direction is PinDirection.Input
        self._wire.set_end(handle.scene_center())
        self._wire_src = (node.id, pin)
        self._wire_target = None
        self._update_scene_rects([self._wire_scene_rect(self._wire)])

    def _wire_scene_rect(self, wire: TempWire) -> QRectF:
        """临时线（含端点小圆点与描边余量）的场景包围盒。"""
        r = wire.path().boundingRect()
        return r.adjusted(-12.0, -12.0, 12.0, 12.0)

    def _wire_ring_rect(self, target) -> QRectF:
        """磁吸高亮圈的场景包围盒（无目标时返回空矩形）。"""
        if target is None:
            return QRectF()
        nid, pin = target
        c = self.pin_scene_pos(nid, pin.id, pin.direction)
        return QRectF(c - QPointF(12.0, 12.0), QSizeF(24.0, 24.0))

    def _update_wire(self, view_pos: QPointF) -> None:
        old_rects = [self._wire_scene_rect(self._wire),
                     self._wire_ring_rect(self._wire_target)]
        scene_pt = self.view_to_scene(view_pos)
        self._wire.set_end(scene_pt)
        self._wire_target = self._find_compatible_pin(scene_pt)
        self._wire.magnet = self._wire_target is not None
        if self._wire_target is not None:
            nid, pin = self._wire_target
            self._wire.set_end(self.pin_scene_pos(nid, pin.id, pin.direction))
        self._update_scene_rects(
            old_rects + [self._wire_scene_rect(self._wire),
                         self._wire_ring_rect(self._wire_target)])

    def _find_compatible_pin(self, scene_pt: QPointF):
        """在磁吸半径内找最近的兼容引脚（方向相反 + 类型兼容 + 非本节点）。

        先用节点场景矩形对探测半径做粗筛，跳过远处节点的逐引脚计算。
        """
        src_nid, src_pin = self._wire_src
        want_dir = (PinDirection.Input if src_pin.direction is PinDirection.Output
                    else PinDirection.Output)
        radius = MAGNET_R / self._zoom
        probe = QRectF(scene_pt, scene_pt).adjusted(-radius, -radius, radius, radius)
        best = None
        best_d = radius
        for nid in self._spatial_index.query(probe):
            widget = self._node_widgets.get(nid)
            if widget is None:
                continue
            if nid == src_nid:
                continue
            if not probe.intersects(QRectF(widget.node.pos, widget.node.size)):
                continue
            pins = widget.node.inputs if want_dir is PinDirection.Input else widget.node.outputs
            for pin in pins:
                if src_pin.direction is PinDirection.Output:
                    ok = types_compatible(src_pin.data_type, pin.data_type)
                else:
                    ok = types_compatible(pin.data_type, src_pin.data_type)
                if not ok:
                    continue
                c = self.pin_scene_pos(nid, pin.id, pin.direction)
                d = (c - scene_pt).manhattanLength()
                if d < best_d:
                    if self._wire_edge is not None:
                        endpoints = ((src_nid, src_pin.id, nid, pin.id)
                                     if want_dir is PinDirection.Input else
                                     (nid, pin.id, src_nid, src_pin.id))
                        if self.graph._replacement_edges(
                                *endpoints, ignore_id=self._wire_edge.id) is None:
                            continue
                    best = (nid, pin)
                    best_d = d
        return best

    def _cancel_wire(self) -> None:
        if self._wire is None:
            return
        dirty = [self._wire_scene_rect(self._wire), self._wire_ring_rect(self._wire_target)]
        self._wire.deleteLater()
        self._wire = self._wire_src = self._wire_target = self._wire_edge = None
        self._update_scene_rects(dirty)

    def _finish_wire(self, view_pos: QPointF) -> None:
        src_nid, src_pin = self._wire_src
        edge = self._wire_edge
        target = self._find_compatible_pin(self.view_to_scene(view_pos))
        self._cancel_wire()
        if target is not None:
            tgt_nid, tgt_pin = target
            if edge is not None:
                if src_pin.direction is PinDirection.Output:
                    self.graph.reconnect_edge(edge.id, to_node=tgt_nid, to_pin=tgt_pin.id)
                else:
                    self.graph.reconnect_edge(edge.id, from_node=tgt_nid, from_pin=tgt_pin.id)
            elif src_pin.direction is PinDirection.Output:
                self.graph.add_edge(src_nid, src_pin.id, tgt_nid, tgt_pin.id)
            else:
                self.graph.add_edge(tgt_nid, tgt_pin.id, src_nid, src_pin.id)
        elif edge is None:
            # 拖到空白松开：弹创建菜单，创建后自动连接（UE5 行为）
            scene_pt = self.view_to_scene(view_pos)
            self._pending_wire = (src_nid, src_pin, scene_pt)
            menu = NodeCreationMenu(self, owner=self._owner)
            want_dir = (PinDirection.Input if src_pin.direction is PinDirection.Output
                        else PinDirection.Output)
            menu.type_chosen.connect(self._create_node_for_wire)
            menu.popup_at(self.mapToGlobal(QPoint(int(view_pos.x()), int(view_pos.y()))),
                          compatible=(want_dir, src_pin.data_type))

    def _create_node_for_wire(self, type_name: str) -> None:
        """拖线松开菜单回调：创建节点并自动连接对应引脚。"""
        pending = self._pending_wire
        self._pending_wire = None
        if pending is None:
            return
        src_nid, src_pin, scene_pt = pending
        node = self.add_node_at(type_name, scene_pt)
        want_dir = (PinDirection.Input if src_pin.direction is PinDirection.Output
                    else PinDirection.Output)
        pins = node.inputs if want_dir is PinDirection.Input else node.outputs
        for pin in pins:
            if src_pin.direction is PinDirection.Output:
                ok = types_compatible(src_pin.data_type, pin.data_type)
            else:
                ok = types_compatible(pin.data_type, src_pin.data_type)
            if not ok:
                continue
            if src_pin.direction is PinDirection.Output:
                self.graph.add_edge(src_nid, src_pin.id, node.id, pin.id)
            else:
                self.graph.add_edge(node.id, pin.id, src_nid, src_pin.id)
            break

    # ------------------------------------------------------------------
    # 画布鼠标事件（空白区）
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if self._panning or self._rpress is not None or self._band is not None:
            # 第二个按键不能覆盖现有手势的起点。原按钮已经松开则先清理。
            active = (self._pan_button if self._panning else
                      Qt.RightButton if self._rpress is not None else Qt.LeftButton)
            if event.button() != active and event.buttons() & active:
                return
            self._stop_view_input()
        pos = QPointF(event.position())
        if event.button() == Qt.MiddleButton:
            self._start_pan(pos, Qt.MiddleButton)
            return
        if event.button() == Qt.LeftButton:
            if self._space_down:
                self._start_pan(pos, Qt.LeftButton)
                return
            handle = self._pin_dot_at(pos)
            if handle is not None:
                self._begin_wire(handle, reconnect=bool(event.modifiers() & Qt.ShiftModifier))
                return
            hit = self._edge_at(self.view_to_scene(pos))
            if hit is not None:
                self._select_edge(hit, bool(event.modifiers() & Qt.ControlModifier))
                return
            group_id = self._group_at_view(pos)
            if group_id is not None:
                group = self.graph.group(group_id)
                if self._begin_node_drag(pos, group.node_ids):
                    self.select_nodes(
                        group.node_ids,
                        additive=bool(event.modifiers() & Qt.ControlModifier),
                    )
                    return
            self._band = (pos, pos)
            self._band_additive = bool(event.modifiers() & Qt.ControlModifier)
            if not self._band_additive:
                self.clear_selection()
            self.update()
            return
        if event.button() == Qt.RightButton:
            self._rpress = (pos, None)
            self._rpan = False
            self._pan_start = QPointF(pos)
            self._offset_start = QPointF(self._offset)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        pos = QPointF(event.position())
        if self._wire is not None:
            # 拖线中：某些平台事件直接投递到画布而非引脚热区
            self._update_wire(pos)
            return
        if self._panning:
            if not event.buttons() & self._pan_button:
                self._stop_view_input()
                return
            self._offset = self._offset_start + (pos - self._pan_start)
            self._view_changed(gesture=True)
            return
        if self._rpress is not None:
            if not event.buttons() & Qt.RightButton:
                self._stop_view_input()
                return
            start, _target = self._rpress
            if (pos - start).manhattanLength() > CLICK_TOL:
                self._rpan = True
                self.setCursor(Qt.ClosedHandCursor)
            if self._rpan:
                self._offset = self._offset_start + (pos - self._pan_start)
                self._view_changed(gesture=True)
            return
        if self._drag is not None:
            self._continue_drag(pos, event.buttons())
            return
        if self._band is not None:
            if not event.buttons() & Qt.LeftButton:
                self._stop_view_input()
                return
            old_rect = QRectF(self._band[0], self._band[1]).normalized()
            self._band = (self._band[0], pos)
            new_rect = QRectF(self._band[0], self._band[1]).normalized()
            dirty = old_rect.united(new_rect).adjusted(-3.0, -3.0, 3.0, 3.0)
            self.update(dirty.toAlignedRect().intersected(self.rect()))
            return
        self._update_edge_hover(self.view_to_scene(pos))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        pos = QPointF(event.position())
        if event.button() == Qt.LeftButton and self._wire is not None:
            self._finish_wire(pos)
            return
        if self._panning and event.button() == self._pan_button:
            self._finish_pan(pos)
            return
        if event.button() == Qt.LeftButton:
            if self._drag is not None:
                self._end_drag(pos)
                return
            if self._band is not None:
                self._finish_band(pos)
                return
        if event.button() == Qt.RightButton and self._rpress is not None:
            if not self._finish_right_press(pos):
                scene_pt = self.view_to_scene(pos)
                menu = NodeCreationMenu(self, owner=self._owner)
                menu.type_chosen.connect(
                    lambda t, sp=scene_pt: self.add_node_at(t, sp))
                menu.popup_at(event.globalPosition().toPoint())
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        if self._drag is not None:
            # 拖动位移以按下时的视图为基准，途中滚轮不能改变该基准。
            event.accept()
            return
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 ** (delta / 120.0)
        new_zoom = max(ZOOM_MIN, min(ZOOM_MAX, self._zoom * factor))
        if abs(new_zoom - self._zoom) < 1e-6:
            return
        cursor = QPointF(event.position())
        self._offset = cursor - (cursor - self._offset) * (new_zoom / self._zoom)
        self._zoom = new_zoom
        self._view_changed(gesture=True)
        self._zooming = True
        if self._gesture_deferred:
            # 仅在滚轮手势的防抖期间监听当前原生窗口。不强制创建原生子窗口。
            native = self._viewport.nativeParentWidget() or self.window()
            window = self._viewport.windowHandle() or native.windowHandle()
            if window is not self._zoom_window:
                self._detach_zoom_window()
                if window is not None:
                    self._zoom_window = window
                    window.installEventFilter(self)
        self._zoom_settle.start()
        event.accept()

    def _detach_zoom_window(self) -> None:
        window, self._zoom_window = self._zoom_window, None
        if window is not None and isValid(window):
            window.removeEventFilter(self)

    def _end_zoom_gesture(self) -> None:
        """滚轮缩放手势结束：补偿几何落位并触发节点缓存按最终缩放重建。"""
        self._zoom_settle.stop()
        self._detach_zoom_window()
        self._zooming = False
        # fit_view / set_zoom 的防抖可能在平移中途到期。此时由仍按下的
        # 平移手势负责最后落位，避免静止节点层提前释放并整图重排。
        if not (self._panning or self._rpan):
            self._settle_view_gesture()
        self.update()

    def keyPressEvent(self, event) -> None:
        undo = event.matches(QKeySequence.StandardKey.Undo)
        if undo or event.matches(QKeySequence.StandardKey.Redo):
            # 尚未提交的手势先取消，不能让稍后的松手覆盖回放后的坐标。
            if self._wire is not None or self._drag is not None:
                self._cancel_wire()
                self._cancel_drag()
            elif undo:
                self.graph.undo()
            else:
                self.graph.redo()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._wire is not None:
            self._cancel_wire()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and self._drag is not None:
            self._cancel_drag()
            event.accept()
            return
        if event.key() == Qt.Key_Escape and (
                self._panning or self._rpress is not None or self._band is not None):
            self._stop_view_input()
            event.accept()
            return
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space_down = True
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selection()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space_down = False
            if self._panning and self._pan_button == Qt.LeftButton:
                self._stop_view_input()
            return
        super().keyReleaseEvent(event)

    # -- 平移 / 框选 -------------------------------------------------------
    def _stop_view_input(self) -> None:
        """中断时保留已显示的视图，清掉框选和按键，忽略迟到的松手。"""
        if self._panning or self._rpan:
            self.unsetCursor()
        repaint = self._band is not None or self._zooming
        self._panning = self._rpan = self._space_down = False
        self._pan_button = Qt.NoButton
        self._rpress = self._band = None
        self._band_additive = False
        self._zooming = False
        self._zoom_settle.stop()
        self._detach_zoom_window()
        self._settle_view_gesture()
        if repaint:
            self.update()

    def _start_pan(self, view_pos: QPointF, button) -> None:
        self._panning = True
        self._pan_button = button
        self._pan_start = QPointF(view_pos)
        self._offset_start = QPointF(self._offset)
        self.setCursor(Qt.ClosedHandCursor)

    def _finish_pan(self, view_pos: QPointF) -> None:
        """松手可能比最后一次移动更远，按释放点一次性落位和还原控件。"""
        self._panning = False
        self._pan_button = Qt.NoButton
        self.unsetCursor()
        final_offset = self._offset_start + (view_pos - self._pan_start)
        changed = final_offset != self._offset
        self._offset = final_offset
        if self._gesture_deferred:
            self._settle_view_gesture()
        elif changed:
            self._update_view()

    def _finish_right_press(self, view_pos: QPointF) -> bool:
        """即使系统合并了中间移动，也能区分右键平移与上下文菜单。"""
        moved = self._rpan or (view_pos - self._pan_start).manhattanLength() > CLICK_TOL
        self._rpress = None
        self._rpan = False
        if moved:
            self._finish_pan(view_pos)
        return moved

    def _finish_band(self, end: QPointF) -> None:
        start = self._band[0]
        self._band = None
        rect = QRectF(self.view_to_scene(start), self.view_to_scene(end)).normalized()
        ids = []
        if rect.width() > 2 / self._zoom or rect.height() > 2 / self._zoom:
            for nid in self._spatial_index.query(rect):
                widget = self._node_widgets.get(nid)
                if widget is None:
                    continue
                node = widget.node
                if rect.intersects(QRectF(node.pos, node.size)):
                    ids.append(nid)
        if ids:
            self.select_nodes(ids, additive=self._band_additive)
        self.update()

    def delete_selection(self) -> None:
        """用一条可撤销命令删除选中节点、边及关联边。"""
        self.graph.remove_items(node_ids=self._selected_nodes, edge_ids=self._selected_edges)

    # -- 边 hover / 命中 ---------------------------------------------------
    def _edge_activity_changed(self, widget):
        """维护当前活动边，忽略删除后尚未销毁或已被同 ID 替换的对象。"""
        eid = widget.edge.id
        if self._edge_widgets.get(eid) is not widget:
            return
        if widget.hovered or widget.selected or widget.flowing:
            self._active_edge_ids.add(eid)
        else:
            self._active_edge_ids.discard(eid)
        self._edge_states = None

    def _active_edge_states(self):
        """只在状态变动后生成不可变快照，维持画布绘制顺序。"""
        if self._edge_states is None:
            active = sorted((self._edge_widgets[eid] for eid in self._active_edge_ids),
                            key=lambda widget: widget._draw_order)
            self._edge_states = tuple((w.edge.id, w.hovered, w.selected, w.flowing)
                                      for w in active)
        return self._edge_states

    def _edge_at(self, scene_pt: QPointF):
        tol = 7.0 / self._zoom + 3.0
        probe = QRectF(
            scene_pt.x() - tol,
            scene_pt.y() - tol,
            tol * 2.0,
            tol * 2.0,
        )
        for eid in self._edge_spatial_index.query(probe):
            ew = self._edge_widgets.get(eid)
            if ew is None:
                continue
            if ew.contains(scene_pt, tol=tol):
                return eid
        return None

    def _update_edge_hover(self, scene_pt: QPointF) -> None:
        hit = self._edge_at(scene_pt)
        rects = []
        for eid, hovered, _, _ in self._active_edge_states():
            if hovered and eid != hit:
                ew = self._edge_widgets[eid]
                ew.hovered = False
                rects.append(ew.bounding_rect())
        if hit is not None:
            ew = self._edge_widgets[hit]
            if not ew.hovered:
                ew.hovered = True
                rects.append(ew.bounding_rect())
        if rects:
            self._update_scene_rects(rects)

    # -- 节点右键菜单 ------------------------------------------------------
    def _open_node_menu(self, widget: NodeWidget, global_pos: QPoint) -> None:
        nid = widget.node.id
        menu = NodeContextMenu(nid, self)
        menu.rename_requested.connect(self.node_rename_requested)
        menu.properties_requested.connect(self.node_properties_requested)
        menu.duplicate_requested.connect(self._duplicate_node)
        menu.disconnect_requested.connect(self._disconnect_node)
        menu.delete_requested.connect(self.graph.remove_node)
        try:
            menu.exec(global_pos)
        finally:
            if isValid(menu):
                menu.deleteLater()

    def _disconnect_node(self, node_id: str) -> None:
        self.graph.remove_items(edge_ids=(e.id for e in self.graph.edges_of(node_id)))

    def _duplicate_node(self, node_id: str) -> None:
        """默认复制实现：同类型新节点 + 拷贝属性，位置错开 24px。"""
        node = self.graph.node(node_id)
        if node is None:
            return
        data = node.to_dict()
        data.pop("id", None)
        copy = BlueprintNode.from_dict(data)
        copy.pos = node.pos + QPointF(24.0, 24.0)
        self.graph.add_node(copy)
        self.select_nodes([copy.id])

    # ------------------------------------------------------------------
    # 流动动画
    # ------------------------------------------------------------------
    def _ensure_flow_timer(self) -> None:
        if (self._ui_active and not self._flow_timer.isActive()
                and any(state[3] for state in self._active_edge_states())):
            self._flow_timer.start()

    def _tick_flow(self) -> None:
        if not self._ui_active:
            self._flow_timer.stop()
            return
        rects = []
        for eid, _, _, flowing in self._active_edge_states():
            if flowing:
                ew = self._edge_widgets[eid]
                ew.advance_dash()
                rects.append(ew.bounding_rect())
        if not rects:
            self._flow_timer.stop()
            return
        # 仅重绘流动边的包围盒（原实现为全画布重绘）
        self._update_scene_rects(rects)

    # ------------------------------------------------------------------
    # 绘制（由内部视口承载，见 viewport.py）
    # ------------------------------------------------------------------
    def grab(self, rectangle=QRect()):
        pixmap = self._viewport.grab()
        if rectangle.isNull():
            return pixmap
        dpr = self.devicePixelRatioF()
        return pixmap.copy(QRect(rectangle.topLeft() * dpr, rectangle.size() * dpr))

    def paintEvent(self, _event) -> None:
        # 画布本体被视口 1:1 覆盖；此处仅在视口尚未就位时兜底填底。
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(str(T("color.bg.base"))))
        p.end()

    def _preview_enabled(self):
        return os.environ.get("UIKIT_RESIZE_PREVIEW", "on").lower() not in (
            "off", "0", "false", "no")

    def resizeEvent(self, event) -> None:
        """Canvas 缩放直接实时重绘；其他后端保留旧帧预览能力。"""
        vp = getattr(self, "_viewport", None)
        enabled = self._preview_enabled()
        if vp is not None and getattr(vp, "supports_direct_resize", False):
            if self._resize_preview.active:
                self._finish_resize_preview()
            self._resize_preview.cancel()
            self._preview_capturing = False
            self._preview_nodes = {}
            self._preview_flow = False
            self._update_node_visibility()
            vp._resize_from_owner(self.rect())
            super().resizeEvent(event)
            return
        if self._preview_capturing:
            if vp is not None:
                vp.setGeometry(self.rect())
            return
        started = False
        if vp is not None and enabled and not self._resize_preview.active \
                and self.graph.nodes():
            self._preview_capturing = True
            try:
                snapshot = vp.grab()
                vp.setGeometry(self.rect())
                started = self._resize_preview.begin(snapshot)
            finally:
                self._preview_capturing = False
        elif vp is not None:
            vp.setGeometry(self.rect())
        if started:
            self._preview_nodes = {
                node_id: widget.isVisibleTo(vp)
                for node_id, widget in self._node_widgets.items()
            }
            self._preview_flow = self._flow_timer.isActive()
            if self._preview_flow:
                self._flow_timer.stop()
            if getattr(vp, "supports_node_proxy", False):
                self._view_changed(gesture=True)
            else:
                for widget in self._node_widgets.values():
                    widget.hide()
        elif enabled and self._resize_preview.active:
            self._resize_preview.touch()
        self.update()
        super().resizeEvent(event)

    def _finish_resize_preview(self):
        for node_id, visible in self._preview_nodes.items():
            widget = self._node_widgets.get(node_id)
            if widget is not None:
                widget.setVisible(visible)
        self._preview_nodes = {}
        if self._gesture_deferred:
            self._settle_view_gesture()
        else:
            self._update_view()
        if self._preview_flow:
            self._ensure_flow_timer()
        self._preview_flow = False
        self.update()

    def _cancel_resize_preview(self):
        self._resize_preview.cancel()
        for node_id, visible in self._preview_nodes.items():
            widget = self._node_widgets.get(node_id)
            if widget is not None:
                widget.setVisible(visible)
        self._preview_nodes = {}
        self._settle_view_gesture()
        self._preview_flow = False

    def on_ui_deactivated(self) -> None:
        self._ui_active = False
        self._selection_timer.stop()
        self._cancel_wire()
        self._cancel_drag()
        self._stop_view_input()
        self._flow_timer.stop()
        self._cancel_resize_preview()
        for widget in self._node_widgets.values():
            if widget.node.status == "running":
                widget._sync_activity()

    def on_ui_activated(self) -> None:
        if self.window().isMinimized():
            self.on_ui_deactivated()
            return
        self._ui_active = True
        self._ensure_flow_timer()
        self._update_view()
        self._settle_selection()
        for widget in self._node_widgets.values():
            if widget.node.status == "running":
                widget._sync_activity()

    def event(self, event) -> bool:
        if event.type() == QEvent.WindowDeactivate:
            if getattr(self, "_wire", None) is not None:
                self._cancel_wire()
            if getattr(self, "_drag", None) is not None:
                self._cancel_drag()
            if hasattr(self, "_viewport"):
                self._stop_view_input()
        return super().event(event)

    def hideEvent(self, event) -> None:
        self.on_ui_deactivated()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        """关闭画布前释放宿主创建的节点视觉对象。"""
        for widget in tuple(self._node_widgets.values()):
            widget.release_visual()
        super().closeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        for widget in self._node_widgets.values():
            widget._restore_visual()
        self.on_ui_activated()

    def update(self, *args) -> None:
        """重绘请求转发到内部绘制视口（保持外部 ``canvas.update()`` 习惯）。

        Qt 内部对画布自身的 C++ 级 update 不受影响（画布只兜底填底）。
        """
        if not getattr(self, "_ui_active", True):
            return
        vp = getattr(self, "_viewport", None)
        if vp is not None:
            vp.update(*args)
        else:
            super().update(*args)

    def _paint_contents(self, p: QPainter, dirty_view: QRect = None) -> None:
        """画布全部自绘内容：背景 / 网格 / 选中发光 / 边 / 临时线 / 框选。

        参数:
            p: 目标画笔（控件坐标系，调用方已开抗锯齿）。
            dirty_view: 局部重绘脏矩形（控件坐标）；``None`` 表示整幅。
                边按包围盒与脏矩形求交做视口裁剪。
        """
        # 与 Qt 分配的整像素表面对齐，避免末行、末列只被底色部分覆盖。
        dpr = p.device().devicePixelRatioF()
        bounds = QRectF(QPointF(), QSizeF(self.size() * dpr) / dpr)
        p.fillRect(bounds, QColor(str(T("color.bg.base"))))
        self._draw_grid(p)
        self._draw_groups(p)
        self._draw_selection_glow(p)
        if dirty_view is not None and not dirty_view.isNull():
            tl = self.view_to_scene(QPointF(dirty_view.topLeft()))
            br = self.view_to_scene(QPointF(dirty_view.bottomRight()))
        else:
            tl = self.view_to_scene(QPointF(0.0, 0.0))
            br = self.view_to_scene(QPointF(self.width(), self.height()))
        dirty_scene = QRectF(tl, br).normalized()
        visible_scene = self._visible_scene_rect()
        p.save()
        p.translate(self._offset)
        p.scale(self._zoom, self._zoom)
        edge_rect = dirty_scene.intersected(visible_scene)
        for edge_id in self._edge_spatial_index.query(edge_rect):
            ew = self._edge_widgets.get(edge_id)
            if ew is None:
                continue
            ew.draw(p)
        if self._wire is not None:
            self._wire.draw(p)
            if self._wire_target is not None:
                nid, pin = self._wire_target
                c = self.pin_scene_pos(nid, pin.id, pin.direction)
                p.setPen(_cached_pen(_cached_color(str(T("color.primary"))), 2.0))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, 9.0, 9.0)
        p.restore()
        if self._band is not None:
            rect = QRectF(self._band[0], self._band[1]).normalized()
            # _cached_color 返回副本，setAlpha 原地修改不影响缓存条目
            fill = _cached_color(str(T("color.primary")))
            fill.setAlpha(28)
            border = _cached_color(str(T("color.primary")))
            border.setAlpha(140)
            p.setPen(QPen(border, 1.2))
            p.setBrush(fill)
            p.drawRect(rect)

    def _update_scene_rects(self, scene_rects) -> None:
        """按场景坐标矩形列表请求局部重绘（换算视图坐标并合并求并集）。"""
        rect = None
        for r in scene_rects:
            if r is None or r.isNull():
                continue
            vr = QRectF(self.scene_to_view(r.topLeft()),
                        self.scene_to_view(r.bottomRight())).normalized()
            vr = vr.adjusted(-2.0, -2.0, 2.0, 2.0)
            rect = vr if rect is None else rect.united(vr)
        if rect is not None:
            self.update(rect.toAlignedRect().intersected(self.rect()))

    def _draw_groups(self, p: QPainter) -> None:
        """绘制分组背景和标题，位于边与节点控件下方。"""
        if not self.graph.groups():
            return
        fill = _cached_color(str(T("color.primary")))
        fill.setAlpha(16)
        border = _cached_color(str(T("color.primary")))
        border.setAlpha(120)
        text_color = _cached_color(str(T("color.text.secondary")))
        radius = float(T("radius.lg"))
        p.save()
        p.translate(self._offset)
        p.scale(self._zoom, self._zoom)
        for group in self.graph.groups():
            rect = self.group_bounds(group.id)
            if rect.isNull() or not rect.intersects(self._visible_scene_rect()):
                continue
            p.setPen(QPen(border, 1.2 / max(self._zoom, 0.01)))
            p.setBrush(fill)
            p.drawRoundedRect(rect, radius, radius)
            if group.title:
                p.setPen(text_color)
                p.drawText(rect.adjusted(8.0, 4.0, -8.0, -rect.height() + 22.0),
                           Qt.AlignLeft | Qt.AlignVCenter, group.title)
        p.restore()

    def _draw_selection_glow(self, p: QPainter) -> None:
        """选中节点的 shadow.md 外发光（画布层自绘，替代 QGraphicsEffect）。

        以多层递增外扩的圆角描边逼近高斯模糊：透明度由近及远递减。
        绘制顺序在网格之上、边与节点之下（与节点控件下方投影视觉等价）。
        """
        if not self._selected_nodes:
            return
        spec = ThemeManager.instance().tokens["shadow.md"]
        r, g, b, a = spec["color"]
        blur = float(spec["blur"])
        ox, oy = spec["offset"]
        steps = max(3, int(blur / 2))
        base_radius = float(T("radius.lg")) * self._zoom
        p.setBrush(Qt.NoBrush)
        visible_scene = self._visible_scene_rect()
        for nid in self._selected_nodes:
            node = self.graph.node(nid)
            if node is None or not visible_scene.intersects(QRectF(node.pos, node.size)):
                continue
            tl = self.scene_to_view(node.pos)
            rect = QRectF(tl, QSizeF(node.size.width() * self._zoom,
                                     node.size.height() * self._zoom))
            rect.translate(float(ox), float(oy))
            for i in range(steps):
                t = (i + 0.5) / steps
                grow = t * blur * 0.75
                alpha = int(a * (1.0 - t) * 0.9)
                if alpha <= 0:
                    continue
                pen = QPen(QColor(r, g, b, alpha), max(1.0, blur / steps + 0.5))
                p.setPen(pen)
                rr = rect.adjusted(-grow, -grow, grow, grow)
                rad = base_radius + grow
                p.drawRoundedRect(rr, rad, rad)

    # ------------------------------------------------------------------
    # 网格（平铺纹理缓存）
    # ------------------------------------------------------------------
    def _grid_spacing(self) -> float:
        """返回两个后端共用的逻辑点距，分数缩放下保留小数。"""
        step = 24.0 * self._zoom
        while step < 18.0:
            step *= 2.0
        while step > 72.0:
            step /= 2.0
        return step

    def _grid_tile(self, step_px: float) -> QPixmap:
        """网格平铺块（按 间距档位 / 颜色 / DPR 缓存）。

        块内四角各绘 1/4 圆点，平铺拼接后每个网格交叉点合成完整圆点，
        替代逐点 ``drawEllipse`` 的双层循环（4K 下约 1.4 万次/帧）。
        """
        dpr = self.devicePixelRatioF()
        color = QColor(str(T("color.border")))
        key = (step_px, color.rgba(), dpr)
        if self._grid_tile_key == key and self._grid_tile_cache is not None:
            return self._grid_tile_cache
        # 贴图尺寸只能取整数。用实际像素数反算贴图 DPR，避免每格
        # 取整的半个像素在连续平铺时累积成显著偏移。
        pixels = max(1, math.ceil(step_px * dpr))
        pm = QPixmap(pixels, pixels)
        pm.setDevicePixelRatio(pixels / step_px)
        pm.fill(Qt.transparent)
        tp = QPainter(pm)
        tp.setRenderHint(QPainter.Antialiasing)
        tp.setPen(Qt.NoPen)
        tp.setBrush(color)
        side = step_px
        for cx, cy in ((0.0, 0.0), (side, 0.0), (0.0, side), (side, side)):
            tp.drawEllipse(QPointF(cx, cy), GRID_DOT_R, GRID_DOT_R)
        tp.end()
        self._grid_tile_key = key
        self._grid_tile_cache = pm
        return pm

    def _draw_grid(self, p: QPainter) -> None:
        """点阵网格：间距随缩放自适应（屏幕间距保持在 18–72px 之间）。

        以缓存平铺纹理一次性铺满（brush 原点跟随 offset 相位）。
        """
        side = self._grid_spacing()
        tile = self._grid_tile(side)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(tile))
        p.setBrushOrigin(QPointF(self._offset.x() % side, self._offset.y() % side))
        p.drawRect(self.rect())
