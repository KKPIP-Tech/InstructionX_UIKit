# -*- coding: utf-8 -*-
"""蓝图数据模型（BP_SPEC §2）。

本模块只包含纯数据与信号，不涉及任何界面绘制：

- ``PinDirection`` / ``Pin``：引脚方向与引脚描述；
- ``Edge``：一条输出引脚到输入引脚的连线；
- ``BlueprintGroup``：节点分组元数据；
- ``BlueprintNode``：节点（引脚、属性、运行状态、耗时），可 JSON 序列化；
- ``BlueprintGraph``：图容器，负责增删查、撤销 / 重做与
  ``add_edge`` 全量校验（方向相反、类型兼容含 any 通配、
  单连接替换、禁止自连 / 重复）。

示例::

    graph = BlueprintGraph()
    a = BlueprintNode("start", "开始"); a.add_output("out", "开始", "exec")
    b = BlueprintNode("proc", "处理");  b.add_input("in", "进入", "exec")
    graph.add_node(a); graph.add_node(b)
    edge = graph.add_edge(a.id, "out", b.id, "in")   # 校验通过返回 Edge
    data = graph.to_dict()                            # JSON 可序列化
"""

import logging
import math
import uuid
from dataclasses import dataclass, field
from enum import Enum

from ..i18n import text_value
from PySide6.QtCore import QObject, QPointF, QSizeF, Signal

#: 本模块日志器（库自包含，统一走标准库 logging）
logger = logging.getLogger(__name__)

__all__ = [
    "PinDirection",
    "Pin",
    "Edge",
    "BlueprintGroup",
    "BlueprintNode",
    "BlueprintGraph",
    "types_compatible",
]


def _new_id() -> str:
    """生成短随机 id（节点 / 边通用）。"""
    return uuid.uuid4().hex[:12]


def _pair(value, field_name):
    """校验坐标、尺寸和偏移的数值对，避免无穷或空值进入布局。"""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{field_name} 需要两个数值")
    try:
        x, y = map(float, value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{field_name} 需要有限坐标") from exc
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"{field_name} 需要有限坐标")
    return x, y


def _records(data, field_name):
    items = data.get(field_name, [])
    if not isinstance(items, (list, tuple)) or not all(isinstance(i, dict) for i in items):
        raise ValueError(f"{field_name} 需要对象列表")
    return items


class PinDirection(Enum):
    """引脚方向：``Input`` 输入 / ``Output`` 输出。"""

    Input = "input"
    Output = "output"


def types_compatible(out_type: str, in_type: str) -> bool:
    """判断输出类型与输入类型是否兼容（``"any"`` 双向通配）。

    参数:
        out_type: 输出引脚的 ``data_type``。
        in_type: 输入引脚的 ``data_type``。

    返回:
        类型相同，或任一端为 ``"any"`` 时为 ``True``。
    """
    if out_type == "any" or in_type == "any":
        return True
    return out_type == in_type


