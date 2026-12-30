# -*- coding: utf-8 -*-
"""独立于 QWidget 树的工作区布局模型。

布局模型只保存面板位置和宿主可恢复的透明引用，不创建窗口、不执行业务，
也不依赖插件管理器。DockManager、浮动窗口和布局持久化可以在此契约上实现。
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from collections.abc import Mapping, Sequence
from typing import Any

from ..i18n import tr

__all__ = ["PanelPlacement", "WorkspaceLayout"]

_AREAS = frozenset(("left", "right", "top", "bottom", "center", "float"))
_CURRENT_VERSION = 1
_DOCK_STATE_LIMIT = 1_048_576


def _text(value: Any, name: str) -> str:
    result = str(value).strip()
    if not result:
        raise ValueError(tr(None, "layout.required", name=name))
    return result


def _layout_version(value: Any) -> int:
    """兼容整数形式的旧存档，拒绝布尔值、非有限数和有损截断。"""
    try:
        version = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(tr(None, "layout.version_int")) from exc
    if isinstance(value, bool) or (not isinstance(value, (str, bytes, bytearray)) and value != version):
        raise ValueError(tr(None, "layout.version_int"))
    return version


def _geometry(value: Any) -> tuple[int, int, int, int] | None:
    if value is None:
        return None
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise ValueError(tr(None, "layout.geometry_format"))
    if len(value) != 4:
        raise ValueError(tr(None, "layout.geometry_format"))
    try:
        x, y, width, height = (int(item) for item in value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(tr(None, "layout.geometry_format")) from exc
    if width <= 0 or height <= 0:
        raise ValueError(tr(None, "layout.geometry_size"))
    return x, y, width, height


@dataclass(frozen=True)
class PanelPlacement:
    """一个面板在工作区中的可序列化位置。"""

    panel_id: str
    panel_type: str = "panel"
    area: str = "center"
    tab_group: str | None = None
    visible: bool = True
    floating_geometry: tuple[int, int, int, int] | None = None
    state_reference: str | None = None
    auto_hide: bool = False

    def __post_init__(self) -> None:
        panel_id = _text(self.panel_id, "panel_id")
        panel_type = _text(self.panel_type, "panel_type")
        area = _text(self.area, "area")
        if area not in _AREAS:
            raise ValueError(tr(None, "layout.area", area=repr(area)))
        if area == "float" and self.floating_geometry is None:
            raise ValueError(tr(None, "layout.floating"))
        object.__setattr__(self, "panel_id", panel_id)
        object.__setattr__(self, "panel_type", panel_type)
        object.__setattr__(self, "area", area)
        object.__setattr__(
            self,
            "tab_group",
            None if self.tab_group is None else _text(self.tab_group, "tab_group"),
        )
        object.__setattr__(self, "visible", bool(self.visible))
        object.__setattr__(self, "floating_geometry", _geometry(self.floating_geometry))
        object.__setattr__(
            self,
            "state_reference",
            None
            if self.state_reference is None
            else _text(self.state_reference, "state_reference"),
        )
        object.__setattr__(self, "auto_hide", bool(self.auto_hide))

    def to_dict(self) -> dict[str, Any]:
        """转换为稳定的 JSON 友好字典。"""
        return {
            "panel_id": self.panel_id,
            "panel_type": self.panel_type,
            "area": self.area,
            "tab_group": self.tab_group,
            "visible": self.visible,
            "floating_geometry": list(self.floating_geometry)
            if self.floating_geometry is not None
            else None,
            "state_reference": self.state_reference,
            "auto_hide": self.auto_hide,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PanelPlacement":
        """从 JSON 友好字典构造面板位置。"""
        if not isinstance(payload, Mapping):
            raise ValueError(tr(None, "layout.object"))
        return cls(
            panel_id=payload.get("panel_id", ""),
            panel_type=payload.get("panel_type", "panel"),
            area=payload.get("area", "center"),
            tab_group=payload.get("tab_group"),
            visible=payload.get("visible", True),
            floating_geometry=payload.get("floating_geometry"),
            state_reference=payload.get("state_reference"),
            auto_hide=payload.get("auto_hide", False),
        )


class WorkspaceLayout:
    """工作区布局及其面板位置。

    ``from_dict`` 默认容忍单个损坏或缺失面板，跳过该条记录并保留诊断，
    这样一个插件面板失效时不会阻止其余工作区恢复。未知的顶层版本仍会
    明确拒绝，避免使用错误 Schema 静默覆盖布局。
    """

    CURRENT_VERSION = _CURRENT_VERSION

    def __init__(self, workspace_id: str = "default", layout_version: int = _CURRENT_VERSION):
        self.workspace_id = _text(workspace_id, "workspace_id")
        self.layout_version = _layout_version(layout_version)
        if self.layout_version != _CURRENT_VERSION:
            raise ValueError(tr(None, "layout.version", version=self.layout_version))
        self._panels: dict[str, PanelPlacement] = {}
        self._split_tree: dict[str, Any] | None = None
        self._active_panel: str | None = None
        self._dock_state: str | None = None
        self._diagnostics: list[str] = []

    @property
    def panel_ids(self) -> tuple[str, ...]:
        """按注册顺序返回面板 ID。"""
        return tuple(self._panels)

    @property
    def panels(self) -> tuple[PanelPlacement, ...]:
        """按注册顺序返回面板位置。"""
        return tuple(self._panels.values())

    @property
    def active_panel(self) -> str | None:
        return self._active_panel

    @property
    def split_tree(self) -> dict[str, Any] | None:
        return deepcopy(self._split_tree)

    @property
    def diagnostics(self) -> tuple[str, ...]:
        """返回最近一次恢复产生的诊断信息。"""
        return tuple(self._diagnostics)

    def panel(self, panel_id: str) -> PanelPlacement | None:
        """按 ID 获取面板位置，不存在时返回 ``None``。"""
        return self._panels.get(str(panel_id))

    def add_panel(self, placement: PanelPlacement) -> None:
        """注册面板位置，重复 ID 会显式失败。"""
        if not isinstance(placement, PanelPlacement):
            raise TypeError("placement 必须是 PanelPlacement")
        if placement.panel_id in self._panels:
            raise ValueError(tr(None, "layout.duplicate", panel_id=repr(placement.panel_id)))
        self._panels[placement.panel_id] = placement
        self._dock_state = None

    def remove_panel(self, panel_id: str) -> PanelPlacement | None:
        """移除面板并清理活动面板引用。"""
        removed = self._panels.pop(str(panel_id), None)
        if removed is not None:
            self._dock_state = None
        if self._active_panel == panel_id:
            self._active_panel = None
        return removed

    def replace_panel(self, placement: PanelPlacement) -> None:
        """替换已有面板位置，未知 ID 会显式失败。"""
        if placement.panel_id not in self._panels:
            raise KeyError(placement.panel_id)
        self._panels[placement.panel_id] = placement
        self._dock_state = None

    def set_active_panel(self, panel_id: str | None) -> None:
        """设置活动面板，活动 ID 必须已注册。"""
        if panel_id is not None and panel_id not in self._panels:
            raise KeyError(panel_id)
        self._active_panel = panel_id

    def set_split_tree(self, split_tree: Mapping[str, Any] | None) -> None:
        """设置拆分树快照，内容由 DockManager 解释。"""
        if split_tree is not None and not isinstance(split_tree, Mapping):
            raise TypeError("split_tree 必须是对象或 None")
        self._split_tree = deepcopy(dict(split_tree)) if split_tree is not None else None
        self._dock_state = None

    def to_dict(self) -> dict[str, Any]:
        """转换为 JSON 友好的布局快照。"""
        return {
            "workspace_id": self.workspace_id,
            "layout_version": self.layout_version,
            "panels": [panel.to_dict() for panel in self._panels.values()],
            "split_tree": deepcopy(self._split_tree),
            "active_panel": self._active_panel,
            **({"dock_state": self._dock_state} if self._dock_state else {}),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WorkspaceLayout":
        """从布局快照恢复，跳过不可恢复的单个面板并记录诊断。"""
        if not isinstance(payload, Mapping):
            raise ValueError(tr(None, "layout.workspace"))
        version = payload.get("layout_version", payload.get("version", _CURRENT_VERSION))
        layout = cls(payload.get("workspace_id", "default"), version)
        panels = payload.get("panels", ())
        if not isinstance(panels, Sequence) or isinstance(panels, (str, bytes, bytearray)):
            layout._diagnostics.append(tr(None, "layout.invalid_panels"))
            panels = ()
        for index, raw_panel in enumerate(panels):
            try:
                placement = PanelPlacement.from_dict(raw_panel)
                layout.add_panel(placement)
            except (TypeError, ValueError) as exc:
                layout._diagnostics.append(tr(None, "layout.skipped_panel", index=index, error=exc))
        raw_split_tree = payload.get("split_tree")
        if raw_split_tree is not None:
            if isinstance(raw_split_tree, Mapping):
                layout.set_split_tree(raw_split_tree)
            else:
                layout._diagnostics.append(tr(None, "layout.invalid_tree"))
        active_panel = payload.get("active_panel")
        if active_panel is not None:
            if isinstance(active_panel, str) and active_panel in layout._panels:
                layout._active_panel = active_panel
            else:
                layout._diagnostics.append(tr(None, "layout.no_active"))
        state = payload.get("dock_state")
        if state is not None and not layout._diagnostics:
            if isinstance(state, str) and 0 < len(state) <= _DOCK_STATE_LIMIT:
                layout._dock_state = state
            else:
                layout._diagnostics.append(tr(None, "layout.invalid_state"))
        return layout
