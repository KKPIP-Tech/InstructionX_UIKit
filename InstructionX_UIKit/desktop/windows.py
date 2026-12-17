# -*- coding: utf-8 -*-
"""跨平台工作区多窗口布局模型与宿主管理器。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QPoint, QObject, Signal
from PySide6.QtGui import QGuiApplication, QScreen
from PySide6.QtWidgets import QWidget

__all__ = [
    "WindowPlacement",
    "WorkspaceWindowLayout",
    "WorkspaceWindowManager",
]

_CURRENT_VERSION = 1


def _text(value: Any, name: str) -> str:
    result = str(value).strip()
    if not result:
        raise ValueError(f"{name} 不能为空")
    return result


def _geometry(value: Any) -> tuple[int, int, int, int]:
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise ValueError("geometry 必须是四元数组")
    if len(value) != 4:
        raise ValueError("geometry 必须是四元数组")
    x, y, width, height = (int(item) for item in value)
    if width <= 0 or height <= 0:
        raise ValueError("geometry 的宽高必须为正数")
    return x, y, width, height


@dataclass(frozen=True)
class WindowPlacement:
    """一个顶层工作区窗口的可序列化位置。"""

    window_id: str
    workspace_id: str = "default"
    screen_name: str | None = None
    geometry: tuple[int, int, int, int] = (0, 0, 800, 600)
    visible: bool = True
    state_reference: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "window_id", _text(self.window_id, "window_id"))
        object.__setattr__(
            self, "workspace_id", _text(self.workspace_id, "workspace_id")
        )
        object.__setattr__(
            self,
            "screen_name",
            None if self.screen_name is None else str(self.screen_name).strip() or None,
        )
        object.__setattr__(self, "geometry", _geometry(self.geometry))
        object.__setattr__(self, "visible", bool(self.visible))
        object.__setattr__(
            self,
            "state_reference",
            None
            if self.state_reference is None
            else _text(self.state_reference, "state_reference"),
        )

    def to_dict(self) -> dict[str, Any]:
        """转换为稳定的 JSON 友好字典。"""
        return {
            "window_id": self.window_id,
            "workspace_id": self.workspace_id,
            "screen_name": self.screen_name,
            "geometry": list(self.geometry),
            "visible": self.visible,
            "state_reference": self.state_reference,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WindowPlacement":
        """从 JSON 友好字典构造窗口位置。"""
        if not isinstance(payload, Mapping):
            raise ValueError("窗口布局必须是对象")
        return cls(
            window_id=payload.get("window_id", ""),
            workspace_id=payload.get("workspace_id", "default"),
            screen_name=payload.get("screen_name"),
            geometry=payload.get("geometry", (0, 0, 800, 600)),
            visible=payload.get("visible", True),
            state_reference=payload.get("state_reference"),
        )


class WorkspaceWindowLayout:
    """独立于 QWidget 树保存多窗口位置的布局模型。"""

    CURRENT_VERSION = _CURRENT_VERSION

    def __init__(self, workspace_id: str = "default", layout_version: int = _CURRENT_VERSION):
        self.workspace_id = _text(workspace_id, "workspace_id")
        self.layout_version = int(layout_version)
        if self.layout_version != _CURRENT_VERSION:
            raise ValueError(f"不支持的窗口布局版本: {self.layout_version}")
        self._windows: dict[str, WindowPlacement] = {}
        self._diagnostics: list[str] = []

    @property
    def window_ids(self) -> tuple[str, ...]:
        """按注册顺序返回窗口 ID。"""
        return tuple(self._windows)

    @property
    def windows(self) -> tuple[WindowPlacement, ...]:
        """返回窗口位置快照。"""
        return tuple(self._windows.values())

    @property
    def diagnostics(self) -> tuple[str, ...]:
        """返回从不完整快照读取时记录的诊断。"""
        return tuple(self._diagnostics)

    def window(self, window_id: str) -> WindowPlacement | None:
        """按 ID 返回窗口位置。"""
        return self._windows.get(str(window_id))

    def add_window(self, placement: WindowPlacement) -> None:
        """添加窗口位置，重复 ID 会显式失败。"""
        if not isinstance(placement, WindowPlacement):
            raise TypeError("placement 必须是 WindowPlacement")
        if placement.window_id in self._windows:
            raise ValueError(f"窗口 ID 已存在: {placement.window_id!r}")
        self._windows[placement.window_id] = placement

    def replace_window(self, placement: WindowPlacement) -> None:
        """替换已有窗口位置。"""
        if placement.window_id not in self._windows:
            raise KeyError(placement.window_id)
        self._windows[placement.window_id] = placement

    def remove_window(self, window_id: str) -> WindowPlacement | None:
        """移除窗口位置，重复移除安全返回 ``None``。"""
        return self._windows.pop(str(window_id), None)

    def to_dict(self) -> dict[str, Any]:
        """转换为 JSON 友好的布局快照。"""
        return {
            "workspace_id": self.workspace_id,
            "layout_version": self.layout_version,
            "windows": [item.to_dict() for item in self._windows.values()],
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WorkspaceWindowLayout":
        """从 JSON 快照读取窗口位置并记录单项诊断。"""
        if not isinstance(payload, Mapping):
            raise ValueError("窗口工作区布局必须是对象")
        version = payload.get("layout_version", payload.get("version", _CURRENT_VERSION))
        layout = cls(payload.get("workspace_id", "default"), version)
        windows = payload.get("windows", ())
        if not isinstance(windows, Sequence) or isinstance(
            windows, (str, bytes, bytearray)
        ):
            layout._diagnostics.append("windows 不是数组，已忽略")
            windows = ()
        for index, raw_window in enumerate(windows):
            try:
                layout.add_window(WindowPlacement.from_dict(raw_window))
            except (TypeError, ValueError) as exc:
                layout._diagnostics.append(f"窗口 {index} 已忽略: {exc}")
        return layout


class WorkspaceWindowManager(QObject):
    """管理宿主提供的顶层 QWidget，并在屏幕变化后恢复其几何。"""

    window_added = Signal(str)
    window_removed = Signal(str)
    window_layout_changed = Signal(str)

    def __init__(self, workspace_id: str = "default", parent=None) -> None:
        super().__init__(parent)
        self._workspace_id = _text(workspace_id, "workspace_id")
        self._windows: dict[str, QWidget] = {}

    @property
    def workspace_id(self) -> str:
        """返回工作区 ID。"""
        return self._workspace_id

    @property
    def window_ids(self) -> tuple[str, ...]:
        """按注册顺序返回当前窗口 ID。"""
        return tuple(self._windows)

    def register_window(self, window_id: str, window: QWidget) -> bool:
        """注册宿主提供的顶层窗口。"""
        window_id = _text(window_id, "window_id")
        if not isinstance(window, QWidget):
            raise TypeError("window 必须是 QWidget")
        if not window.isWindow():
            raise ValueError("window 必须是顶层 QWidget")
        if window_id in self._windows:
            raise ValueError(f"窗口 ID 已存在: {window_id!r}")
        self._windows[window_id] = window
        window.setProperty("workspace_window_id", window_id)
        self.window_added.emit(window_id)
        return True

    def window(self, window_id: str) -> QWidget | None:
        """按 ID 返回宿主窗口。"""
        return self._windows.get(str(window_id))

    def remove_window(self, window_id: str) -> QWidget | None:
        """解除窗口注册但不关闭或销毁窗口。"""
        window_id = str(window_id)
        window = self._windows.pop(window_id, None)
        if window is None:
            return None
        window.setProperty("workspace_window_id", None)
        self.window_removed.emit(window_id)
        return window

    def set_window_visible(self, window_id: str, visible: bool) -> bool:
        """设置窗口可见性。"""
        window = self.window(window_id)
        if window is None:
            return False
        window.setVisible(bool(visible))
        self.window_layout_changed.emit(str(window_id))
        return True

    def screen_names(self) -> tuple[str, ...]:
        """返回当前 Qt 报告的屏幕名称。"""
        return tuple(
            name
            for name in (screen.name() for screen in QGuiApplication.screens())
            if name
        )

    def save_layout(self) -> WorkspaceWindowLayout:
        """读取当前窗口几何和屏幕名称。"""
        layout = WorkspaceWindowLayout(self._workspace_id)
        for window_id, window in self._windows.items():
            rect = window.frameGeometry()
            screen = window.screen() or QGuiApplication.screenAt(rect.center())
            layout.add_window(
                WindowPlacement(
                    window_id=window_id,
                    workspace_id=self._workspace_id,
                    screen_name=screen.name() if screen is not None else None,
                    geometry=(rect.x(), rect.y(), rect.width(), rect.height()),
                    visible=window.isVisible(),
                )
            )
        return layout

    def restore_layout(self, layout: WorkspaceWindowLayout) -> tuple[str, ...]:
        """恢复已注册窗口，缺失窗口只返回诊断并继续处理其余项。"""
        if not isinstance(layout, WorkspaceWindowLayout):
            raise TypeError("layout 必须是 WorkspaceWindowLayout")
        diagnostics: list[str] = []
        for placement in layout.windows:
            window = self.window(placement.window_id)
            if window is None:
                diagnostics.append(f"窗口不存在: {placement.window_id}")
                continue
            self._restore_geometry(window, placement)
            window.setVisible(placement.visible)
            self.window_layout_changed.emit(placement.window_id)
        return tuple(diagnostics)

    @staticmethod
    def _restore_geometry(window: QWidget, placement: WindowPlacement) -> None:
        x, y, width, height = placement.geometry
        screen = WorkspaceWindowManager._screen_for(placement.screen_name, x, y)
        if screen is not None:
            available = screen.availableGeometry()
            width = min(width, available.width())
            height = min(height, available.height())
            x = max(available.left(), min(x, available.right() - width + 1))
            y = max(available.top(), min(y, available.bottom() - height + 1))
        window.setGeometry(x, y, width, height)

    @staticmethod
    def _screen_for(screen_name: str | None, x: int, y: int) -> QScreen | None:
        screens = QGuiApplication.screens()
        if screen_name:
            for screen in screens:
                if screen.name() == screen_name:
                    return screen
        return QGuiApplication.screenAt(QPoint(x, y)) or QGuiApplication.primaryScreen()
