# -*- coding: utf-8 -*-
"""蓝图节点视觉贡献契约与注册表。

``GraphNodeVisualContribution`` 只描述宿主提供的节点视觉工厂及其生命
周期钩子。它不包含业务数据、插件启停或权限判断。``GraphNodeVisualRegistry``
负责按稳定 ID 注册、查询和按 owner 清理贡献，后续画布渲染路径可以在不依赖
宿主插件管理器的情况下消费这些契约。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

__all__ = ["GraphNodeVisualContribution", "GraphNodeVisualRegistry"]


VisualFactory = Callable[[Any, Any], Any]
VisualCallback = Callable[[Any], Any]
NodePredicate = Callable[[Any], bool]


@dataclass(frozen=True)
class GraphNodeVisualContribution:
    """一个节点视觉贡献的稳定描述。

    ``factory`` 接收节点模型和由宿主决定的 parent，返回任意宿主视觉对象。
    UIKit 不保存业务数据，也不要求工厂必须创建 QWidget。``destroy`` 若提供，
    注册表的 ``destroy`` 会在宿主释放视觉对象时调用它。
    """

    visual_id: str
    node_type: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    icon: str | None = None
    factory: VisualFactory | None = None
    destroy: VisualCallback | None = None
    visible_when: NodePredicate | None = None
    enabled_when: NodePredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "visual_id": self.visual_id,
            "node_type": self.node_type,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.icon is not None:
            icon = str(self.icon).strip()
            object.__setattr__(self, "icon", icon or None)
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, node: Any) -> bool:
        """按节点状态判断贡献是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(node))

    def is_enabled(self, node: Any) -> bool:
        """按节点状态判断贡献是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(node))


class GraphNodeVisualRegistry(QObject):
    """宿主拥有的节点视觉贡献注册表。

    注册 ID 在一个注册表内必须唯一。不同 owner 不能静默覆盖既有贡献，
    这样宿主可以在加载阶段直接诊断冲突。清理只影响指定 owner，且可重复调用。
    """

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, GraphNodeVisualContribution] = {}

    @property
    def visual_ids(self) -> tuple[str, ...]:
        """按注册顺序返回视觉贡献 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[GraphNodeVisualContribution, ...]:
        """返回贡献描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(
        self, contribution: GraphNodeVisualContribution
    ) -> GraphNodeVisualContribution:
        """注册贡献并返回原对象。"""
        if not isinstance(contribution, GraphNodeVisualContribution):
            raise TypeError("contribution 必须是 GraphNodeVisualContribution")
        if contribution.visual_id in self._entries:
            raise ValueError(f"视觉贡献 ID 已存在: {contribution.visual_id!r}")
        if contribution.factory is None:
            raise ValueError("视觉贡献必须提供 factory")
        self._entries[contribution.visual_id] = contribution
        self.registered.emit(contribution.visual_id)
        return contribution

    def contribution(self, visual_id: str) -> GraphNodeVisualContribution | None:
        """按 ID 获取贡献描述。"""
        return self._entries.get(str(visual_id))

    def owner_visual_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的贡献 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            visual_id
            for visual_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, visual_id: str) -> bool:
        """注销贡献，重复注销安全返回 ``False``。"""
        visual_id = str(visual_id)
        if self._entries.pop(visual_id, None) is None:
            return False
        self.unregistered.emit(visual_id)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("clear_owner 不接受 None")
        visual_ids = self.owner_visual_ids(owner)
        for visual_id in visual_ids:
            self.unregister(visual_id)
        return visual_ids

    def is_visible(self, visual_id: str, node: Any) -> bool:
        """查询贡献在给定节点上的可见状态。"""
        contribution = self.contribution(visual_id)
        return contribution is not None and contribution.is_visible(node)

    def is_enabled(self, visual_id: str, node: Any) -> bool:
        """查询贡献在给定节点上的启用状态。"""
        contribution = self.contribution(visual_id)
        return contribution is not None and contribution.is_enabled(node)

    def create(self, visual_id: str, node: Any, parent: Any = None) -> Any:
        """调用贡献工厂创建视觉对象。

        不存在、未提供工厂或当前节点不可见时分别抛出明确错误或返回 ``None``。
        可见性由宿主节点状态决定，启用状态不会阻止视觉对象创建。
        """
        contribution = self.contribution(visual_id)
        if contribution is None:
            raise KeyError(f"未注册的视觉贡献: {visual_id!r}")
        node_type = getattr(node, "type_name", None)
        if node_type != contribution.node_type:
            raise ValueError(
                f"视觉贡献 {contribution.visual_id!r} 不适用于节点类型 "
                f"{node_type!r}"
            )
        if not contribution.is_visible(node):
            return None
        return contribution.factory(node, parent)

    def destroy(self, visual_id: str, visual: Any) -> bool:
        """调用贡献销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(visual_id)
        if contribution is None or contribution.destroy is None:
            return False
        contribution.destroy(visual)
        return True
