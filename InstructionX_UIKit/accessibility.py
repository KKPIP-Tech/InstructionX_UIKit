# -*- coding: utf-8 -*-
"""跨组件的 Qt 无障碍名称、描述和状态辅助。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtWidgets import QWidget

__all__ = ["set_accessible", "accessibility_state"]


def _announce(widget: QWidget, text: str) -> None:
    """只有可见组件的离散状态变化才向已开启的读屏服务主动播报。"""
    if text and widget.isVisible() and QAccessible.isActive():
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, text))


def set_accessible(
    widget: QWidget,
    name: str | None = None,
    description: str | None = None,
) -> QWidget:
    """为控件设置可选的无障碍名称和描述并返回控件本身。"""
    if not isinstance(widget, QWidget):
        raise TypeError("widget 必须是 QWidget")
    if name is not None:
        widget.setAccessibleName(str(name))
    if description is not None:
        widget.setAccessibleDescription(str(description))
    return widget


def accessibility_state(widget: QWidget) -> dict[str, Any]:
    """返回可复核的无障碍名称、角色和常用状态快照。"""
    if not isinstance(widget, QWidget):
        raise TypeError("widget 必须是 QWidget")
    state: dict[str, Any] = {
        "name": widget.accessibleName(),
        "description": widget.accessibleDescription(),
        "role": str(widget.property("accessible_role") or
                     widget.metaObject().className()),
        "enabled": widget.isEnabled(),
        "visible": widget.isVisible(),
        "focusable": widget.focusPolicy() != Qt.NoFocus,
    }
    if hasattr(widget, "isCheckable"):
        state["checkable"] = bool(widget.isCheckable())
    if hasattr(widget, "isChecked"):
        state["checked"] = bool(widget.isChecked())
    expanded = widget.property("expanded")
    if expanded is not None:
        state["expanded"] = bool(expanded)
    return state