@dataclass
class Pin:
    """引脚描述。

    参数:
        id: 节点内唯一 id（如 ``"out"``）。
        name: 显示名（如 ``"开始"``）。
        direction: ``PinDirection.Input`` / ``PinDirection.Output``。
        data_type: 数据类型键，决定颜色（见 ``registry.PIN_COLORS``），
            缺省 ``"any"`` 表示通配。
        multi: 仅对输入引脚有意义：是否允许多连接（缺省 ``False``，
            此时新连线会自动替换旧连线）。
    """

    id: str
    name: str
    direction: PinDirection
    data_type: str = "any"
    multi: bool = False

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {
            "id": self.id,
            "name": str(self.name),
            "direction": self.direction.value,
            "data_type": self.data_type,
            "multi": self.multi,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Pin":
        """由 ``to_dict`` 结果重建引脚。

        未知 ``direction`` 值不回抛异常：回退 ``Input`` 并记 WARNING
        （容忍外部序列化数据漂移，避免整图反序列化失败）。
        """
        raw_dir = data.get("direction", "input")
        try:
            direction = PinDirection(raw_dir)
        except ValueError:
            logger.warning(
                "未知引脚方向 %r（引脚 %r），回退 input",
                raw_dir, data.get("id"))
            direction = PinDirection.Input
        return cls(
            id=data["id"],
            name=data.get("name", data["id"]),
            direction=direction,
            data_type=data.get("data_type", "any"),
            multi=bool(data.get("multi", False)),
        )


@dataclass
class Edge:
    """一条连线：``from_*`` 为输出端，``to_*`` 为输入端。"""

    id: str
    from_node: str
    from_pin: str
    to_node: str
    to_pin: str

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {
            "id": self.id,
            "from_node": self.from_node,
            "from_pin": self.from_pin,
            "to_node": self.to_node,
            "to_pin": self.to_pin,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Edge":
        """由 ``to_dict`` 结果重建边。"""
        return cls(
            id=data["id"],
            from_node=data["from_node"],
            from_pin=data["from_pin"],
            to_node=data["to_node"],
            to_pin=data["to_pin"],
        )


@dataclass
class BlueprintGroup:
    """一组节点的稳定元数据，不承载业务字段或执行逻辑。"""

    id: str
    title: str = ""
    node_ids: list = field(default_factory=list)

    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典。"""
        return {
            "id": self.id,
            "title": self.title,
            "node_ids": list(self.node_ids),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BlueprintGroup":
        """由序列化字典恢复分组元数据。"""
        return cls(
            id=str(data["id"]),
            title=str(data.get("title", "")),
            node_ids=[str(node_id) for node_id in data.get("node_ids", [])],
        )


class BlueprintNode(QObject):
    """蓝图节点（数据 + 状态，不直接绘制）。

    参数:
        type_name: 注册表中的类型名（如 ``"start"``）。
        title: 节点标题（可修改，重命名即改它）。
        node_id: 可选固定 id，缺省自动生成。

    常用属性:
        .pos / .size: 场景坐标位置与逻辑尺寸（``QPointF`` / ``QSizeF``）。
        .inputs / .outputs: 引脚列表。
        .properties: 开发者自定义参数字典（节点体展示 / 编辑，可序列化）。
        .status: ``"idle" | "running" | "done" | "error"``。
        .elapsed_ms: 最近一次运行耗时（毫秒），未运行为 ``None``。
        .accent: 标题栏强调色（令牌键或 hex，来自注册表，可为 ``None``）。

    注意：``title`` / ``properties`` 为裸属性，**直接赋值不发射
    ``changed``**，界面（节点外观 / 标题栏宽度）不会自动重排。请使用
    ``set_title()`` / ``set_properties()``；确需直接赋值时手动
    ``node.changed.emit()``。
    """

    #: 节点任意数据变化（标题 / 引脚 / 属性 / 位置）
    changed = Signal()
    #: 运行状态变化，参数为新状态字符串
    status_changed = Signal(str)

    def __init__(self, type_name: str, title: str, node_id: str = None, parent=None):
        super().__init__(parent)
        self.id = node_id or _new_id()
        self.type_name = str(type_name)
        self.title = text_value(title)
        self.pos = QPointF(0.0, 0.0)
        self.size = QSizeF(180.0, 80.0)
        self.inputs = []
        self.outputs = []
        self.properties = {}
        self.accent = None
        self._status = "idle"
        self._elapsed_ms = None
        self.error_message = ""

    # -- 状态 ------------------------------------------------------------
    @property
    def status(self) -> str:
        """当前运行状态：``idle / running / done / error``。"""
        return self._status

    def set_status(self, status: str) -> None:
        """设置运行状态并发射 ``status_changed``（画布监听以刷新外观）。"""
        if status not in ("idle", "running", "done", "error"):
            raise ValueError(f"未知节点状态: {status!r}")
        if status == self._status:
            return
        self._status = status
        self.status_changed.emit(status)
        self.changed.emit()

    @property
    def elapsed_ms(self):
        """最近一次运行耗时（毫秒），未运行为 ``None``。"""
        return self._elapsed_ms

    def set_elapsed_ms(self, value) -> None:
        """设置耗时（毫秒或 ``None``），触发重绘以更新耗时徽标。"""
        self._elapsed_ms = None if value is None else float(value)
        self.changed.emit()

    # -- 标题 / 属性 ------------------------------------------------------
    def set_title(self, title: str) -> None:
        """设置节点标题并发射 ``changed``（画布据此重排标题栏宽度等）。

        直接赋值 ``node.title = ...`` 不发射信号、界面不重排，绕过本
        方法时需手动 ``node.changed.emit()``。
        """
        self.title = text_value(title)
        self.changed.emit()

    def set_properties(self, properties: dict) -> None:
        """整体替换属性字典并发射 ``changed``（节点体重建展示）。

        直接修改 ``node.properties`` 同样不发射信号，需手动
        ``node.changed.emit()``（见 ``set_title``）。
        """
        self.properties = dict(properties)
        self.changed.emit()

    # -- 引脚 ------------------------------------------------------------
    def add_input(self, pin_id: str, name: str = None, data_type: str = "any",
                  multi: bool = False) -> Pin:
        """追加一个输入引脚并返回它。

        示例::

            node.add_input("img", "图像", "image")
            node.add_input("in", "进入", "exec", multi=True)
        """
        if self.pin(pin_id, PinDirection.Input) is not None:
            raise ValueError(f"输入引脚 ID 重复: {pin_id}")
        pin = Pin(pin_id, name if name is not None else pin_id,
                  PinDirection.Input, data_type, multi)
        self.inputs.append(pin)
        self.changed.emit()
        return pin

    def add_output(self, pin_id: str, name: str = None, data_type: str = "any",
                   multi: bool = False) -> Pin:
        """追加一个输出引脚并返回它（参数同 ``add_input``）。"""
        if self.pin(pin_id, PinDirection.Output) is not None:
            raise ValueError(f"输出引脚 ID 重复: {pin_id}")
        pin = Pin(pin_id, name if name is not None else pin_id,
                  PinDirection.Output, data_type, multi)
        self.outputs.append(pin)
        self.changed.emit()
        return pin

    def pin(self, pin_id: str, direction: "PinDirection" = None):
        """按 id 查找引脚，找不到返回 ``None``。

        参数:
            pin_id: 引脚 id。
            direction: 可选方向过滤。注意输入与输出允许使用相同 id
                （如 ComfyUI 风格的 ``"img"`` 进 / ``"img"`` 出），
                省略方向时按先输入后输出返回首个命中。
        """
        if direction is PinDirection.Input:
            return next((p for p in self.inputs if p.id == pin_id), None)
        if direction is PinDirection.Output:
            return next((p for p in self.outputs if p.id == pin_id), None)
        for pin in self.inputs + self.outputs:
            if pin.id == pin_id:
                return pin
        return None

    # -- 序列化 ----------------------------------------------------------
    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典（含位置 / 尺寸 / 引脚 / 属性）。"""
        return {
            "id": self.id,
            "type_name": self.type_name,
            "title": str(self.title),
            "pos": [self.pos.x(), self.pos.y()],
            "size": [self.size.width(), self.size.height()],
            "accent": self.accent,
            "inputs": [p.to_dict() for p in self.inputs],
            "outputs": [p.to_dict() for p in self.outputs],
            "properties": dict(self.properties),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BlueprintNode":
        """由 ``to_dict`` 结果重建节点（运行时状态不回放，保持 idle）。"""
        node = cls(data["type_name"], data.get("title", data["type_name"]),
                   node_id=data.get("id"))
        if not isinstance(node.id, str) or not node.id:
            raise ValueError("节点 ID 应为非空字符串")
        node.pos = QPointF(*_pair(data.get("pos", [0.0, 0.0]), "节点位置"))
        node.size = QSizeF(*_pair(data.get("size", [180.0, 80.0]), "节点尺寸"))
        if not node.size.isValid():
            raise ValueError("节点尺寸不能为负数")
        node.accent = data.get("accent")
        if node.accent is not None and not isinstance(node.accent, str):
            raise ValueError("节点强调色应为字符串")
        for field_name, direction, pins in (("inputs", PinDirection.Input, node.inputs),
                                            ("outputs", PinDirection.Output, node.outputs)):
            ids = set()
            for record in _records(data, field_name):
                # 旧格式可以省略方向，由所在数组推断。
                if record.get("direction", direction.value) != direction.value:
                    raise ValueError(f"引脚方向与 {field_name} 不符")
                pin = Pin.from_dict({**record, "direction": direction.value})
                if (not all(isinstance(v, str) for v in (pin.id, pin.name, pin.data_type))
                        or not pin.id or pin.id in ids):
                    raise ValueError(f"引脚信息无效或同方向 ID 重复: {pin.id}")
                ids.add(pin.id)
                pins.append(pin)
        if not isinstance(data.get("properties", {}), dict):
            raise ValueError("节点属性需要对象")
        node.properties = dict(data.get("properties", {}))
        return node


class BlueprintGraph(QObject):
    """蓝图图容器：节点与边的增删查、连线校验、序列化。

    ``add_edge`` 校验规则（任一不满足返回 ``None``，不产生副作用）：

    1. 节点与引脚必须存在；
    2. 方向必须相反（``from_*`` 为输出、``to_*`` 为输入）；
    3. 数据类型兼容（``"any"`` 双向通配）；
    4. 禁止自连（同一节点）与完全重复（同两端引脚）的边；
    5. 输入引脚非 ``multi`` 时保持单连接：旧边自动移除后接入新边。

    示例::

        graph = BlueprintGraph()
        graph.edge_added.connect(lambda e: print("新连线", e.id))
        graph.add_edge(a.id, "out", b.id, "in")
    """

    SCHEMA_VERSION = 2

    node_added = Signal(object)
    node_removed = Signal(str)
    edge_added = Signal(object)
    edge_reconnected = Signal(object)
    edge_removed = Signal(str)
    group_added = Signal(object)
    group_removed = Signal(str)
    history_changed = Signal(bool, bool)
    _items_removed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nodes = {}
        self._edges = {}
        # 每条边仅在两端各登记一次，局部拖动和端口校验无需扫描整图。
        self._incident_edges = {}
        self._groups = {}
        self._undo_stack = []
        self._redo_stack = []
        self._history_replaying = False
        self._removal_depth = 0
        self._revision = 0

    @property
    def revision(self) -> int:
        """返回图结构修订号，供视图缓存判断结构是否变化。"""
        return self._revision

    def _touch_revision(self) -> None:
        self._revision += 1

    # -- 撤销 / 重做 -----------------------------------------------------
    def can_undo(self) -> bool:
        """是否存在可撤销的模型操作。"""
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        """是否存在可重做的模型操作。"""
        return bool(self._redo_stack)

    def clear_history(self) -> None:
        """清空撤销 / 重做历史，不改变图内容。"""
        self._undo_stack.clear()
        self._redo_stack.clear()
        self.history_changed.emit(False, False)

    def _emit_history_changed(self) -> None:
        self.history_changed.emit(self.can_undo(), self.can_redo())

    def _record_history(self, undo, redo) -> None:
        if self._history_replaying:
            return
        self._undo_stack.append((undo, redo))
        self._redo_stack.clear()
        self._emit_history_changed()

    def undo(self) -> bool:
        """撤销最近一次节点或连线模型操作。"""
        if not self._undo_stack:
            return False
        command = self._undo_stack.pop()
        try:
            self._history_replaying = True
            command[0]()
        except Exception:
            self._undo_stack.append(command)
            raise
        finally:
            self._history_replaying = False
        self._redo_stack.append(command)
        self._emit_history_changed()
        return True

    def redo(self) -> bool:
        """重做最近一次已撤销的节点或连线模型操作。"""
        if not self._redo_stack:
            return False
        command = self._redo_stack.pop()
        try:
            self._history_replaying = True
            command[1]()
        except Exception:
            self._redo_stack.append(command)
            raise
        finally:
            self._history_replaying = False
        self._undo_stack.append(command)
        self._emit_history_changed()
        return True

    def record_node_positions(self, before: dict, after: dict) -> bool:
        """把一次或多次节点位置变化作为一条历史记录提交。

        位置通常在画布拖动期间逐帧写入，拖动结束后由画布传入拖动前后
        的位置快照。该方法不再次写入当前位置，只负责记录可撤销操作。
        """
        before = {
            str(node_id): QPointF(position)
            for node_id, position in (before or {}).items()
        }
        after = {
            str(node_id): QPointF(position)
            for node_id, position in (after or {}).items()
        }
        changed = [
            node_id for node_id in after
            if node_id in before and before[node_id] != after[node_id]
        ]
        if not changed:
            return False

        def apply(positions):
            for node_id in changed:
                node = self._nodes.get(node_id)
                if node is not None:
                    node.pos = QPointF(positions[node_id])
                    node.changed.emit()

        self._record_history(
            lambda: apply(before),
            lambda: apply(after),
        )
        return True

    # -- 内部原子操作 ----------------------------------------------------
    def _add_node_raw(self, node: BlueprintNode) -> None:
        self._nodes[node.id] = node
        self._touch_revision()
        self.node_added.emit(node)

    def _add_edge_raw(self, edge: Edge, position=None) -> None:
        if edge.id in self._edges:
            raise ValueError(f"边 id 冲突: {edge.id}")
        if position is None or position >= len(self._edges):
            self._edges[edge.id] = edge
            self._index_edge(edge)
        else:
            entries = list(self._edges.items())
            entries.insert(position, (edge.id, edge))
            self._edges = dict(entries)
            self._restore_edge_order(edge)
        self._touch_revision()
        self.edge_added.emit(edge)

    def _restore_edge_order(self, edge: Edge) -> None:
        """重连或撤销替换后，两个端点的边仍按整图插入顺序返回。"""
        for nid in (edge.from_node, edge.to_node):
            self._incident_edges[nid] = {
                eid: item for eid, item in self._edges.items()
                if nid in (item.from_node, item.to_node)
            }

    def _index_edge(self, edge: Edge) -> None:
        for node_id in (edge.from_node, edge.to_node):
            self._incident_edges.setdefault(node_id, {})[edge.id] = edge

    def _unindex_edge(self, edge: Edge) -> None:
        for node_id in (edge.from_node, edge.to_node):
            bucket = self._incident_edges.get(node_id)
            if bucket is not None:
                bucket.pop(edge.id, None)
                if not bucket:
                    self._incident_edges.pop(node_id, None)

    def _remove_edge_raw(self, edge_id: str):
        edge = self._edges.pop(edge_id, None)
        if edge is not None:
            self._unindex_edge(edge)
            self._touch_revision()
            self.edge_removed.emit(edge_id)
        return edge

    def _add_group_raw(self, group: BlueprintGroup) -> None:
        self._groups[group.id] = group
        self._touch_revision()
        self.group_added.emit(group)

    def _remove_group_raw(self, group_id: str):
        group = self._groups.pop(group_id, None)
        if group is not None:
            self._touch_revision()
            self.group_removed.emit(group_id)
        return group

    def _detach_node_from_groups_raw(self, node_id: str) -> None:
        for group in self._groups.values():
            if node_id in group.node_ids:
                group.node_ids.remove(node_id)

    def _remove_node_raw(self, node_id: str):
        node = self._nodes.pop(node_id, None)
        if node is None:
            return None, []
        self._touch_revision()
        edges = self.edges_of(node_id)
        for edge in edges:
            self._remove_edge_raw(edge.id)
        self._detach_node_from_groups_raw(node_id)
        self.node_removed.emit(node_id)
        return node, edges

    @staticmethod
    def _restore_slots(remaining, removed):
        """把缺少的条目按原下标插回，一次合并避免逐项搬移整张表。"""
        positions = dict(removed)
        kept = iter(remaining)
        return [positions[i] if i in positions else next(kept)
                for i in range(len(remaining) + len(positions))]

    def remove_items(self, *, node_ids=(), edge_ids=()) -> bool:
        """删除多个节点、显式指定的边和关联边，合并为一次撤销。

        忽略重复或未知 ID。无实际变化时返回 False 并保留重做历史。
        历史只保存移除的对象、位置和受影响的分组成员。
        """
        nodes = {node_ids} if isinstance(node_ids, str) else set(node_ids)
        edges = {edge_ids} if isinstance(edge_ids, str) else set(edge_ids)
        nodes.intersection_update(self._nodes)
        edges.intersection_update(self._edges)
        if not nodes and not edges:
            return False
        for node_id in nodes:
            edges.update(self._incident_edges.get(node_id, ()))
        removed_nodes = [(i, node) for i, node in enumerate(self._nodes.values())
                         if node.id in nodes] if nodes else []
        removed_edges = [(i, edge) for i, edge in enumerate(self._edges.values())
                         if edge.id in edges] if edges else []
        memberships = []
        if nodes:
            for group in self._groups.values():
                slots = [(i, nid) for i, nid in enumerate(group.node_ids) if nid in nodes]
                if slots:
                    memberships.append((group, slots))

        def redo():
            self._removal_depth += 1
            try:
                for _, edge in removed_edges:
                    self._remove_edge_raw(edge.id)
                for group, _ in memberships:
                    group.node_ids[:] = [nid for nid in group.node_ids if nid not in nodes]
                for _, node in removed_nodes:
                    self._nodes.pop(node.id)
                    self._touch_revision()
                    self.node_removed.emit(node.id)
            finally:
                self._removal_depth -= 1
                if not self._removal_depth:
                    self._items_removed.emit()

        def undo():
            if removed_nodes:
                restored = self._restore_slots(self._nodes.values(), removed_nodes)
                self._nodes = {node.id: node for node in restored}
                for group, slots in memberships:
                    group.node_ids[:] = self._restore_slots(group.node_ids, slots)
                for _, node in removed_nodes:
                    self._touch_revision()
                    self.node_added.emit(node)
            if removed_edges:
                restored = self._restore_slots(self._edges.values(), removed_edges)
                self._edges = {edge.id: edge for edge in restored}
                self._incident_edges.clear()
                for edge in restored:
                    self._index_edge(edge)
                for _, edge in removed_edges:
                    self._touch_revision()
                    self.edge_added.emit(edge)

        redo()
        self._record_history(undo, redo)
        return True

    def _clear_raw(self) -> None:
        for edge_id in list(self._edges):
            self._remove_edge_raw(edge_id)
        for node_id in list(self._nodes):
            self._nodes.pop(node_id, None)
            self._touch_revision()
            self.node_removed.emit(node_id)
        for group_id in list(self._groups):
            self._remove_group_raw(group_id)

    # -- 节点 ------------------------------------------------------------
    def add_node(self, node: BlueprintNode) -> BlueprintNode:
        """加入节点（id 冲突时抛 ``ValueError``），发射 ``node_added``。"""
        if node.id in self._nodes:
            raise ValueError(f"节点 id 冲突: {node.id}")
        self._add_node_raw(node)
        self._record_history(
            lambda: self._remove_node_raw(node.id),
            lambda: self._add_node_raw(node),
        )
        return node

    def remove_node(self, node_id: str) -> bool:
        """移除节点和关联边，节点不存在时返回 ``False``。"""
        return self.remove_items(node_ids=(node_id,))

    def node(self, node_id: str):
        """按 id 取节点，不存在返回 ``None``。"""
        return self._nodes.get(node_id)

    def rename_node(self, node_id: str, title: str) -> bool:
        """修改节点标题并记录一次历史，标题校验规则由调用方决定。"""
        node = self.node(node_id)
        title = str(title)
        if node is None or node.title == title:
            return False
        previous = node.title
        node.set_title(title)
        self._record_history(lambda: node.set_title(previous), lambda: node.set_title(title))
        return True

    def nodes(self) -> list:
        """全部节点列表（插入序）。"""
        return list(self._nodes.values())

    def search_nodes(self, query: str = "") -> list:
        """按节点 ID、类型名或标题搜索当前图节点。

        空查询返回插入顺序的全部节点。匹配只使用模型元数据，不解释
        properties 中的宿主业务字段。
        """
        keyword = str(query or "").strip().casefold()
        if not keyword:
            return self.nodes()
        return [
            node for node in self._nodes.values()
            if keyword in node.id.casefold()
            or keyword in node.type_name.casefold()
            or keyword in node.title.casefold()
        ]

    # -- 分组 ------------------------------------------------------------
    def create_group(self, node_ids, title: str = "", group_id: str = None):
        """创建节点分组，成员顺序按调用方传入顺序保留。

        一个节点最多属于一个分组。空列表、未知节点、重复节点和跨组
        成员会抛出 ``ValueError``，调用方可据此阻止无效编辑。
        """
        if isinstance(node_ids, str):
            node_ids = [node_ids]
        ids = [str(node_id) for node_id in (node_ids or [])]
        if not ids:
            raise ValueError("分组至少需要一个节点")
        if len(set(ids)) != len(ids):
            raise ValueError("分组成员不能重复")
        for node_id in ids:
            if self.node(node_id) is None:
                raise ValueError(f"未知节点: {node_id}")
            if self.group_for_node(node_id) is not None:
                raise ValueError(f"节点已属于其他分组: {node_id}")
        group = BlueprintGroup(
            id=str(group_id) if group_id is not None else _new_id(),
            title=str(title),
            node_ids=ids,
        )
        if group.id in self._groups:
            raise ValueError(f"分组 id 冲突: {group.id}")
        self._add_group_raw(group)
        self._record_history(
            lambda: self._remove_group_raw(group.id),
            lambda: self._add_group_raw(group),
        )
        return group

    def group(self, group_id: str):
        """按分组 ID 取分组，不存在返回 ``None``。"""
        return self._groups.get(str(group_id))

    def groups(self) -> list:
        """返回全部分组，保持创建顺序。"""
        return list(self._groups.values())

    def group_for_node(self, node_id: str):
        """返回节点所属分组，不属于任何分组时返回 ``None``。"""
        node_id = str(node_id)
        return next((group for group in self._groups.values()
                     if node_id in group.node_ids), None)

    def remove_group(self, group_id: str) -> bool:
        """解散分组，节点本身和边保持不变。"""
        group = self._remove_group_raw(str(group_id))
        if group is None:
            return False
        self._record_history(
            lambda: self._add_group_raw(group),
            lambda: self._remove_group_raw(group.id),
        )
        return True

    def ungroup(self, group_id: str) -> bool:
        """``remove_group`` 的语义别名。"""
        return self.remove_group(group_id)

    # -- 边 --------------------------------------------------------------
    def _replacement_edges(self, from_node, from_pin, to_node, to_pin, ignore_id=None):
        """只校验，不修改图。失败返回 None，成功返回需要替换的旧边。"""
        n1, n2 = self._nodes.get(from_node), self._nodes.get(to_node)
        if n1 is None or n2 is None:
            return None
        # 方向特定查找：输入 / 输出允许同名 id（如 "img" 进与 "img" 出）
        p_out = next((p for p in n1.outputs if p.id == from_pin), None)
        p_in = next((p for p in n2.inputs if p.id == to_pin), None)
        if p_out is None or p_in is None:
            return None
        if from_node == to_node:
            return None
        if not types_compatible(p_out.data_type, p_in.data_type):
            return None
        incident = [e for e in self.edges_of(to_node) if e.id != ignore_id]
        for edge in incident:
            if (edge.from_node == from_node and edge.from_pin == from_pin
                    and edge.to_node == to_node and edge.to_pin == to_pin):
                return None  # 完全重复
        if p_in.multi:
            return []
        return [e for e in incident if e.to_node == to_node and e.to_pin == to_pin]

    def add_edge(self, from_node: str, from_pin: str,
                 to_node: str, to_pin: str):
        """校验并建立连线，成功返回 ``Edge``，失败返回 ``None``。

        校验方向和类型，禁止自连与重复。非 multi 输入自动替换旧边。
        """
        replaced = self._replacement_edges(from_node, from_pin, to_node, to_pin)
        if replaced is None:
            return None
        positions = [(list(self._edges).index(item.id), item) for item in replaced]
        for old_edge in replaced:
            self._remove_edge_raw(old_edge.id)
        edge = Edge(_new_id(), from_node, from_pin, to_node, to_pin)
        self._add_edge_raw(edge)
        self._record_history(
            lambda: self._undo_add_edge(edge, positions),
            lambda: self._redo_add_edge(edge, replaced),
        )
        return edge

    def reconnect_edge(self, edge_id: str, *, from_node: str | None = None,
                       from_pin: str | None = None, to_node: str | None = None,
                       to_pin: str | None = None):
        """改接已有连线的一个或两个端点，未指定的参数维持原值。

        成功返回原 Edge，实际变更发射 edge_reconnected，替换单连接输入
        与改接合为一次撤销。无效端点、重复或不兼容时不改图，返回 None。
        """
        edge = self.edge(edge_id)
        if edge is None:
            return None
        before = (edge.from_node, edge.from_pin, edge.to_node, edge.to_pin)
        changes = (from_node, from_pin, to_node, to_pin)
        after = tuple(old if new is None else new for old, new in zip(before, changes))
        if after == before:
            return edge
        displaced = self._replacement_edges(*after, ignore_id=edge_id)
        if displaced is None:
            return None
        order = [(list(self._edges).index(item.id), item) for item in displaced]

        def apply(endpoints):
            self._unindex_edge(edge)
            edge.from_node, edge.from_pin, edge.to_node, edge.to_pin = endpoints
            self._restore_edge_order(edge)
            self._touch_revision()
            self.edge_reconnected.emit(edge)

        def redo():
            for item in displaced:
                self._remove_edge_raw(item.id)
            apply(after)

        def undo():
            apply(before)
            for index, item in order:
                self._add_edge_raw(item, position=index)

        redo()
        self._record_history(undo, redo)
        return edge

    def _undo_add_edge(self, edge: Edge, replaced: list) -> None:
        self._remove_edge_raw(edge.id)
        for position, old_edge in replaced:
            self._add_edge_raw(old_edge, position=position)

    def _redo_add_edge(self, edge: Edge, replaced: list) -> None:
        for old_edge in replaced:
            self._remove_edge_raw(old_edge.id)
        self._add_edge_raw(edge)

    def remove_edge(self, edge_id: str) -> bool:
        """移除边并发射 ``edge_removed``，不存在时返回 ``False``。"""
        return self.remove_items(edge_ids=(edge_id,))

    def edge(self, edge_id: str):
        """按 id 取边，不存在返回 ``None``。"""
        return self._edges.get(edge_id)

    def edges(self) -> list:
        """全部边列表（插入序）。"""
        return list(self._edges.values())

    def edges_of(self, node_id: str) -> list:
        """与某节点相连的全部边（两端任一命中）。"""
        return list(self._incident_edges.get(node_id, {}).values())

    def clear(self) -> None:
        """清空全部节点与边（逐条发射移除信号，界面自动同步）。"""
        if not self._nodes and not self._edges and not self._groups:
            return
        nodes = list(self._nodes.values())
        edges = list(self._edges.values())
        groups = list(self._groups.values())
        self._clear_raw()
        self._record_history(
            lambda: self._restore_state(nodes, edges, groups),
            lambda: self._clear_raw(),
        )

    def _restore_state(self, nodes: list, edges: list, groups: list = None) -> None:
        for node in nodes:
            self._add_node_raw(node)
        for edge in edges:
            self._add_edge_raw(edge)
        for group in groups or []:
            self._add_group_raw(group)

    # -- 序列化 ----------------------------------------------------------
    def to_dict(self) -> dict:
        """序列化为 JSON 友好字典（含节点分组）。"""
        return {
            "schema_version": self.SCHEMA_VERSION,
            "nodes": [n.to_dict() for n in self._nodes.values()],
            "edges": [e.to_dict() for e in self._edges.values()],
            "groups": [g.to_dict() for g in self._groups.values()],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BlueprintGraph":
        """由 ``to_dict`` 结果重建整张图（节点 / 边顺序保持）。"""
        if not isinstance(data, dict):
            raise ValueError("蓝图需要对象")
        try:
            return cls._decode_graph(data)
        except (KeyError, TypeError, OverflowError) as exc:
            raise ValueError(f"蓝图字段缺失或无效: {exc}") from exc

    @classmethod
    def _decode_graph(cls, data):
        version = int(data.get("schema_version", 0))
        if version < 0 or version > cls.SCHEMA_VERSION:
            raise ValueError(
                f"不支持的蓝图序列化版本: {version}，当前版本为 {cls.SCHEMA_VERSION}"
            )
        graph = cls()
        if "nodes" not in data:
            raise ValueError("蓝图缺少 nodes 数组")
        for nd in _records(data, "nodes"):
            graph.add_node(BlueprintNode.from_dict(nd))
        for ed in _records(data, "edges"):
            edge = Edge.from_dict(ed)
            if (not isinstance(edge.id, str) or not edge.id
                    or graph._replacement_edges(edge.from_node, edge.from_pin,
                                                edge.to_node, edge.to_pin) != []):
                raise ValueError(f"连线端点无效、重复或输入冲突: {edge.id}")
            graph._add_edge_raw(edge)
        for gd in _records(data, "groups"):
            if not isinstance(gd.get("node_ids", []), (list, tuple)):
                raise ValueError("分组成员需要节点 ID 列表")
            group = BlueprintGroup.from_dict(gd)
            if group.id in graph._groups:
                raise ValueError(f"分组 id 冲突: {group.id}")
            if len(set(group.node_ids)) != len(group.node_ids):
                raise ValueError(f"分组成员不能重复: {group.id}")
            for node_id in group.node_ids:
                if graph.node(node_id) is None:
                    raise ValueError(f"分组引用未知节点: {node_id}")
                if graph.group_for_node(node_id) is not None:
                    raise ValueError(f"节点属于多个分组: {node_id}")
            graph._add_group_raw(group)
        graph.clear_history()
        return graph
