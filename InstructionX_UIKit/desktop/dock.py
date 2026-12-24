# -*- coding: utf-8 -*-
"""基于 Qt QDockWidget 的轻量 DockManager。

``DockManager`` 只管理调用方提供的 QWidget 面板与工作区布局，不创建业务
内容、不执行插件逻辑，也不依赖宿主的插件管理器。面板通过 owner ID 注册，
可以按 owner 幂等清理，并与 ``WorkspaceLayout`` 互相转换。
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QByteArray, QCoreApplication, QEvent, QPoint, QTimer, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QLabel,
    QMainWindow,
    QScrollArea,
    QSizePolicy,
    QToolBar,
    QToolButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit.theme import T, set_font, set_property
from ..i18n import bind_text, tr, watch
from ._window_geometry import restore_client_geometry
from .screen_adaptation import set_screen_adaptation
from .layout import _DOCK_STATE_LIMIT, PanelPlacement, WorkspaceLayout

__all__ = [
    "DockPanelSpec",
    "MissingDockPanel",
    "AutoHideDockWidget",
    "DockManager",
]

_AREA_TO_QT = {
    "left": Qt.LeftDockWidgetArea,
    "right": Qt.RightDockWidgetArea,
    "top": Qt.TopDockWidgetArea,
    "bottom": Qt.BottomDockWidgetArea,
}
_QT_TO_AREA = {value: key for key, value in _AREA_TO_QT.items()}
_AREAS = frozenset((*_AREA_TO_QT, "float"))
_DOCK_STATE_VERSION = 1


@dataclass(frozen=True)
class DockPanelSpec:
    """Dock 面板注册描述。"""

    panel_id: str
    title: str
    owner: str = "core"
    area: str = "left"
    panel_type: str = "panel"
    closable: bool = True
    movable: bool = True
    floatable: bool = True
    auto_hide: bool = False

    def __post_init__(self) -> None:
        panel_id = str(self.panel_id).strip()
        title = str(self.title).strip()
        owner = str(self.owner).strip()
        area = str(self.area).strip()
        panel_type = str(self.panel_type).strip()
        if not panel_id or not title or not owner or not panel_type:
            raise ValueError("面板 ID、标题、owner 和类型不能为空")
        if area not in _AREAS:
            raise ValueError(f"未知停靠区域: {area!r}")
        object.__setattr__(self, "panel_id", panel_id)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "area", area)
        object.__setattr__(self, "panel_type", panel_type)
        object.__setattr__(self, "closable", bool(self.closable))
        object.__setattr__(self, "movable", bool(self.movable))
        object.__setattr__(self, "floatable", bool(self.floatable))
        object.__setattr__(self, "auto_hide", bool(self.auto_hide))


class MissingDockPanel(QFrame):
    """布局恢复时显示的通用缺失面板占位。"""

    def __init__(self, panel_id: str, parent=None) -> None:
        super().__init__(parent)
        self._panel_id = str(panel_id).strip()
        if not self._panel_id:
            raise ValueError("缺失面板 ID 不能为空")
        set_property(self, "role", "plain")
        root = QVBoxLayout(self)
        root.setContentsMargins(
            T("space.6"), T("space.6"), T("space.6"), T("space.6")
        )
        root.setSpacing(T("space.2"))
        title = QLabel(self)
        bind_text(title, "dock.unavailable")
        set_font(title, "md", "semibold")
        root.addWidget(title)
        self._detail = detail = QLabel(self)
        detail.setTextFormat(Qt.PlainText)
        self._retranslate()
        watch(self)
        set_property(detail, "role", "tertiary")
        set_font(detail, "sm")
        detail.setWordWrap(True)
        root.addWidget(detail)
        root.addStretch(1)

    def _retranslate(self):
        self._detail.setText(tr(self, "dock.missing_detail", panel_id=self._panel_id))

    @property
    def panel_id(self) -> str:
        """返回缺失面板的稳定 ID。"""
        return self._panel_id


@dataclass
class _DockEntry:
    spec: DockPanelSpec
    dock: QDockWidget


class _AutoHideTitleBar(QFrame):
    """自动隐藏 Dock 使用的轻量标题栏。"""

    entered = Signal()
    left = Signal()
    pin_requested = Signal()

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        set_property(self, "role", "dock-title")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(T("space.2"), 0, T("space.2"), 0)
        layout.setSpacing(T("space.1"))
        label = QLabel(title, self)
        if parent is not None:
            parent.windowTitleChanged.connect(label.setText)
        label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        set_font(label, "sm", "semibold")
        layout.addWidget(label)
        pin = QToolButton(self)
        bind_text(pin, "dock.pin")
        bind_text(pin, "dock.pin_name", "toolTip")
        bind_text(pin, "dock.pin_name", "accessibleName")
        pin.setAutoRaise(True)
        pin.clicked.connect(self.pin_requested)
        layout.addWidget(pin)

    def enterEvent(self, event) -> None:
        self.entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.left.emit()
        super().leaveEvent(event)


class AutoHideDockWidget(QDockWidget):
    """支持悬停展开的 Dock 控件。

    自动隐藏只控制面板内容的展开与收起，仍保留原生 ``QDockWidget``
    的停靠、浮动、键盘和平台窗口行为。宿主可以通过
    ``set_auto_hide_enabled`` 显式切换状态。
    """

    auto_hide_changed = Signal(bool)
    auto_hide_visibility_changed = Signal(bool)

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(title, parent)
        set_screen_adaptation(self)
        self._content: QWidget | None = None
        self._title_bar: _AutoHideTitleBar | None = None
        self._auto_hide_enabled = False
        self._content_revealed = True
        self._normal_size = self.size()
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(260)
        self._hide_timer.timeout.connect(self._collapse_if_outside)

    @property
    def auto_hide_enabled(self) -> bool:
        """返回是否启用悬停自动隐藏。"""
        return self._auto_hide_enabled

    @property
    def auto_hide_revealed(self) -> bool:
        """返回内容当前是否展开。"""
        return self._content_revealed

    def setWidget(self, widget: QWidget | None) -> None:  # noqa: N802
        if self._content is not None:
            self._content.removeEventFilter(self)
        super().setWidget(widget)
        self._content = widget
        if self._auto_hide_enabled and widget is not None:
            widget.installEventFilter(self)

    def set_auto_hide_enabled(self, enabled: bool) -> None:
        """切换自动隐藏状态，启用时保留面板内容和停靠位置。"""
        enabled = bool(enabled)
        if enabled == self._auto_hide_enabled:
            return
        self._hide_timer.stop()
        self._auto_hide_enabled = enabled
        if enabled:
            self._normal_size = self.size()
            self._install_title_bar()
            if self._content is not None:
                self._content.installEventFilter(self)
            self._reveal()
        else:
            if self._content is not None:
                self._content.removeEventFilter(self)
                self._content.show()
            self._content_revealed = True
            self._remove_title_bar()
            self.updateGeometry()
            self.auto_hide_visibility_changed.emit(True)
        self.auto_hide_changed.emit(enabled)

    def reveal_auto_hide(self) -> None:
        """显式展开自动隐藏面板。"""
        if self._auto_hide_enabled:
            self._reveal()

    def collapse_auto_hide(self) -> None:
        """显式收起自动隐藏面板。"""
        if self._auto_hide_enabled:
            self._collapse()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if self._auto_hide_enabled and watched in (self._title_bar, self._content):
            if event.type() == QEvent.Enter:
                self._reveal()
            elif event.type() == QEvent.Leave:
                self._hide_timer.start()
        return super().eventFilter(watched, event)

    def _update_missing_title(self):
        self.setWindowTitle(tr(self, "dock.missing_title", panel_id=self.objectName()))

    def _install_title_bar(self) -> None:
        if self._title_bar is not None:
            return
        title_bar = _AutoHideTitleBar(self.windowTitle(), self)
        title_bar.entered.connect(self._reveal)
        title_bar.left.connect(lambda: self._hide_timer.start())
        title_bar.pin_requested.connect(lambda: self.set_auto_hide_enabled(False))
        self._title_bar = title_bar
        self.setTitleBarWidget(title_bar)
        title_bar.installEventFilter(self)

    def _remove_title_bar(self) -> None:
        if self._title_bar is None:
            return
        self._title_bar.removeEventFilter(self)
        self._title_bar.deleteLater()
        self._title_bar = None
        self.setTitleBarWidget(None)

    def _reveal(self) -> None:
        self._hide_timer.stop()
        if self._content is None:
            return
        if not self._content_revealed:
            self._content.show()
            if self._normal_size.isValid():
                self.resize(self._normal_size)
            self._content_revealed = True
            self.updateGeometry()
            self.auto_hide_visibility_changed.emit(True)

    def _collapse_if_outside(self) -> None:
        if not self._auto_hide_enabled or self._pointer_inside():
            return
        self._collapse()

    def _collapse(self) -> None:
        if self._content is None or not self._content_revealed:
            return
        if self._normal_size.isValid():
            self._normal_size = self.size()
        self._content.hide()
        self._content_revealed = False
        self.resize(self._collapsed_size())
        self.updateGeometry()
        self.auto_hide_visibility_changed.emit(False)

    def _pointer_inside(self) -> bool:
        position = QCursor.pos()
        for widget in (self._title_bar, self._content):
            if widget is not None and widget.isVisible():
                local = widget.mapFromGlobal(position)
                if widget.rect().contains(local):
                    return True
        return False

    def _collapsed_size(self):
        title_size = (
            self._title_bar.sizeHint()
            if self._title_bar is not None
            else self.sizeHint()
        )
        return self._normal_size.__class__(
            max(120, title_size.width()), max(24, title_size.height() + 2)
        )


class DockManager(QWidget):
    """面向 ``QMainWindow`` 的 Dock 面板注册和布局管理器。"""

    panel_added = Signal(str)
    panel_removed = Signal(str)
    active_panel_changed = Signal(object)
    auto_hide_changed = Signal(str, bool)
    auto_hide_visibility_changed = Signal(str, bool)

    def __init__(self, host: QMainWindow, workspace_id: str = "default", parent=None):
        if not isinstance(host, QMainWindow):
            raise TypeError("DockManager 的 host 必须是 QMainWindow")
        super().__init__(parent or host)
        self._host = host
        self._workspace_id = str(workspace_id)
        self._entries: dict[str, _DockEntry] = {}
        self._missing_panel_ids: set[str] = set()
        self._split_operations: list[dict[str, str]] = []
        self._active_panel_id: str | None = None

    @property
    def host(self) -> QMainWindow:
        return self._host

    @property
    def panel_ids(self) -> tuple[str, ...]:
        return tuple(self._entries)

    @property
    def active_panel(self) -> str | None:
        """返回当前由宿主标记的活动面板 ID。"""
        return self._active_panel_id

    def set_active_panel(self, panel_id: str | None) -> bool:
        """设置活动面板，传入 ``None`` 可清除活动面板。"""
        if panel_id is None:
            self._set_active_panel(None)
            return True
        panel_id = str(panel_id)
        if panel_id not in self._entries:
            return False
        self._set_active_panel(panel_id)
        return True

    def add_panel(self, spec: DockPanelSpec, widget: QWidget) -> QDockWidget:
        """注册并挂载一个面板，重复 ID 会显式失败。"""
        if not isinstance(spec, DockPanelSpec):
            raise TypeError("spec 必须是 DockPanelSpec")
        if not isinstance(widget, QWidget):
            raise TypeError("widget 必须是 QWidget")
        if spec.panel_id in self._missing_panel_ids:
            self.remove_panel(spec.panel_id)
        if spec.panel_id in self._entries:
            raise ValueError(f"面板 ID 已存在: {spec.panel_id!r}")

        dock = AutoHideDockWidget(spec.title, self._host)
        dock.setObjectName(spec.panel_id)
        dock.setProperty("owner", spec.owner)
        dock.setProperty("panel_id", spec.panel_id)
        dock.setAllowedAreas(Qt.AllDockWidgetAreas)
        features = QDockWidget.NoDockWidgetFeatures
        if spec.closable:
            features |= QDockWidget.DockWidgetClosable
        if spec.movable:
            features |= QDockWidget.DockWidgetMovable
        if spec.floatable:
            features |= QDockWidget.DockWidgetFloatable
        dock.setFeatures(features)
        dock.setWidget(widget)

        area = _AREA_TO_QT.get(spec.area, Qt.LeftDockWidgetArea)
        self._host.addDockWidget(area, dock)
        if spec.area == "float":
            dock.setFloating(True)
        self._entries[spec.panel_id] = _DockEntry(spec, dock)
        dock.auto_hide_changed.connect(
            lambda enabled, panel_id=spec.panel_id: self.auto_hide_changed.emit(
                panel_id, enabled
            )
        )
        dock.auto_hide_visibility_changed.connect(
            lambda visible, panel_id=spec.panel_id: self.auto_hide_visibility_changed.emit(
                panel_id, visible
            )
        )
        if spec.auto_hide:
            dock.set_auto_hide_enabled(True)
        self.panel_added.emit(spec.panel_id)
        return dock

    def panel(self, panel_id: str) -> QDockWidget | None:
        """按 ID 获取 Dock 控件。"""
        entry = self._entries.get(str(panel_id))
        return entry.dock if entry is not None else None

    def spec(self, panel_id: str) -> DockPanelSpec | None:
        """按 ID 获取注册描述。"""
        entry = self._entries.get(str(panel_id))
        return entry.spec if entry is not None else None

    def owner_panel_ids(self, owner: str) -> tuple[str, ...]:
        """返回 owner 拥有的面板 ID。"""
        owner = str(owner)
        return tuple(
            panel_id
            for panel_id, entry in self._entries.items()
            if entry.spec.owner == owner
        )

    def set_panel_visible(self, panel_id: str, visible: bool) -> bool:
        """设置面板可见性，面板不存在时返回 ``False``。"""
        dock = self.panel(panel_id)
        if dock is None:
            return False
        dock.setVisible(bool(visible))
        return True

    def set_panel_area(
        self,
        panel_id: str,
        area: str,
        *,
        floating_geometry: Sequence[int] | None = None,
    ) -> bool:
        """以跨平台 Qt API 将面板停靠到区域或浮动。"""

        dock = self.panel(panel_id)
        normalized = str(area).strip().lower()
        if dock is None or normalized not in _AREAS:
            return False
        if normalized == "float":
            geometry = floating_geometry
            if geometry is None:
                geometry = self._default_floating_geometry(dock)
            if isinstance(geometry, (str, bytes, bytearray)) or not isinstance(
                geometry, Sequence
            ):
                raise ValueError("浮动几何必须是四元数组")
            try:
                geometry = tuple(int(value) for value in geometry)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("浮动几何必须是整数四元数组") from exc
            if len(geometry) != 4 or geometry[2] <= 0 or geometry[3] <= 0:
                raise ValueError("浮动几何的宽高必须为正数")
            dock.setFloating(True)
            self._restore_floating_geometry(dock, geometry)
            return True
        qt_area = _AREA_TO_QT[normalized]
        if dock.isFloating():
            dock.setFloating(False)
        self._host.addDockWidget(qt_area, dock)
        return True

    def _default_floating_geometry(self, dock: QDockWidget) -> tuple[int, int, int, int]:
        """将嵌入位置换到桌面坐标，避免把非活动标签的临时负坐标当成屏幕位置。"""
        if dock.isFloating():
            return dock.geometry().getRect()
        anchor = dock
        if not self._host.rect().intersects(dock.geometry()):
            anchor = next((peer for peer in self._host.tabifiedDockWidgets(dock)
                           if self._host.rect().intersects(peer.geometry())), None)
        position = (anchor or self._host).mapToGlobal(QPoint())
        size = (anchor or dock).size()
        return position.x(), position.y(), size.width(), size.height()

    def panel_area(self, panel_id: str) -> str | None:
        """返回面板当前停靠区域或 ``float``。"""

        dock = self.panel(panel_id)
        if dock is None:
            return None
        if dock.isFloating():
            return "float"
        return _QT_TO_AREA.get(self._host.dockWidgetArea(dock))

    def set_panel_auto_hide(self, panel_id: str, enabled: bool) -> bool:
        """设置面板的悬停自动隐藏状态。"""
        dock = self.panel(panel_id)
        if not isinstance(dock, AutoHideDockWidget):
            return False
        dock.set_auto_hide_enabled(enabled)
        return True

    def panel_auto_hide(self, panel_id: str) -> bool:
        """返回面板是否启用悬停自动隐藏。"""
        dock = self.panel(panel_id)
        return isinstance(dock, AutoHideDockWidget) and dock.auto_hide_enabled

    def split_panel(
        self,
        panel_id: str,
        target_id: str,
        orientation: str | Qt.Orientation = "horizontal",
    ) -> bool:
        """把面板拆分到目标面板旁边。

        ``panel_id`` 是被移动的面板，``target_id`` 是已有的停靠面板。
        两个 ID 必须不同且都已注册，方向支持 ``horizontal``、``vertical``
        或 Qt 的 ``Qt.Horizontal``、``Qt.Vertical``。
        """
        return self._split_panel(panel_id, target_id, orientation, record=True)

    def _split_peers(self, target: QDockWidget) -> list[QDockWidget]:
        """取得目标的同组标签，包含 Qt 常规查询会省略的已隐藏面板。"""
        area = self._host.dockWidgetArea(target)
        peers = self._host.tabifiedDockWidgets(target)
        siblings = [
            entry.dock for entry in self._entries.values()
            if not entry.dock.isFloating() and self._host.dockWidgetArea(entry.dock) == area
        ]
        if not any(dock.isHidden() for dock in siblings):
            return peers
        # 在不可见容器中读取当前 Qt 布局。不要临时显示真实内容，避免触发
        # 宿主的可见性处理、窗口激活或昂贵的视图初始化。
        by_name = {dock.objectName(): dock for dock in siblings}
        if len(by_name) != len(siblings) or not all(by_name):
            return peers
        probe = QMainWindow(self, Qt.Widget)
        probe.hide()
        probe.setAttribute(Qt.WA_DontShowOnScreen)
        try:
            copies = {}
            for name in by_name:
                dock = QDockWidget(probe)
                dock.setObjectName(name)
                probe.addDockWidget(area, dock)
                copies[name] = dock
            state = self._host.saveState(_DOCK_STATE_VERSION)
            if not probe.restoreState(state, _DOCK_STATE_VERSION):
                return peers
            for dock in copies.values():
                dock.show()
            probe.layout().activate()
            group = probe.tabifiedDockWidgets(copies[target.objectName()])
            return [by_name[dock.objectName()] for dock in group] or peers
        finally:
            probe.deleteLater()

    def _split_panel(
        self,
        panel_id: str,
        target_id: str,
        orientation: str | Qt.Orientation,
        *,
        record: bool,
    ) -> bool:
        qt_orientation = self._orientation(orientation)
        panel = self.panel(panel_id)
        target = self.panel(target_id)
        if panel is None or target is None or panel is target:
            return False
        if panel.isFloating() or target.isFloating():
            return False
        area = self._host.dockWidgetArea(target)
        if area not in _QT_TO_AREA:
            return False
        # 目标仍有标签时，Qt 的 splitDockWidget 只会再添加一个标签。
        # 先将组内的同伴临时停靠到相同区域，拆分后再重建剩余标签。
        peers = self._split_peers(target)
        active = next((dock for dock in (target, *peers)
                       if dock is not panel and not dock.visibleRegion().isEmpty()), None)
        for dock in peers:
            self._host.addDockWidget(area, dock)
        self._host.splitDockWidget(target, panel, qt_orientation)
        for dock in peers:
            if dock is not panel:
                self._host.tabifyDockWidget(target, dock)
        if peers and active is not None:
            active.raise_()
        if (self._host.dockWidgetArea(panel) != area
                or panel in self._host.tabifiedDockWidgets(target)):
            return False
        if record:
            panel_id = str(panel_id)
            target_id = str(target_id)
            self._split_operations = [
                operation
                for operation in self._split_operations
                if operation["panel_id"] != panel_id
            ]
            self._split_operations.append(
                {
                    "panel_id": panel_id,
                    "target_id": target_id,
                    "orientation": (
                        "horizontal"
                        if qt_orientation == Qt.Horizontal
                        else "vertical"
                    ),
                }
            )
        return True

    def tabify_panels(self, panel_ids: Sequence[str]) -> tuple[str, ...]:
        """按给定顺序把多个面板归入同一 Tab 组。

        返回未注册的面板 ID。已注册面板会继续执行，调用方可以据此对
        可选面板做诊断，而不会因为一个缺失面板破坏整个工作区。
        """
        if isinstance(panel_ids, (str, bytes, bytearray)) or not isinstance(
            panel_ids, Sequence
        ):
            raise TypeError("panel_ids 必须是面板 ID 数组")
        docks: list[QDockWidget] = []
        missing: list[str] = []
        seen: set[str] = set()
        for raw_panel_id in panel_ids:
            panel_id = str(raw_panel_id)
            if panel_id in seen:
                continue
            seen.add(panel_id)
            dock = self.panel(panel_id)
            if dock is None:
                missing.append(panel_id)
            elif dock.isFloating():
                missing.append(panel_id)
            else:
                docks.append(dock)
        if len(docks) >= 2:
            base = docks[0]
            for dock in docks[1:]:
                self._host.tabifyDockWidget(base, dock)
        return tuple(missing)

    def remove_panel(self, panel_id: str) -> bool:
        """移除面板，重复移除安全返回 ``False``。"""
        panel_id = str(panel_id)
        entry = self._entries.pop(panel_id, None)
        if entry is None:
            return False
        if self._active_panel_id == panel_id:
            self._set_active_panel(None)
        self._missing_panel_ids.discard(panel_id)
        self._split_operations = [
            operation
            for operation in self._split_operations
            if operation["panel_id"] != panel_id and operation["target_id"] != panel_id
        ]
        self._host.removeDockWidget(entry.dock)
        self.panel_removed.emit(panel_id)
        entry.dock.deleteLater()
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部面板，重复调用保持幂等。"""
        panel_ids = self.owner_panel_ids(owner)
        for panel_id in panel_ids:
            self.remove_panel(panel_id)
        return panel_ids

    def _window_scope(self, include_toolbars: bool) -> tuple[str, ...] | None:
        """Qt 状态包含整个主窗口，避免覆盖未托管面板或宿主工具栏。"""
        direct = Qt.FindChildOption.FindDirectChildrenOnly
        managed = {entry.dock for entry in self._entries.values()}
        if not managed or self._missing_panel_ids:
            return None
        if set(self._host.findChildren(QDockWidget, options=direct)) != managed:
            return None
        if any(e.dock.objectName() != key for key, e in self._entries.items()):
            return None
        bars = self._host.findChildren(QToolBar, options=direct)
        if bars and not include_toolbars:
            return None
        names = tuple(sorted(bar.objectName() for bar in bars))
        if not all(names) or len(set(names)) != len(names):
            return None
        return names

    @staticmethod
    def _state_digest(layout: WorkspaceLayout, bars: tuple[str, ...], data: bytes) -> str:
        # 面板位置或拆分关系被迁移后，优先采用新的结构化布局。
        description = (layout.workspace_id, [p.to_dict() for p in layout.panels],
                       layout.split_tree, bars)
        encoded = json.dumps(description, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded + data).hexdigest()

    def _restore_window_state(
        self, layout: WorkspaceLayout, include_toolbars: bool,
    ) -> bool:
        """当面板、工具栏和结构化布局仍一致时，恢复用户手动调整的精确布局。"""
        if not layout._dock_state or layout.workspace_id != self._workspace_id:
            return False
        if set(layout.panel_ids) != set(self._entries):
            return False
        bars = self._window_scope(include_toolbars)
        if bars is None:
            return False
        digest, _, encoded = layout._dock_state.partition(".")
        if len(digest) != 64 or not encoded:
            return False
        try:
            data = base64.b64decode(encoded, validate=True)
            if not data or digest != self._state_digest(layout, bars, data):
                return False
        except (TypeError, ValueError):
            return False
        state = QByteArray(data)
        size = self._host.size()
        if not self._host.restoreState(state, _DOCK_STATE_VERSION):
            return False
        # 可伸缩滚动区可能还在等待内容高度和滚动条联动。只送达祖先
        # 滚动区已有的布局请求，不能在这里推进输入、定时器等其它事件。
        parent = self._host
        while not parent.isWindow():
            parent = parent.parentWidget()
            if parent is None:
                break
            if isinstance(parent, QScrollArea) and parent.widgetResizable():
                QCoreApplication.sendPostedEvents(parent, QEvent.LayoutRequest)
        # 嵌入式 QMainWindow 的父布局可在 restoreState 内改变宿主尺寸。
        # 此时 Qt 仍按旧矩形分配面板。仅在尺寸确实改变时用新矩形重放一次，
        # 避免按两次比例缩放引入累计取整偏差。
        if self._host.size() != size:
            self._host.layout().setGeometry(self._host.contentsRect())
            if not self._host.restoreState(state, _DOCK_STATE_VERSION):
                return False
        # Qt 的状态可能来自已断开的显示器，浮动面板仍按当前屏幕约束。
        for placement in layout.panels:
            dock = self._entries[placement.panel_id].dock
            if dock.isFloating() and placement.floating_geometry is not None:
                self._restore_floating_geometry(dock, placement.floating_geometry)
        return True

    def save_layout(self, *, include_toolbars: bool = False) -> WorkspaceLayout:
        """保存面板模型和可用的精确布局。含工具栏的宿主需显式允许一并保存。"""
        layout = WorkspaceLayout(self._workspace_id)
        for panel_id, entry in self._entries.items():
            dock = entry.dock
            if dock.isFloating():
                area = "float"
                rect = dock.geometry()
                geometry = (rect.x(), rect.y(), rect.width(), rect.height())
            else:
                qt_area = self._host.dockWidgetArea(dock)
                area = _QT_TO_AREA.get(qt_area, entry.spec.area)
                geometry = None
            tab_group = self._tab_group(dock)
            layout.add_panel(
                PanelPlacement(
                    panel_id=panel_id,
                    panel_type=entry.spec.panel_type,
                    area=area,
                    tab_group=tab_group,
                    visible=not dock.isHidden(),
                    floating_geometry=geometry,
                    auto_hide=(
                        dock.auto_hide_enabled
                        if isinstance(dock, AutoHideDockWidget)
                        else False
                    ),
                )
            )
        # 鼠标重新停靠、浮动或合并标签后，原拆分记录可能已过期。
        operations = []
        for operation in self._split_operations:
            panel = layout.panel(operation["panel_id"])
            target = layout.panel(operation["target_id"])
            if panel is None or target is None or panel.area == "float":
                continue
            if panel.area != target.area:
                continue
            if panel.tab_group and panel.tab_group == target.tab_group:
                continue
            operations.append(dict(operation))
        if operations:
            layout.set_split_tree(
                {
                    "version": 1,
                    "operations": operations,
                }
            )
        if self._active_panel_id in self._entries:
            layout.set_active_panel(self._active_panel_id)
        bars = self._window_scope(include_toolbars)
        if bars is not None:
            data = bytes(self._host.saveState(_DOCK_STATE_VERSION))
            if data and 65 + 4 * ((len(data) + 2) // 3) <= _DOCK_STATE_LIMIT:
                digest = self._state_digest(layout, bars, data)
                layout._dock_state = digest + "." + base64.b64encode(data).decode("ascii")
        return layout

    def restore_layout(
        self,
        layout: WorkspaceLayout,
        *,
        show_missing: bool = False,
        include_toolbars: bool = False,
    ) -> tuple[str, ...]:
        """恢复布局，并返回缺失面板或不支持区域诊断。

        ``show_missing`` 为真时，缺失面板会创建通用占位并继续恢复其余
        面板。宿主稍后注册同 ID 的真实面板时，占位会自动移除。
        含工具栏的窗口要恢复 Qt 精确布局，保存和恢复时均需显式启用
        ``include_toolbars``，并为每个工具栏设置唯一的对象名。
        """
        if not isinstance(layout, WorkspaceLayout):
            raise TypeError("layout 必须是 WorkspaceLayout")
        for panel_id in tuple(self._missing_panel_ids):
            self.remove_panel(panel_id)
        self._split_operations = []
        self._set_active_panel(None)
        diagnostics = []
        tab_groups: dict[str, list[QDockWidget]] = {}
        for placement in layout.panels:
            dock = self.panel(placement.panel_id)
            missing = dock is None
            if dock is None:
                diagnostics.append(tr(self, "dock.unknown", panel_id=placement.panel_id))
                if show_missing:
                    dock = self._add_missing_panel(placement)
                if dock is None:
                    continue
            if placement.area == "float":
                dock.setFloating(True)
                if placement.floating_geometry is not None:
                    self._restore_floating_geometry(dock, placement.floating_geometry)
            else:
                if dock.isFloating():
                    dock.setFloating(False)
                qt_area = _AREA_TO_QT.get(placement.area)
                if qt_area is None:
                    if missing:
                        dock.setVisible(placement.visible)
                        continue
                    diagnostics.append(
                        tr(self, "dock.area", panel_id=placement.panel_id, area=placement.area)
                    )
                    continue
                self._host.addDockWidget(qt_area, dock)
            dock.setVisible(placement.visible)
            self.set_panel_auto_hide(placement.panel_id, placement.auto_hide)
            if placement.tab_group:
                tab_groups.setdefault(placement.tab_group, []).append(dock)

        split_tree = layout.split_tree
        operations = split_tree.get("operations") if isinstance(split_tree, Mapping) else None
        if operations is not None:
            if isinstance(operations, (str, bytes, bytearray)) or not isinstance(
                operations, Sequence
            ):
                diagnostics.append(tr(self, "dock.operations"))
            else:
                for index, raw_operation in enumerate(operations):
                    if not isinstance(raw_operation, Mapping):
                        diagnostics.append(tr(self, "dock.split_object", index=index))
                        continue
                    panel_id = str(raw_operation.get("panel_id", "")).strip()
                    target_id = str(raw_operation.get("target_id", "")).strip()
                    orientation = raw_operation.get("orientation", "horizontal")
                    if not panel_id or not target_id:
                        diagnostics.append(tr(self, "dock.split_id", index=index))
                        continue
                    try:
                        if not self._split_panel(
                            panel_id,
                            target_id,
                            orientation,
                            record=True,
                        ):
                            diagnostics.append(
                                tr(self, "dock.split_missing", panel_id=panel_id, target_id=target_id)
                            )
                    except ValueError as exc:
                        diagnostics.append(tr(self, "dock.split_error", index=index, error=exc))
        # 先恢复拆分区域，再恢复每个区域内部的标签，避免标签被二次拆走。
        for docks in tab_groups.values():
            if len(docks) < 2:
                continue
            base = docks[0]
            for dock in docks[1:]:
                self._host.tabifyDockWidget(base, dock)
        if not diagnostics:
            self._restore_window_state(layout, include_toolbars)
        active_panel = layout.active_panel
        if active_panel is not None:
            if self.panel(active_panel) is None:
                diagnostics.append(tr(self, "dock.active_missing", panel_id=active_panel))
            else:
                self._set_active_panel(active_panel)
        return tuple(diagnostics)

    def _set_active_panel(self, panel_id: str | None) -> None:
        """更新活动面板并向宿主发送一次状态变化通知。"""
        if self._active_panel_id == panel_id:
            return
        self._active_panel_id = panel_id
        self.active_panel_changed.emit(panel_id)

    @staticmethod
    def _restore_floating_geometry(
        dock: QDockWidget,
        geometry: Sequence[int],
    ) -> None:
        """恢复浮动 Dock 几何，并限制到当前可用屏幕区域。"""
        try:
            x, y, width, height = (int(value) for value in geometry)
        except (TypeError, ValueError):
            return
        if width <= 0 or height <= 0:
            return
        restore_client_geometry(dock, (x, y, width, height))

    def _add_missing_panel(self, placement: PanelPlacement) -> QDockWidget:
        area = placement.area if placement.area in _AREAS else "left"
        spec = DockPanelSpec(
            panel_id=placement.panel_id,
            title=tr(self._host, "dock.missing_title", panel_id=placement.panel_id) or placement.panel_id,
            owner="missing",
            area=area,
            panel_type=placement.panel_type,
            movable=False,
            floatable=area == "float",
        )
        dock = self.add_panel(spec, MissingDockPanel(placement.panel_id))
        self._missing_panel_ids.add(placement.panel_id)
        dock._update_missing_title()
        watch(dock, "_update_missing_title")
        return dock

    def _tab_group(self, dock: QDockWidget) -> str | None:
        tabbed = self._host.tabifiedDockWidgets(dock)
        if not tabbed:
            return None
        ids = sorted([dock.objectName(), *(item.objectName() for item in tabbed)])
        return "tab:" + ",".join(ids)

    def _orientation(self, orientation: str | Qt.Orientation) -> Qt.Orientation:
        if isinstance(orientation, str):
            normalized = orientation.strip().lower()
            if normalized == "horizontal":
                return Qt.Horizontal
            if normalized == "vertical":
                return Qt.Vertical
        elif orientation in (Qt.Horizontal, Qt.Vertical):
            return orientation
        raise ValueError(tr(self, "dock.orientation"))
