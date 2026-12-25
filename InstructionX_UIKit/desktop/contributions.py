# -*- coding: utf-8 -*-
"""宿主无关的页面 UI 贡献契约与注册表。

``PageContribution`` 只描述页面元数据、可见性／启用条件和由宿主提供的
QWidget 工厂。注册表不保存业务数据，不创建 Demo 内容，也不负责插件启停。
页面实例由调用方持有，卸载前可以通过显式销毁回调释放自己的资源。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
import weakref

from PySide6.QtCore import QObject, QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QContextMenuEvent, QIcon
from PySide6.QtWidgets import QMainWindow, QMenu, QMenuBar, QToolBar, QWidget
from shiboken6 import isValid as _is_valid

from .commands import CommandRegistry, CommandSpec
from .dock import DockManager, DockPanelSpec
from .tab_workspace import TabWorkspace

__all__ = [
    "PageContribution",
    "PageContributionRegistry",
    "PageContributionHost",
    "PanelContribution",
    "PanelContributionRegistry",
    "PanelContributionHost",
    "CommandContribution",
    "CommandContributionRegistry",
    "CommandContributionHost",
    "NavigationContribution",
    "NavigationContributionRegistry",
    "NavigationContributionHost",
    "MenuContribution",
    "MenuContributionRegistry",
    "MenuContributionHost",
    "ContextMenuRequest",
    "ContextMenuContribution",
    "ContextMenuContributionRegistry",
    "ContextMenuContributionHost",
    "ToolbarContribution",
    "ToolbarContributionRegistry",
    "ToolbarContributionHost",
    "PropertyEditorContribution",
    "PropertyEditorContributionRegistry",
    "PropertyEditorContributionHost",
    "EditorContribution",
    "EditorContributionRegistry",
    "EditorContributionHost",
]


PageFactory = Callable[[Any, QWidget | None], QWidget]
PageCallback = Callable[[QWidget], Any]
PagePredicate = Callable[[Any], bool]


@dataclass(frozen=True)
class PageContribution:
    """一个页面贡献的稳定描述。

    ``factory`` 接收宿主上下文和由宿主决定的 parent，必须返回 QWidget。
    上下文只由调用方解释，UIKit 不读取其中的数据。页面实例的所有权也
    保留在调用方，注册表不会追踪或自动销毁已创建的实例。
    """

    page_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    icon: str | None = None
    factory: PageFactory | None = None
    destroy: PageCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None
    closable: bool = True

    def __post_init__(self) -> None:
        values = {
            "page_id": self.page_id,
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
        object.__setattr__(self, "closable", bool(self.closable))

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断页面是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断页面是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class PageContributionRegistry(QObject):
    """按稳定 ID 管理页面贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, PageContribution] = {}

    @property
    def page_ids(self) -> tuple[str, ...]:
        """按注册顺序返回页面 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[PageContribution, ...]:
        """返回页面描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: PageContribution) -> PageContribution:
        """注册页面贡献并返回原对象。"""
        if not isinstance(contribution, PageContribution):
            raise TypeError("contribution 必须是 PageContribution")
        if contribution.page_id in self._entries:
            raise ValueError(f"页面贡献 ID 已存在: {contribution.page_id!r}")
        if contribution.factory is None:
            raise ValueError("页面贡献必须提供 factory")
        self._entries[contribution.page_id] = contribution
        self.registered.emit(contribution.page_id)
        return contribution

    def contribution(self, page_id: str) -> PageContribution | None:
        """按 ID 获取页面贡献描述。"""
        return self._entries.get(str(page_id))

    def owner_page_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的页面 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            page_id
            for page_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, page_id: str) -> bool:
        """注销页面贡献，重复注销安全返回 ``False``。"""
        page_id = str(page_id)
        if page_id not in self._entries:
            return False
        self.unregistered.emit(page_id)
        self._entries.pop(page_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部页面贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("clear_owner 不接受 None")
        page_ids = self.owner_page_ids(owner)
        for page_id in page_ids:
            self.unregister(page_id)
        return page_ids

    def is_visible(self, page_id: str, context: Any = None) -> bool:
        """查询页面在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(page_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, page_id: str, context: Any = None) -> bool:
        """查询页面在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(page_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        page_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QWidget | None:
        """调用页面工厂创建 QWidget。

        未注册页面抛出 ``KeyError``，不可见页面返回 ``None``。启用状态
        只提供查询，不阻止宿主按需创建页面。
        """
        contribution = self.contribution(page_id)
        if contribution is None:
            raise KeyError(f"未注册的页面贡献: {page_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = contribution.factory(context, parent)
        if not isinstance(widget, QWidget):
            raise TypeError("页面工厂必须返回 QWidget")
        return widget

    def destroy(self, page_id: str, widget: QWidget) -> bool:
        """调用页面销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(page_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(widget, QWidget):
            raise TypeError("页面实例必须是 QWidget")
        contribution.destroy(widget)
        return True


_UNSET = object()


class PageContributionHost(QObject):
    """把页面贡献挂载到 ``TabWorkspace`` 的轻量宿主适配器。

    宿主适配器只管理由自己创建的页面实例。页面被工作区移除时，它会调用
    注册表的显式销毁回调；未提供回调时使用 QWidget 的 ``deleteLater``。这
    个对象不注册导航、不保存业务状态，也不会注销注册表中的页面描述。
    """

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        workspace: TabWorkspace,
        registry: PageContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(workspace, TabWorkspace):
            raise TypeError("workspace 必须是 TabWorkspace")
        if not isinstance(registry, PageContributionRegistry):
            raise TypeError("registry 必须是 PageContributionRegistry")
        super().__init__(parent or workspace)
        self._workspace = workspace
        self._registry = registry
        self._widgets: dict[str, QWidget] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        workspace.tab_removed.connect(self._on_tab_removed)

    @property
    def workspace(self) -> TabWorkspace:
        """返回目标标签工作区。"""
        return self._workspace

    @property
    def registry(self) -> PageContributionRegistry:
        """返回页面贡献注册表。"""
        return self._registry

    @property
    def mounted_page_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前页面 ID。"""
        return tuple(self._widgets)

    def widget(self, page_id: str) -> QWidget | None:
        """返回已挂载页面实例。"""
        return self._widgets.get(str(page_id))

    def mount(
        self,
        page_id: str,
        context: Any = None,
        *,
        select: bool = False,
    ) -> int | None:
        """创建并挂载页面，当前不可见时返回 ``None``。"""
        page_id = str(page_id)
        if page_id in self._widgets:
            raise ValueError(f"页面已经挂载: {page_id!r}")
        contribution = self._registry.contribution(page_id)
        if contribution is None:
            raise KeyError(f"未注册的页面贡献: {page_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = self._registry.create(page_id, context, self._workspace)
        if widget is None:
            return None
        try:
            index = self._workspace.add_tab(
                page_id,
                widget,
                contribution.title,
                closable=contribution.closable,
            )
        except Exception:
            self._dispose_widget(page_id, widget)
            raise
        widget.setEnabled(contribution.is_enabled(context))
        self._widgets[page_id] = widget
        self._contexts[page_id] = context
        if select:
            self._workspace.setCurrentIndex(index)
        self.mounted.emit(page_id)
        return index

    def unmount(self, page_id: str) -> bool:
        """移除并释放已挂载页面，重复调用安全返回 ``False``。"""
        page_id = str(page_id)
        if page_id not in self._widgets:
            return False
        return self._workspace.remove_tab(page_id) is not None

    def refresh(self, page_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新页面可见性和启用状态。"""
        page_id = str(page_id)
        widget = self._widgets.get(page_id)
        if widget is None:
            return False
        if context is _UNSET:
            context = self._contexts.get(page_id)
        else:
            self._contexts[page_id] = context
        contribution = self._registry.contribution(page_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(page_id)
            return False
        widget.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载页面并返回其 ID。"""
        page_ids = self.mounted_page_ids
        for page_id in page_ids:
            self.unmount(page_id)
        return page_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的页面。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        page_ids = tuple(
            page_id
            for page_id in self.mounted_page_ids
            if (
                contribution := self._registry.contribution(page_id)
            ) is not None and contribution.owner == owner
        )
        for page_id in page_ids:
            self.unmount(page_id)
        return page_ids

    def _on_tab_removed(self, page_id: str) -> None:
        page_id = str(page_id)
        widget = self._widgets.pop(page_id, None)
        self._contexts.pop(page_id, None)
        if widget is None:
            return
        self._dispose_widget(page_id, widget)
        self.unmounted.emit(page_id)

    def _on_registry_unregistered(self, page_id: str) -> None:
        """注册描述注销时同步移除已挂载页面。"""
        self.unmount(page_id)

    def _dispose_widget(self, page_id: str, widget: QWidget) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(page_id, widget)
        finally:
            if not destroyed:
                widget.deleteLater()


_PANEL_AREAS = frozenset(("left", "right", "top", "bottom", "float"))
PanelFactory = Callable[[Any, QWidget | None], QWidget]


@dataclass(frozen=True)
class PanelContribution:
    """一个 Dock 面板贡献的稳定描述。"""

    panel_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    icon: str | None = None
    area: str = "left"
    panel_type: str = "panel"
    factory: PanelFactory | None = None
    destroy: PageCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None
    closable: bool = True
    movable: bool = True
    floatable: bool = True

    def __post_init__(self) -> None:
        values = {
            "panel_id": self.panel_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
            "area": self.area,
            "panel_type": self.panel_type,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.area not in _PANEL_AREAS:
            raise ValueError(f"未知停靠区域: {self.area!r}")
        if self.icon is not None:
            icon = str(self.icon).strip()
            object.__setattr__(self, "icon", icon or None)
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")
        for name in ("closable", "movable", "floatable"):
            object.__setattr__(self, name, bool(getattr(self, name)))

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断面板是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断面板是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class PanelContributionRegistry(QObject):
    """按稳定 ID 管理 Dock 面板贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, PanelContribution] = {}

    @property
    def panel_ids(self) -> tuple[str, ...]:
        """按注册顺序返回面板 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[PanelContribution, ...]:
        """返回面板描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: PanelContribution) -> PanelContribution:
        """注册面板贡献并返回原对象。"""
        if not isinstance(contribution, PanelContribution):
            raise TypeError("contribution 必须是 PanelContribution")
        if contribution.panel_id in self._entries:
            raise ValueError(f"面板贡献 ID 已存在: {contribution.panel_id!r}")
        if contribution.factory is None:
            raise ValueError("面板贡献必须提供 factory")
        self._entries[contribution.panel_id] = contribution
        self.registered.emit(contribution.panel_id)
        return contribution

    def contribution(self, panel_id: str) -> PanelContribution | None:
        """按 ID 获取面板贡献描述。"""
        return self._entries.get(str(panel_id))

    def owner_panel_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的面板 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            panel_id
            for panel_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, panel_id: str) -> bool:
        """注销面板贡献，重复注销安全返回 ``False``。"""
        panel_id = str(panel_id)
        if panel_id not in self._entries:
            return False
        self.unregistered.emit(panel_id)
        self._entries.pop(panel_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部面板贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        panel_ids = self.owner_panel_ids(owner)
        for panel_id in panel_ids:
            self.unregister(panel_id)
        return panel_ids

    def is_visible(self, panel_id: str, context: Any = None) -> bool:
        """查询面板在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(panel_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, panel_id: str, context: Any = None) -> bool:
        """查询面板在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(panel_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        panel_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QWidget | None:
        """调用面板工厂创建 QWidget。"""
        contribution = self.contribution(panel_id)
        if contribution is None:
            raise KeyError(f"未注册的面板贡献: {panel_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = contribution.factory(context, parent)
        if not isinstance(widget, QWidget):
            raise TypeError("面板工厂必须返回 QWidget")
        return widget

    def destroy(self, panel_id: str, widget: QWidget) -> bool:
        """调用面板销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(panel_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(widget, QWidget):
            raise TypeError("面板实例必须是 QWidget")
        contribution.destroy(widget)
        return True


class PanelContributionHost(QObject):
    """把面板贡献挂载到 ``DockManager`` 的轻量宿主适配器。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        manager: DockManager,
        registry: PanelContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(manager, DockManager):
            raise TypeError("manager 必须是 DockManager")
        if not isinstance(registry, PanelContributionRegistry):
            raise TypeError("registry 必须是 PanelContributionRegistry")
        super().__init__(parent or manager)
        self._manager = manager
        self._registry = registry
        self._widgets: dict[str, QWidget] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        manager.panel_removed.connect(self._on_panel_removed)

    @property
    def manager(self) -> DockManager:
        """返回目标 Dock 管理器。"""
        return self._manager

    @property
    def registry(self) -> PanelContributionRegistry:
        """返回面板贡献注册表。"""
        return self._registry

    @property
    def mounted_panel_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前面板 ID。"""
        return tuple(self._widgets)

    def widget(self, panel_id: str) -> QWidget | None:
        """返回已挂载面板实例。"""
        return self._widgets.get(str(panel_id))

    def mount(
        self,
        panel_id: str,
        context: Any = None,
    ) -> bool:
        """创建并挂载面板，当前不可见时返回 ``False``。"""
        panel_id = str(panel_id)
        if panel_id in self._widgets:
            raise ValueError(f"面板已经挂载: {panel_id!r}")
        contribution = self._registry.contribution(panel_id)
        if contribution is None:
            raise KeyError(f"未注册的面板贡献: {panel_id!r}")
        if not contribution.is_visible(context):
            return False
        widget = self._registry.create(panel_id, context, self._manager.host)
        if widget is None:
            return False
        spec = DockPanelSpec(
            panel_id=contribution.panel_id,
            title=contribution.title,
            owner=contribution.owner,
            area=contribution.area,
            panel_type=contribution.panel_type,
            closable=contribution.closable,
            movable=contribution.movable,
            floatable=contribution.floatable,
        )
        try:
            self._manager.add_panel(spec, widget)
        except Exception:
            self._dispose_widget(panel_id, widget)
            raise
        widget.setEnabled(contribution.is_enabled(context))
        self._widgets[panel_id] = widget
        self._contexts[panel_id] = context
        self.mounted.emit(panel_id)
        return True

    def unmount(self, panel_id: str) -> bool:
        """移除并释放已挂载面板，重复调用安全返回 ``False``。"""
        panel_id = str(panel_id)
        if panel_id not in self._widgets:
            return False
        return self._manager.remove_panel(panel_id)

    def refresh(self, panel_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新面板可见性和启用状态。"""
        panel_id = str(panel_id)
        widget = self._widgets.get(panel_id)
        if widget is None:
            return False
        if context is _UNSET:
            context = self._contexts.get(panel_id)
        else:
            self._contexts[panel_id] = context
        contribution = self._registry.contribution(panel_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(panel_id)
            return False
        widget.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载面板并返回其 ID。"""
        panel_ids = self.mounted_panel_ids
        for panel_id in panel_ids:
            self.unmount(panel_id)
        return panel_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的面板。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        panel_ids = tuple(
            panel_id
            for panel_id in self.mounted_panel_ids
            if (
                contribution := self._registry.contribution(panel_id)
            ) is not None and contribution.owner == owner
        )
        for panel_id in panel_ids:
            self.unmount(panel_id)
        return panel_ids

    def _on_panel_removed(self, panel_id: str) -> None:
        panel_id = str(panel_id)
        widget = self._widgets.pop(panel_id, None)
        self._contexts.pop(panel_id, None)
        if widget is None:
            return
        self._dispose_widget(panel_id, widget)
        self.unmounted.emit(panel_id)

    def _on_registry_unregistered(self, panel_id: str) -> None:
        """注册描述注销时同步移除已挂载面板。"""
        self.unmount(panel_id)

    def _dispose_widget(self, panel_id: str, widget: QWidget) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(panel_id, widget)
        finally:
            if not destroyed:
                widget.deleteLater()


CommandCallback = Callable[[Any], Any]


@dataclass(frozen=True)
class CommandContribution:
    """一个命令贡献的宿主无关描述。"""

    command_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    category: str = ""
    shortcut: str | None = None
    icon: str | None = None
    execute: CommandCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "command_id": self.command_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
            "category": self.category,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if name != "category" and not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.shortcut is not None:
            shortcut = str(self.shortcut).strip()
            object.__setattr__(self, "shortcut", shortcut or None)
        if self.icon is not None:
            icon = str(self.icon).strip()
            object.__setattr__(self, "icon", icon or None)
        for name in ("execute", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断命令是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断命令是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class CommandContributionRegistry(QObject):
    """按稳定 ID 管理命令贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, CommandContribution] = {}

    @property
    def command_ids(self) -> tuple[str, ...]:
        """按注册顺序返回命令 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[CommandContribution, ...]:
        """返回命令描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: CommandContribution) -> CommandContribution:
        """注册命令贡献并返回原对象。"""
        if not isinstance(contribution, CommandContribution):
            raise TypeError("contribution 必须是 CommandContribution")
        if contribution.command_id in self._entries:
            raise ValueError(f"命令贡献 ID 已存在: {contribution.command_id!r}")
        self._entries[contribution.command_id] = contribution
        self.registered.emit(contribution.command_id)
        return contribution

    def contribution(self, command_id: str) -> CommandContribution | None:
        """按 ID 获取命令贡献描述。"""
        return self._entries.get(str(command_id))

    def owner_command_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的命令 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            command_id
            for command_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, command_id: str) -> bool:
        """注销命令贡献，重复注销安全返回 ``False``。"""
        command_id = str(command_id)
        if command_id not in self._entries:
            return False
        self.unregistered.emit(command_id)
        self._entries.pop(command_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部命令贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        command_ids = self.owner_command_ids(owner)
        for command_id in command_ids:
            self.unregister(command_id)
        return command_ids

    def is_visible(self, command_id: str, context: Any = None) -> bool:
        """查询命令在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(command_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, command_id: str, context: Any = None) -> bool:
        """查询命令在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(command_id)
        return contribution is not None and contribution.is_enabled(context)


class CommandContributionHost(QObject):
    """把命令贡献挂载到现有 ``CommandRegistry`` 的宿主适配器。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        commands: CommandRegistry,
        registry: CommandContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(commands, CommandRegistry):
            raise TypeError("commands 必须是 CommandRegistry")
        if not isinstance(registry, CommandContributionRegistry):
            raise TypeError("registry 必须是 CommandContributionRegistry")
        super().__init__(parent or commands)
        self._commands = commands
        self._registry = registry
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        commands.unregistered.connect(self._on_command_unregistered)

    @property
    def commands(self) -> CommandRegistry:
        """返回目标命令注册表。"""
        return self._commands

    @property
    def registry(self) -> CommandContributionRegistry:
        """返回命令贡献注册表。"""
        return self._registry

    @property
    def mounted_command_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前命令 ID。"""
        return tuple(self._contexts)

    def mount(self, command_id: str, context: Any = None) -> bool:
        """把可见命令注册到目标命令表。"""
        command_id = str(command_id)
        if command_id in self._contexts:
            raise ValueError(f"命令已经挂载: {command_id!r}")
        contribution = self._registry.contribution(command_id)
        if contribution is None:
            raise KeyError(f"未注册的命令贡献: {command_id!r}")
        if not contribution.is_visible(context):
            return False
        spec = CommandSpec(
            command_id=contribution.command_id,
            title=contribution.title,
            category=contribution.category,
            shortcut=contribution.shortcut,
            owner=contribution.owner,
            enabled=contribution.is_enabled(context),
        )
        callback = None if contribution.execute is None else (
            lambda command_id=command_id: self._execute(command_id)
        )
        self._commands.register(spec, callback)
        self._contexts[command_id] = context
        self.mounted.emit(command_id)
        return True

    def unmount(self, command_id: str) -> bool:
        """从目标命令表移除命令，重复调用安全返回 ``False``。"""
        command_id = str(command_id)
        if command_id not in self._contexts:
            return False
        return self._commands.unregister(command_id)

    def refresh(self, command_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新命令可见性和启用状态。"""
        command_id = str(command_id)
        if command_id not in self._contexts:
            return False
        if context is _UNSET:
            context = self._contexts[command_id]
        else:
            self._contexts[command_id] = context
        contribution = self._registry.contribution(command_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(command_id)
            return False
        return self._commands.set_enabled(
            command_id,
            contribution.is_enabled(context),
        )

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载命令并返回其 ID。"""
        command_ids = self.mounted_command_ids
        for command_id in command_ids:
            self.unmount(command_id)
        return command_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的命令。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        command_ids = tuple(
            command_id
            for command_id in self.mounted_command_ids
            if (
                contribution := self._registry.contribution(command_id)
            ) is not None and contribution.owner == owner
        )
        for command_id in command_ids:
            self.unmount(command_id)
        return command_ids

    def _execute(self, command_id: str) -> None:
        contribution = self._registry.contribution(command_id)
        if contribution is None or contribution.execute is None:
            return
        contribution.execute(self._contexts.get(command_id))

    def _on_command_unregistered(self, command_id: str) -> None:
        command_id = str(command_id)
        if command_id not in self._contexts:
            return
        self._contexts.pop(command_id, None)
        self.unmounted.emit(command_id)

    def _on_registry_unregistered(self, command_id: str) -> None:
        """注册描述注销时同步移除已挂载命令。"""
        self.unmount(command_id)


NavigationCallback = Callable[[Any], Any]


@dataclass(frozen=True)
class NavigationContribution:
    """一个侧边导航项的宿主无关描述。"""

    navigation_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    group: str | None = None
    icon: QIcon | None = None
    activate: NavigationCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "navigation_id": self.navigation_id,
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
        if self.group is not None:
            group = str(self.group).strip()
            object.__setattr__(self, "group", group or None)
        if self.icon is not None and not isinstance(self.icon, QIcon):
            raise TypeError("icon 必须是 QIcon")
        for name in ("activate", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断导航项是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断导航项是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class NavigationContributionRegistry(QObject):
    """按稳定 ID 管理导航贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, NavigationContribution] = {}

    @property
    def navigation_ids(self) -> tuple[str, ...]:
        """按注册顺序返回导航 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[NavigationContribution, ...]:
        """返回导航描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: NavigationContribution) -> NavigationContribution:
        """注册导航贡献并返回原对象。"""
        if not isinstance(contribution, NavigationContribution):
            raise TypeError("contribution 必须是 NavigationContribution")
        if contribution.navigation_id in self._entries:
            raise ValueError(f"导航贡献 ID 已存在: {contribution.navigation_id!r}")
        self._entries[contribution.navigation_id] = contribution
        self.registered.emit(contribution.navigation_id)
        return contribution

    def contribution(self, navigation_id: str) -> NavigationContribution | None:
        """按 ID 获取导航贡献描述。"""
        return self._entries.get(str(navigation_id))

    def owner_navigation_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的导航 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            navigation_id
            for navigation_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, navigation_id: str) -> bool:
        """注销导航贡献，重复注销安全返回 ``False``。"""
        navigation_id = str(navigation_id)
        if navigation_id not in self._entries:
            return False
        self.unregistered.emit(navigation_id)
        self._entries.pop(navigation_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部导航贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        navigation_ids = self.owner_navigation_ids(owner)
        for navigation_id in navigation_ids:
            self.unregister(navigation_id)
        return navigation_ids

    def is_visible(self, navigation_id: str, context: Any = None) -> bool:
        """查询导航在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(navigation_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, navigation_id: str, context: Any = None) -> bool:
        """查询导航在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(navigation_id)
        return contribution is not None and contribution.is_enabled(context)


class NavigationContributionHost(QObject):
    """把导航贡献挂载到 ``NavMenu`` 的宿主适配器。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        menu: Any,
        registry: NavigationContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        from ..components.nav_menu import NavMenu

        if not isinstance(menu, NavMenu):
            raise TypeError("menu 必须是 NavMenu")
        if not isinstance(registry, NavigationContributionRegistry):
            raise TypeError("registry 必须是 NavigationContributionRegistry")
        super().__init__(parent or menu)
        self._menu = menu
        self._registry = registry
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        menu.item_removed.connect(self._on_item_removed)
        menu.currentChanged.connect(self._on_current_changed)

    @property
    def menu(self) -> Any:
        """返回目标导航菜单。"""
        return self._menu

    @property
    def registry(self) -> NavigationContributionRegistry:
        """返回导航贡献注册表。"""
        return self._registry

    @property
    def mounted_navigation_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前导航 ID。"""
        return tuple(self._contexts)

    def mount(self, navigation_id: str, context: Any = None) -> bool:
        """把可见导航项添加到目标菜单。"""
        navigation_id = str(navigation_id)
        if navigation_id in self._contexts:
            raise ValueError(f"导航项已经挂载: {navigation_id!r}")
        contribution = self._registry.contribution(navigation_id)
        if contribution is None:
            raise KeyError(f"未注册的导航贡献: {navigation_id!r}")
        if not contribution.is_visible(context):
            return False
        self._menu.add_item(
            navigation_id,
            contribution.title,
            icon=contribution.icon,
            group=contribution.group,
            enabled=contribution.is_enabled(context),
        )
        self._contexts[navigation_id] = context
        self.mounted.emit(navigation_id)
        return True

    def unmount(self, navigation_id: str) -> bool:
        """移除导航项，重复调用安全返回 ``False``。"""
        navigation_id = str(navigation_id)
        if navigation_id not in self._contexts:
            return False
        return self._menu.remove_item(navigation_id)

    def refresh(self, navigation_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新导航可见性和启用状态。"""
        navigation_id = str(navigation_id)
        if navigation_id not in self._contexts:
            return False
        if context is _UNSET:
            context = self._contexts[navigation_id]
        else:
            self._contexts[navigation_id] = context
        contribution = self._registry.contribution(navigation_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(navigation_id)
            return False
        self._menu.set_item_enabled(
            navigation_id,
            contribution.is_enabled(context),
        )
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载导航项并返回其 ID。"""
        navigation_ids = self.mounted_navigation_ids
        for navigation_id in navigation_ids:
            self.unmount(navigation_id)
        return navigation_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的导航项。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        navigation_ids = tuple(
            navigation_id
            for navigation_id in self.mounted_navigation_ids
            if (
                contribution := self._registry.contribution(navigation_id)
            ) is not None and contribution.owner == owner
        )
        for navigation_id in navigation_ids:
            self.unmount(navigation_id)
        return navigation_ids

    def _on_item_removed(self, navigation_id: str) -> None:
        navigation_id = str(navigation_id)
        if navigation_id not in self._contexts:
            return
        self._contexts.pop(navigation_id, None)
        self.unmounted.emit(navigation_id)

    def _on_registry_unregistered(self, navigation_id: str) -> None:
        """注册描述注销时同步移除已挂载导航项。"""
        self.unmount(navigation_id)

    def _on_current_changed(self, navigation_id: str) -> None:
        if not navigation_id:
            return
        contribution = self._registry.contribution(navigation_id)
        if contribution is None or contribution.activate is None:
            return
        if navigation_id not in self._contexts:
            return
        context = self._contexts[navigation_id]
        if (self._menu.item_enabled(navigation_id) and contribution.is_visible(context)
                and contribution.is_enabled(context)):
            contribution.activate(context)


MenuFactory = Callable[[Any, QWidget | None], QMenu]


@dataclass(frozen=True)
class MenuContribution:
    """一个菜单贡献的宿主无关描述。"""

    menu_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    icon: QIcon | None = None
    factory: MenuFactory | None = None
    destroy: Callable[[QMenu], Any] | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "menu_id": self.menu_id,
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
        if self.icon is not None and not isinstance(self.icon, QIcon):
            raise TypeError("icon 必须是 QIcon")
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断菜单是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断菜单是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class MenuContributionRegistry(QObject):
    """按稳定 ID 管理菜单贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, MenuContribution] = {}

    @property
    def menu_ids(self) -> tuple[str, ...]:
        """按注册顺序返回菜单 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[MenuContribution, ...]:
        """返回菜单描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: MenuContribution) -> MenuContribution:
        """注册菜单贡献并返回原对象。"""
        if not isinstance(contribution, MenuContribution):
            raise TypeError("contribution 必须是 MenuContribution")
        if contribution.menu_id in self._entries:
            raise ValueError(f"菜单贡献 ID 已存在: {contribution.menu_id!r}")
        if contribution.factory is None:
            raise ValueError("菜单贡献必须提供 factory")
        self._entries[contribution.menu_id] = contribution
        self.registered.emit(contribution.menu_id)
        return contribution

    def contribution(self, menu_id: str) -> MenuContribution | None:
        """按 ID 获取菜单贡献描述。"""
        return self._entries.get(str(menu_id))

    def owner_menu_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的菜单 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            menu_id
            for menu_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, menu_id: str) -> bool:
        """注销菜单贡献，重复注销安全返回 ``False``。"""
        menu_id = str(menu_id)
        if menu_id not in self._entries:
            return False
        self.unregistered.emit(menu_id)
        self._entries.pop(menu_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部菜单贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        menu_ids = self.owner_menu_ids(owner)
        for menu_id in menu_ids:
            self.unregister(menu_id)
        return menu_ids

    def is_visible(self, menu_id: str, context: Any = None) -> bool:
        """查询菜单在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(menu_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, menu_id: str, context: Any = None) -> bool:
        """查询菜单在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(menu_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        menu_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QMenu | None:
        """调用菜单工厂创建 QMenu。"""
        contribution = self.contribution(menu_id)
        if contribution is None:
            raise KeyError(f"未注册的菜单贡献: {menu_id!r}")
        if not contribution.is_visible(context):
            return None
        menu = contribution.factory(context, parent)
        if not isinstance(menu, QMenu):
            raise TypeError("菜单工厂必须返回 QMenu")
        return menu

    def destroy(self, menu_id: str, menu: QMenu) -> bool:
        """调用菜单销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(menu_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(menu, QMenu):
            raise TypeError("菜单实例必须是 QMenu")
        contribution.destroy(menu)
        return True


class MenuContributionHost(QObject):
    """把菜单贡献挂载到 ``QMenuBar`` 的宿主适配器。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        menu_bar: QMenuBar,
        registry: MenuContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(menu_bar, QMenuBar):
            raise TypeError("menu_bar 必须是 QMenuBar")
        if not isinstance(registry, MenuContributionRegistry):
            raise TypeError("registry 必须是 MenuContributionRegistry")
        super().__init__(parent or menu_bar)
        self._menu_bar = menu_bar
        self._registry = registry
        self._menus: dict[str, QMenu] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)

    @property
    def menu_bar(self) -> QMenuBar:
        """返回目标菜单栏。"""
        return self._menu_bar

    @property
    def registry(self) -> MenuContributionRegistry:
        """返回菜单贡献注册表。"""
        return self._registry

    @property
    def mounted_menu_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前菜单 ID。"""
        return tuple(self._menus)

    def menu(self, menu_id: str) -> QMenu | None:
        """返回已挂载菜单实例。"""
        return self._menus.get(str(menu_id))

    def mount(self, menu_id: str, context: Any = None) -> bool:
        """创建并挂载可见菜单。"""
        menu_id = str(menu_id)
        if menu_id in self._menus:
            raise ValueError(f"菜单已经挂载: {menu_id!r}")
        contribution = self._registry.contribution(menu_id)
        if contribution is None:
            raise KeyError(f"未注册的菜单贡献: {menu_id!r}")
        if not contribution.is_visible(context):
            return False
        menu = self._registry.create(menu_id, context, self._menu_bar)
        if menu is None:
            return False
        menu.setTitle(contribution.title)
        if contribution.icon is not None:
            menu.setIcon(contribution.icon)
        try:
            self._menu_bar.addMenu(menu)
        except Exception:
            self._dispose_menu(menu_id, menu)
            raise
        menu.setEnabled(contribution.is_enabled(context))
        self._menus[menu_id] = menu
        self._contexts[menu_id] = context
        self.mounted.emit(menu_id)
        return True

    def unmount(self, menu_id: str) -> bool:
        """移除并释放菜单，重复调用安全返回 ``False``。"""
        menu_id = str(menu_id)
        menu = self._menus.get(menu_id)
        if menu is None:
            return False
        self._menu_bar.removeAction(menu.menuAction())
        self._menus.pop(menu_id, None)
        self._contexts.pop(menu_id, None)
        self._dispose_menu(menu_id, menu)
        self.unmounted.emit(menu_id)
        return True

    def refresh(self, menu_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新菜单可见性和启用状态。"""
        menu_id = str(menu_id)
        menu = self._menus.get(menu_id)
        if menu is None:
            return False
        if context is _UNSET:
            context = self._contexts[menu_id]
        else:
            self._contexts[menu_id] = context
        contribution = self._registry.contribution(menu_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(menu_id)
            return False
        menu.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载菜单并返回其 ID。"""
        menu_ids = self.mounted_menu_ids
        for menu_id in menu_ids:
            self.unmount(menu_id)
        return menu_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的菜单。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        menu_ids = tuple(
            menu_id
            for menu_id in self.mounted_menu_ids
            if (
                contribution := self._registry.contribution(menu_id)
            ) is not None and contribution.owner == owner
        )
        for menu_id in menu_ids:
            self.unmount(menu_id)
        return menu_ids

    def _dispose_menu(self, menu_id: str, menu: QMenu) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(menu_id, menu)
        finally:
            if not destroyed:
                menu.deleteLater()

    def _on_registry_unregistered(self, menu_id: str) -> None:
        """注册描述注销时同步移除已挂载菜单。"""
        self.unmount(menu_id)


@dataclass(frozen=True)
class ContextMenuRequest:
    """一次 QWidget 上下文菜单请求的只读快照。

    目标控件、坐标和 ``context`` 均由宿主提供。UIKit 只负责把 Qt 的
    上下文菜单事件转换成稳定请求，并调用宿主注册的菜单工厂。
    """

    widget: QWidget
    local_pos: QPoint
    global_pos: QPoint
    reason: QContextMenuEvent.Reason
    context: Any = None

    def __post_init__(self) -> None:
        if not isinstance(self.widget, QWidget):
            raise TypeError("widget 必须是 QWidget")
        if not isinstance(self.local_pos, QPoint):
            raise TypeError("local_pos 必须是 QPoint")
        if not isinstance(self.global_pos, QPoint):
            raise TypeError("global_pos 必须是 QPoint")


ContextMenuFactory = Callable[[ContextMenuRequest, QWidget | None], QMenu]


@dataclass(frozen=True)
class ContextMenuContribution:
    """一个 QWidget 上下文菜单贡献的宿主无关描述。"""

    menu_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    factory: ContextMenuFactory | None = None
    destroy: Callable[[QMenu], Any] | None = None
    visible_when: Callable[[ContextMenuRequest], bool] | None = None
    enabled_when: Callable[[ContextMenuRequest], bool] | None = None

    def __post_init__(self) -> None:
        values = {
            "menu_id": self.menu_id,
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
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, request: ContextMenuRequest) -> bool:
        """按当前上下文菜单请求判断贡献是否可见。"""
        return self.visible_when is None or bool(self.visible_when(request))

    def is_enabled(self, request: ContextMenuRequest) -> bool:
        """按当前上下文菜单请求判断贡献是否启用。"""
        return self.enabled_when is None or bool(self.enabled_when(request))


class ContextMenuContributionRegistry(QObject):
    """按稳定 ID 管理 QWidget 上下文菜单贡献。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, ContextMenuContribution] = {}

    @property
    def menu_ids(self) -> tuple[str, ...]:
        """按注册顺序返回上下文菜单 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[ContextMenuContribution, ...]:
        """返回上下文菜单描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: ContextMenuContribution) -> ContextMenuContribution:
        """注册上下文菜单贡献并返回原对象。"""
        if not isinstance(contribution, ContextMenuContribution):
            raise TypeError("contribution 必须是 ContextMenuContribution")
        if contribution.menu_id in self._entries:
            raise ValueError(f"上下文菜单贡献 ID 已存在: {contribution.menu_id!r}")
        if contribution.factory is None:
            raise ValueError("上下文菜单贡献必须提供 factory")
        self._entries[contribution.menu_id] = contribution
        self.registered.emit(contribution.menu_id)
        return contribution

    def contribution(self, menu_id: str) -> ContextMenuContribution | None:
        """按 ID 获取上下文菜单贡献描述。"""
        return self._entries.get(str(menu_id))

    def owner_menu_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的上下文菜单 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            menu_id
            for menu_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, menu_id: str) -> bool:
        """注销上下文菜单贡献，重复注销安全返回 ``False``。"""
        menu_id = str(menu_id)
        if menu_id not in self._entries:
            return False
        self.unregistered.emit(menu_id)
        self._entries.pop(menu_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部上下文菜单贡献，重复调用保持幂等。"""
        menu_ids = self.owner_menu_ids(owner)
        for menu_id in menu_ids:
            self.unregister(menu_id)
        return menu_ids

    def is_visible(self, menu_id: str, request: ContextMenuRequest) -> bool:
        """查询贡献在当前请求中的可见状态。"""
        contribution = self.contribution(menu_id)
        return contribution is not None and contribution.is_visible(request)

    def is_enabled(self, menu_id: str, request: ContextMenuRequest) -> bool:
        """查询贡献在当前请求中的启用状态。"""
        contribution = self.contribution(menu_id)
        return contribution is not None and contribution.is_enabled(request)

    def create(self, menu_id: str, request: ContextMenuRequest) -> QMenu | None:
        """调用上下文菜单工厂创建 QMenu。"""
        contribution = self.contribution(menu_id)
        if contribution is None:
            raise KeyError(f"未注册的上下文菜单贡献: {menu_id!r}")
        if not contribution.is_visible(request):
            return None
        menu = contribution.factory(request, request.widget)
        if not isinstance(menu, QMenu):
            raise TypeError("上下文菜单工厂必须返回 QMenu")
        return menu

    def destroy(self, menu_id: str, menu: QMenu) -> bool:
        """调用菜单销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(menu_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(menu, QMenu):
            raise TypeError("菜单实例必须是 QMenu")
        contribution.destroy(menu)
        return True


class ContextMenuContributionHost(QObject):
    """把上下文菜单贡献挂载到宿主提供的 QWidget。"""

    mounted = Signal(str, QWidget)
    unmounted = Signal(str, QWidget)
    shown = Signal(str, QWidget)

    def __init__(
        self,
        registry: ContextMenuContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(registry, ContextMenuContributionRegistry):
            raise TypeError("registry 必须是 ContextMenuContributionRegistry")
        super().__init__(parent)
        self._registry = registry
        self._bindings: dict[
            int,
            tuple[weakref.ReferenceType[QWidget], str, Any, Qt.ContextMenuPolicy],
        ] = {}
        registry.unregistered.connect(self._on_registry_unregistered)

    @property
    def registry(self) -> ContextMenuContributionRegistry:
        """返回上下文菜单贡献注册表。"""
        return self._registry

    @property
    def bindings(self) -> tuple[tuple[str, QWidget], ...]:
        """返回当前挂载的 ``(menu_id, widget)`` 快照。"""
        result = []
        for key, (widget_ref, menu_id, _, _) in tuple(self._bindings.items()):
            widget = widget_ref()
            if widget is None or not _is_valid(widget):
                self._bindings.pop(key, None)
                continue
            result.append((menu_id, widget))
        return tuple(result)

    def mount(
        self,
        menu_id: str,
        widget: QWidget,
        context: Any = None,
    ) -> bool:
        """将一个上下文菜单贡献挂载到 QWidget。"""
        if not isinstance(widget, QWidget):
            raise TypeError("widget 必须是 QWidget")
        menu_id = str(menu_id)
        key = id(widget)
        if key in self._bindings:
            raise ValueError("该 QWidget 已挂载上下文菜单")
        contribution = self._registry.contribution(menu_id)
        if contribution is None:
            raise KeyError(f"未注册的上下文菜单贡献: {menu_id!r}")
        self._bindings[key] = (
            weakref.ref(widget),
            menu_id,
            context,
            widget.contextMenuPolicy(),
        )
        widget.setContextMenuPolicy(Qt.DefaultContextMenu)
        widget.installEventFilter(self)
        widget.destroyed.connect(
            lambda _obj=None, binding_key=key: self._on_widget_destroyed(
                binding_key
            )
        )
        self.mounted.emit(menu_id, widget)
        return True

    def unmount(self, menu_id: str, widget: QWidget) -> bool:
        """移除指定 QWidget 上的上下文菜单。"""
        if not isinstance(widget, QWidget):
            raise TypeError("widget 必须是 QWidget")
        key = id(widget)
        binding = self._bindings.get(key)
        if binding is None or binding[1] != str(menu_id):
            return False
        self._remove_widget(widget, emit=True)
        return True

    def refresh(self, menu_id: str, widget: QWidget, context: Any = _UNSET) -> bool:
        """更新指定挂载点的宿主上下文。"""
        key = id(widget)
        binding = self._bindings.get(key)
        if binding is None or binding[1] != str(menu_id):
            return False
        self._bindings[key] = (
            binding[0],
            binding[1],
            binding[2] if context is _UNSET else context,
            binding[3],
        )
        return True

    def clear(self) -> tuple[tuple[str, QWidget], ...]:
        """移除全部挂载并返回其 ID 与 QWidget。"""
        bindings = self.bindings
        for _, widget in bindings:
            self._remove_widget(widget, emit=True)
        return bindings

    def clear_owner(self, owner: str) -> tuple[tuple[str, QWidget], ...]:
        """移除指定 owner 的全部挂载。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        bindings = tuple(
            (menu_id, widget)
            for menu_id, widget in self.bindings
            if (
                contribution := self._registry.contribution(menu_id)
            ) is not None and contribution.owner == owner
        )
        for _, widget in bindings:
            self._remove_widget(widget, emit=True)
        return bindings

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """拦截宿主 QWidget 的 Qt 上下文菜单事件。"""
        if event.type() != QEvent.Type.ContextMenu:
            return super().eventFilter(watched, event)
        if not isinstance(watched, QWidget) or not isinstance(event, QContextMenuEvent):
            return super().eventFilter(watched, event)
        binding = self._bindings.get(id(watched))
        if binding is None:
            return super().eventFilter(watched, event)
        menu_id = binding[1]
        context = binding[2]
        request = ContextMenuRequest(
            widget=watched,
            local_pos=QPoint(event.pos()),
            global_pos=QPoint(event.globalPos()),
            reason=event.reason(),
            context=context,
        )
        contribution = self._registry.contribution(menu_id)
        if contribution is None or not contribution.is_visible(request):
            return False
        menu = self._registry.create(menu_id, request)
        if menu is None:
            return False
        menu.setTitle(contribution.title)
        menu.setEnabled(contribution.is_enabled(request))
        try:
            menu.exec(request.global_pos)
        finally:
            self._dispose_menu(menu_id, menu)
        self.shown.emit(menu_id, watched)
        return True

    def _dispose_menu(self, menu_id: str, menu: QMenu) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(menu_id, menu)
        finally:
            if not destroyed:
                menu.deleteLater()

    def _remove_widget(
        self,
        widget: QWidget,
        *,
        emit: bool,
        remove_filter: bool = True,
    ) -> None:
        key = id(widget)
        binding = self._bindings.pop(key, None)
        if binding is None:
            return
        original_policy = binding[3]
        if remove_filter:
            widget.removeEventFilter(self)
            widget.setContextMenuPolicy(original_policy)
        if emit:
            self.unmounted.emit(binding[1], widget)

    def _on_widget_destroyed(self, binding_key: int) -> None:
        self._bindings.pop(binding_key, None)

    def _on_registry_unregistered(self, menu_id: str) -> None:
        for bound_id, widget in self.bindings:
            if bound_id == menu_id:
                self._remove_widget(widget, emit=True)


_TOOLBAR_AREAS = frozenset(("top", "bottom", "left", "right"))
_TOOLBAR_AREA_TO_QT = {
    "top": Qt.TopToolBarArea,
    "bottom": Qt.BottomToolBarArea,
    "left": Qt.LeftToolBarArea,
    "right": Qt.RightToolBarArea,
}
ToolbarFactory = Callable[[Any, QWidget | None], QToolBar]


@dataclass(frozen=True)
class ToolbarContribution:
    """一个工具栏贡献的宿主无关描述。"""

    toolbar_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    area: str = "top"
    factory: ToolbarFactory | None = None
    destroy: Callable[[QToolBar], Any] | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None

    def __post_init__(self) -> None:
        values = {
            "toolbar_id": self.toolbar_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
            "area": self.area,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.area not in _TOOLBAR_AREAS:
            raise ValueError(f"未知工具栏区域: {self.area!r}")
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断工具栏是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断工具栏是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class ToolbarContributionRegistry(QObject):
    """按稳定 ID 管理工具栏贡献的宿主无关注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, ToolbarContribution] = {}

    @property
    def toolbar_ids(self) -> tuple[str, ...]:
        """按注册顺序返回工具栏 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[ToolbarContribution, ...]:
        """返回工具栏描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: ToolbarContribution) -> ToolbarContribution:
        """注册工具栏贡献并返回原对象。"""
        if not isinstance(contribution, ToolbarContribution):
            raise TypeError("contribution 必须是 ToolbarContribution")
        if contribution.toolbar_id in self._entries:
            raise ValueError(f"工具栏贡献 ID 已存在: {contribution.toolbar_id!r}")
        if contribution.factory is None:
            raise ValueError("工具栏贡献必须提供 factory")
        self._entries[contribution.toolbar_id] = contribution
        self.registered.emit(contribution.toolbar_id)
        return contribution

    def contribution(self, toolbar_id: str) -> ToolbarContribution | None:
        """按 ID 获取工具栏贡献描述。"""
        return self._entries.get(str(toolbar_id))

    def owner_toolbar_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的工具栏 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            toolbar_id
            for toolbar_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, toolbar_id: str) -> bool:
        """注销工具栏贡献，重复注销安全返回 ``False``。"""
        toolbar_id = str(toolbar_id)
        if toolbar_id not in self._entries:
            return False
        self.unregistered.emit(toolbar_id)
        self._entries.pop(toolbar_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部工具栏贡献，重复调用保持幂等。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        toolbar_ids = self.owner_toolbar_ids(owner)
        for toolbar_id in toolbar_ids:
            self.unregister(toolbar_id)
        return toolbar_ids

    def is_visible(self, toolbar_id: str, context: Any = None) -> bool:
        """查询工具栏在给定宿主上下文中的可见状态。"""
        contribution = self.contribution(toolbar_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, toolbar_id: str, context: Any = None) -> bool:
        """查询工具栏在给定宿主上下文中的启用状态。"""
        contribution = self.contribution(toolbar_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        toolbar_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QToolBar | None:
        """调用工具栏工厂创建 QToolBar。"""
        contribution = self.contribution(toolbar_id)
        if contribution is None:
            raise KeyError(f"未注册的工具栏贡献: {toolbar_id!r}")
        if not contribution.is_visible(context):
            return None
        toolbar = contribution.factory(context, parent)
        if not isinstance(toolbar, QToolBar):
            raise TypeError("工具栏工厂必须返回 QToolBar")
        return toolbar

    def destroy(self, toolbar_id: str, toolbar: QToolBar) -> bool:
        """调用工具栏销毁回调，未注册或无回调时返回 ``False``。"""
        contribution = self.contribution(toolbar_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(toolbar, QToolBar):
            raise TypeError("工具栏实例必须是 QToolBar")
        contribution.destroy(toolbar)
        return True


class ToolbarContributionHost(QObject):
    """把工具栏贡献挂载到 ``QMainWindow`` 的宿主适配器。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        window: QMainWindow,
        registry: ToolbarContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(window, QMainWindow):
            raise TypeError("window 必须是 QMainWindow")
        if not isinstance(registry, ToolbarContributionRegistry):
            raise TypeError("registry 必须是 ToolbarContributionRegistry")
        super().__init__(parent or window)
        self._window = window
        self._registry = registry
        self._toolbars: dict[str, QToolBar] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)

    @property
    def window(self) -> QMainWindow:
        """返回目标主窗口。"""
        return self._window

    @property
    def registry(self) -> ToolbarContributionRegistry:
        """返回工具栏贡献注册表。"""
        return self._registry

    @property
    def mounted_toolbar_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回当前工具栏 ID。"""
        return tuple(self._toolbars)

    def toolbar(self, toolbar_id: str) -> QToolBar | None:
        """返回已挂载工具栏实例。"""
        return self._toolbars.get(str(toolbar_id))

    def mount(self, toolbar_id: str, context: Any = None) -> bool:
        """创建并挂载可见工具栏。"""
        toolbar_id = str(toolbar_id)
        if toolbar_id in self._toolbars:
            raise ValueError(f"工具栏已经挂载: {toolbar_id!r}")
        contribution = self._registry.contribution(toolbar_id)
        if contribution is None:
            raise KeyError(f"未注册的工具栏贡献: {toolbar_id!r}")
        if not contribution.is_visible(context):
            return False
        toolbar = self._registry.create(toolbar_id, context, self._window)
        if toolbar is None:
            return False
        toolbar.setObjectName(toolbar_id)
        toolbar.setWindowTitle(contribution.title)
        try:
            self._window.addToolBar(
                _TOOLBAR_AREA_TO_QT[contribution.area],
                toolbar,
            )
        except Exception:
            self._dispose_toolbar(toolbar_id, toolbar)
            raise
        toolbar.setEnabled(contribution.is_enabled(context))
        self._toolbars[toolbar_id] = toolbar
        self._contexts[toolbar_id] = context
        self.mounted.emit(toolbar_id)
        return True

    def unmount(self, toolbar_id: str) -> bool:
        """移除并释放工具栏，重复调用安全返回 ``False``。"""
        toolbar_id = str(toolbar_id)
        toolbar = self._toolbars.pop(toolbar_id, None)
        if toolbar is None:
            return False
        self._contexts.pop(toolbar_id, None)
        self._window.removeToolBar(toolbar)
        self._dispose_toolbar(toolbar_id, toolbar)
        self.unmounted.emit(toolbar_id)
        return True

    def refresh(self, toolbar_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新工具栏可见性和启用状态。"""
        toolbar_id = str(toolbar_id)
        toolbar = self._toolbars.get(toolbar_id)
        if toolbar is None:
            return False
        if context is _UNSET:
            context = self._contexts[toolbar_id]
        else:
            self._contexts[toolbar_id] = context
        contribution = self._registry.contribution(toolbar_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(toolbar_id)
            return False
        toolbar.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载工具栏并返回其 ID。"""
        toolbar_ids = self.mounted_toolbar_ids
        for toolbar_id in toolbar_ids:
            self.unmount(toolbar_id)
        return toolbar_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的工具栏。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        toolbar_ids = tuple(
            toolbar_id
            for toolbar_id in self.mounted_toolbar_ids
            if (
                contribution := self._registry.contribution(toolbar_id)
            ) is not None and contribution.owner == owner
        )
        for toolbar_id in toolbar_ids:
            self.unmount(toolbar_id)
        return toolbar_ids

    def _dispose_toolbar(self, toolbar_id: str, toolbar: QToolBar) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(toolbar_id, toolbar)
        finally:
            if not destroyed:
                toolbar.deleteLater()

    def _on_registry_unregistered(self, toolbar_id: str) -> None:
        """注册描述注销时同步移除已挂载工具栏。"""
        self.unmount(toolbar_id)


PropertyEditorFactory = Callable[[Any, QWidget | None], QWidget]


@dataclass(frozen=True)
class PropertyEditorContribution:
    """一个属性编辑器面板的宿主无关描述。

    属性条目、选中对象和提交逻辑都由宿主上下文及工厂提供。UIKit 只负责
    描述和挂载 QWidget，不读取对象反射，也不执行属性写回业务。
    """

    property_editor_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    property_type: str = "property-editor"
    area: str = "right"
    icon: QIcon | None = None
    factory: PropertyEditorFactory | None = None
    destroy: PageCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None
    closable: bool = True
    movable: bool = True
    floatable: bool = True

    def __post_init__(self) -> None:
        values = {
            "property_editor_id": self.property_editor_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
            "property_type": self.property_type,
            "area": self.area,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.area not in _PANEL_AREAS:
            raise ValueError(f"未知停靠区域: {self.area!r}")
        if self.icon is not None and not isinstance(self.icon, QIcon):
            raise TypeError("icon 必须是 QIcon")
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")
        for name in ("closable", "movable", "floatable"):
            object.__setattr__(self, name, bool(getattr(self, name)))

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断属性编辑器是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断属性编辑器是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class PropertyEditorContributionRegistry(QObject):
    """按稳定 ID 管理属性编辑器贡献。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, PropertyEditorContribution] = {}

    @property
    def property_editor_ids(self) -> tuple[str, ...]:
        """按注册顺序返回属性编辑器 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[PropertyEditorContribution, ...]:
        """返回属性编辑器描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(
        self,
        contribution: PropertyEditorContribution,
    ) -> PropertyEditorContribution:
        """注册属性编辑器贡献并返回原对象。"""
        if not isinstance(contribution, PropertyEditorContribution):
            raise TypeError(
                "contribution 必须是 PropertyEditorContribution"
            )
        if contribution.property_editor_id in self._entries:
            raise ValueError(
                "属性编辑器贡献 ID 已存在: "
                f"{contribution.property_editor_id!r}"
            )
        if contribution.factory is None:
            raise ValueError("属性编辑器贡献必须提供 factory")
        self._entries[contribution.property_editor_id] = contribution
        self.registered.emit(contribution.property_editor_id)
        return contribution

    def contribution(
        self,
        property_editor_id: str,
    ) -> PropertyEditorContribution | None:
        """按 ID 获取属性编辑器描述。"""
        return self._entries.get(str(property_editor_id))

    def owner_property_editor_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的属性编辑器 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            property_editor_id
            for property_editor_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, property_editor_id: str) -> bool:
        """注销属性编辑器贡献，重复注销安全返回 ``False``。"""
        property_editor_id = str(property_editor_id)
        if property_editor_id not in self._entries:
            return False
        self.unregistered.emit(property_editor_id)
        self._entries.pop(property_editor_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部属性编辑器贡献。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        property_editor_ids = self.owner_property_editor_ids(owner)
        for property_editor_id in property_editor_ids:
            self.unregister(property_editor_id)
        return property_editor_ids

    def is_visible(self, property_editor_id: str, context: Any = None) -> bool:
        """查询属性编辑器在给定上下文中的可见状态。"""
        contribution = self.contribution(property_editor_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, property_editor_id: str, context: Any = None) -> bool:
        """查询属性编辑器在给定上下文中的启用状态。"""
        contribution = self.contribution(property_editor_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        property_editor_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QWidget | None:
        """调用属性编辑器工厂创建 QWidget。"""
        contribution = self.contribution(property_editor_id)
        if contribution is None:
            raise KeyError(f"未注册的属性编辑器贡献: {property_editor_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = contribution.factory(context, parent)
        if not isinstance(widget, QWidget):
            raise TypeError("属性编辑器工厂必须返回 QWidget")
        return widget

    def destroy(self, property_editor_id: str, widget: QWidget) -> bool:
        """调用属性编辑器销毁回调。"""
        contribution = self.contribution(property_editor_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(widget, QWidget):
            raise TypeError("属性编辑器实例必须是 QWidget")
        contribution.destroy(widget)
        return True


class PropertyEditorContributionHost(QObject):
    """把属性编辑器贡献挂载到 ``DockManager``。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        manager: DockManager,
        registry: PropertyEditorContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(manager, DockManager):
            raise TypeError("manager 必须是 DockManager")
        if not isinstance(registry, PropertyEditorContributionRegistry):
            raise TypeError(
                "registry 必须是 PropertyEditorContributionRegistry"
            )
        super().__init__(parent or manager)
        self._manager = manager
        self._registry = registry
        self._widgets: dict[str, QWidget] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        manager.panel_removed.connect(self._on_panel_removed)

    @property
    def manager(self) -> DockManager:
        """返回目标 Dock 管理器。"""
        return self._manager

    @property
    def registry(self) -> PropertyEditorContributionRegistry:
        """返回属性编辑器贡献注册表。"""
        return self._registry

    @property
    def mounted_property_editor_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回属性编辑器 ID。"""
        return tuple(self._widgets)

    def widget(self, property_editor_id: str) -> QWidget | None:
        """返回已挂载属性编辑器实例。"""
        return self._widgets.get(str(property_editor_id))

    def mount(self, property_editor_id: str, context: Any = None) -> bool:
        """创建并挂载属性编辑器，当前不可见时返回 ``False``。"""
        property_editor_id = str(property_editor_id)
        if property_editor_id in self._widgets:
            raise ValueError(f"属性编辑器已经挂载: {property_editor_id!r}")
        contribution = self._registry.contribution(property_editor_id)
        if contribution is None:
            raise KeyError(f"未注册的属性编辑器贡献: {property_editor_id!r}")
        if not contribution.is_visible(context):
            return False
        widget = self._registry.create(
            property_editor_id,
            context,
            self._manager.host,
        )
        if widget is None:
            return False
        spec = DockPanelSpec(
            panel_id=contribution.property_editor_id,
            title=contribution.title,
            owner=contribution.owner,
            area=contribution.area,
            panel_type=contribution.property_type,
            closable=contribution.closable,
            movable=contribution.movable,
            floatable=contribution.floatable,
        )
        try:
            dock = self._manager.add_panel(spec, widget)
        except Exception:
            self._dispose_widget(property_editor_id, widget)
            raise
        if contribution.icon is not None:
            dock.setWindowIcon(contribution.icon)
        widget.setEnabled(contribution.is_enabled(context))
        self._widgets[property_editor_id] = widget
        self._contexts[property_editor_id] = context
        self.mounted.emit(property_editor_id)
        return True

    def unmount(self, property_editor_id: str) -> bool:
        """移除并释放属性编辑器，重复调用安全返回 ``False``。"""
        property_editor_id = str(property_editor_id)
        if property_editor_id not in self._widgets:
            return False
        return self._manager.remove_panel(property_editor_id)

    def refresh(
        self,
        property_editor_id: str,
        context: Any = _UNSET,
    ) -> bool:
        """用新上下文刷新属性编辑器可见性和启用状态。"""
        property_editor_id = str(property_editor_id)
        widget = self._widgets.get(property_editor_id)
        if widget is None:
            return False
        if context is _UNSET:
            context = self._contexts.get(property_editor_id)
        else:
            self._contexts[property_editor_id] = context
        contribution = self._registry.contribution(property_editor_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(property_editor_id)
            return False
        widget.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载属性编辑器并返回其 ID。"""
        property_editor_ids = self.mounted_property_editor_ids
        for property_editor_id in property_editor_ids:
            self.unmount(property_editor_id)
        return property_editor_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的属性编辑器。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        property_editor_ids = tuple(
            property_editor_id
            for property_editor_id in self.mounted_property_editor_ids
            if (
                contribution := self._registry.contribution(property_editor_id)
            ) is not None and contribution.owner == owner
        )
        for property_editor_id in property_editor_ids:
            self.unmount(property_editor_id)
        return property_editor_ids

    def _on_panel_removed(self, panel_id: str) -> None:
        panel_id = str(panel_id)
        widget = self._widgets.pop(panel_id, None)
        self._contexts.pop(panel_id, None)
        if widget is None:
            return
        self._dispose_widget(panel_id, widget)
        self.unmounted.emit(panel_id)

    def _on_registry_unregistered(self, property_editor_id: str) -> None:
        """注册描述注销时同步移除已挂载属性编辑器。"""
        self.unmount(property_editor_id)

    def _dispose_widget(self, property_editor_id: str, widget: QWidget) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(property_editor_id, widget)
        finally:
            if not destroyed:
                widget.deleteLater()


EditorFactory = Callable[[Any, QWidget | None], QWidget]


@dataclass(frozen=True)
class EditorContribution:
    """一个编辑器标签的宿主无关描述。

    编辑器内容、文档模型和保存逻辑由宿主上下文及工厂提供。``language``
    与 ``editor_type`` 仅用于宿主识别，不触发任何业务处理。
    """

    editor_id: str
    title: str
    owner: str = "core"
    version: str = "1.0"
    editor_type: str = "text"
    language: str | None = None
    icon: QIcon | None = None
    factory: EditorFactory | None = None
    destroy: PageCallback | None = None
    visible_when: PagePredicate | None = None
    enabled_when: PagePredicate | None = None
    closable: bool = True

    def __post_init__(self) -> None:
        values = {
            "editor_id": self.editor_id,
            "title": self.title,
            "owner": self.owner,
            "version": self.version,
            "editor_type": self.editor_type,
        }
        for name, value in values.items():
            if value is None:
                raise ValueError(f"{name} 不能为空")
            value = str(value).strip()
            if not value:
                raise ValueError(f"{name} 不能为空")
            object.__setattr__(self, name, value)
        if self.language is not None:
            language = str(self.language).strip()
            object.__setattr__(self, "language", language or None)
        if self.icon is not None and not isinstance(self.icon, QIcon):
            raise TypeError("icon 必须是 QIcon")
        for name in ("factory", "destroy", "visible_when", "enabled_when"):
            callback = getattr(self, name)
            if callback is not None and not callable(callback):
                raise TypeError(f"{name} 必须可调用")
        object.__setattr__(self, "closable", bool(self.closable))

    def is_visible(self, context: Any = None) -> bool:
        """按宿主上下文判断编辑器是否可见。"""
        return True if self.visible_when is None else bool(self.visible_when(context))

    def is_enabled(self, context: Any = None) -> bool:
        """按宿主上下文判断编辑器是否启用。"""
        return True if self.enabled_when is None else bool(self.enabled_when(context))


class EditorContributionRegistry(QObject):
    """按稳定 ID 管理编辑器贡献。"""

    registered = Signal(str)
    unregistered = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._entries: dict[str, EditorContribution] = {}

    @property
    def editor_ids(self) -> tuple[str, ...]:
        """按注册顺序返回编辑器 ID。"""
        return tuple(self._entries)

    @property
    def contributions(self) -> tuple[EditorContribution, ...]:
        """返回编辑器描述的不可变快照。"""
        return tuple(self._entries.values())

    def register(self, contribution: EditorContribution) -> EditorContribution:
        """注册编辑器贡献并返回原对象。"""
        if not isinstance(contribution, EditorContribution):
            raise TypeError("contribution 必须是 EditorContribution")
        if contribution.editor_id in self._entries:
            raise ValueError(f"编辑器贡献 ID 已存在: {contribution.editor_id!r}")
        if contribution.factory is None:
            raise ValueError("编辑器贡献必须提供 factory")
        self._entries[contribution.editor_id] = contribution
        self.registered.emit(contribution.editor_id)
        return contribution

    def contribution(self, editor_id: str) -> EditorContribution | None:
        """按 ID 获取编辑器描述。"""
        return self._entries.get(str(editor_id))

    def owner_editor_ids(self, owner: str) -> tuple[str, ...]:
        """返回指定 owner 拥有的编辑器 ID。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        return tuple(
            editor_id
            for editor_id, contribution in self._entries.items()
            if contribution.owner == owner
        )

    def unregister(self, editor_id: str) -> bool:
        """注销编辑器贡献，重复注销安全返回 ``False``。"""
        editor_id = str(editor_id)
        if editor_id not in self._entries:
            return False
        self.unregistered.emit(editor_id)
        self._entries.pop(editor_id, None)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部编辑器贡献。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        editor_ids = self.owner_editor_ids(owner)
        for editor_id in editor_ids:
            self.unregister(editor_id)
        return editor_ids

    def is_visible(self, editor_id: str, context: Any = None) -> bool:
        """查询编辑器在给定上下文中的可见状态。"""
        contribution = self.contribution(editor_id)
        return contribution is not None and contribution.is_visible(context)

    def is_enabled(self, editor_id: str, context: Any = None) -> bool:
        """查询编辑器在给定上下文中的启用状态。"""
        contribution = self.contribution(editor_id)
        return contribution is not None and contribution.is_enabled(context)

    def create(
        self,
        editor_id: str,
        context: Any = None,
        parent: QWidget | None = None,
    ) -> QWidget | None:
        """调用编辑器工厂创建 QWidget。"""
        contribution = self.contribution(editor_id)
        if contribution is None:
            raise KeyError(f"未注册的编辑器贡献: {editor_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = contribution.factory(context, parent)
        if not isinstance(widget, QWidget):
            raise TypeError("编辑器工厂必须返回 QWidget")
        return widget

    def destroy(self, editor_id: str, widget: QWidget) -> bool:
        """调用编辑器销毁回调。"""
        contribution = self.contribution(editor_id)
        if contribution is None or contribution.destroy is None:
            return False
        if not isinstance(widget, QWidget):
            raise TypeError("编辑器实例必须是 QWidget")
        contribution.destroy(widget)
        return True


class EditorContributionHost(QObject):
    """把编辑器贡献挂载到 ``TabWorkspace``。"""

    mounted = Signal(str)
    unmounted = Signal(str)

    def __init__(
        self,
        workspace: TabWorkspace,
        registry: EditorContributionRegistry,
        parent: QObject | None = None,
    ) -> None:
        if not isinstance(workspace, TabWorkspace):
            raise TypeError("workspace 必须是 TabWorkspace")
        if not isinstance(registry, EditorContributionRegistry):
            raise TypeError("registry 必须是 EditorContributionRegistry")
        super().__init__(parent or workspace)
        self._workspace = workspace
        self._registry = registry
        self._widgets: dict[str, QWidget] = {}
        self._contexts: dict[str, Any] = {}
        registry.unregistered.connect(self._on_registry_unregistered)
        workspace.tab_removed.connect(self._on_tab_removed)

    @property
    def workspace(self) -> TabWorkspace:
        """返回目标标签工作区。"""
        return self._workspace

    @property
    def registry(self) -> EditorContributionRegistry:
        """返回编辑器贡献注册表。"""
        return self._registry

    @property
    def mounted_editor_ids(self) -> tuple[str, ...]:
        """按挂载顺序返回编辑器 ID。"""
        return tuple(self._widgets)

    def widget(self, editor_id: str) -> QWidget | None:
        """返回已挂载编辑器实例。"""
        return self._widgets.get(str(editor_id))

    def mount(
        self,
        editor_id: str,
        context: Any = None,
        *,
        select: bool = False,
    ) -> int | None:
        """创建并挂载编辑器，当前不可见时返回 ``None``。"""
        editor_id = str(editor_id)
        if editor_id in self._widgets:
            raise ValueError(f"编辑器已经挂载: {editor_id!r}")
        contribution = self._registry.contribution(editor_id)
        if contribution is None:
            raise KeyError(f"未注册的编辑器贡献: {editor_id!r}")
        if not contribution.is_visible(context):
            return None
        widget = self._registry.create(editor_id, context, self._workspace)
        if widget is None:
            return None
        widget.setProperty("uikeditorid", editor_id)
        widget.setProperty("uikeditortype", contribution.editor_type)
        if contribution.language is not None:
            widget.setProperty("uiklanguage", contribution.language)
        try:
            index = self._workspace.add_tab(
                editor_id,
                widget,
                contribution.title,
                closable=contribution.closable,
            )
        except Exception:
            self._dispose_widget(editor_id, widget)
            raise
        if contribution.icon is not None:
            self._workspace.setTabIcon(index, contribution.icon)
        widget.setEnabled(contribution.is_enabled(context))
        self._widgets[editor_id] = widget
        self._contexts[editor_id] = context
        if select:
            self._workspace.setCurrentIndex(index)
        self.mounted.emit(editor_id)
        return index

    def unmount(self, editor_id: str) -> bool:
        """移除并释放编辑器，重复调用安全返回 ``False``。"""
        editor_id = str(editor_id)
        if editor_id not in self._widgets:
            return False
        return self._workspace.remove_tab(editor_id) is not None

    def refresh(self, editor_id: str, context: Any = _UNSET) -> bool:
        """用新上下文刷新编辑器可见性和启用状态。"""
        editor_id = str(editor_id)
        widget = self._widgets.get(editor_id)
        if widget is None:
            return False
        if context is _UNSET:
            context = self._contexts.get(editor_id)
        else:
            self._contexts[editor_id] = context
        contribution = self._registry.contribution(editor_id)
        if contribution is None or not contribution.is_visible(context):
            self.unmount(editor_id)
            return False
        widget.setEnabled(contribution.is_enabled(context))
        return True

    def clear(self) -> tuple[str, ...]:
        """移除全部已挂载编辑器并返回其 ID。"""
        editor_ids = self.mounted_editor_ids
        for editor_id in editor_ids:
            self.unmount(editor_id)
        return editor_ids

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """只移除指定 owner 已挂载的编辑器。"""
        if owner is None:
            raise ValueError("owner 不接受 None")
        owner = str(owner)
        editor_ids = tuple(
            editor_id
            for editor_id in self.mounted_editor_ids
            if (
                contribution := self._registry.contribution(editor_id)
            ) is not None and contribution.owner == owner
        )
        for editor_id in editor_ids:
            self.unmount(editor_id)
        return editor_ids

    def _on_tab_removed(self, editor_id: str) -> None:
        editor_id = str(editor_id)
        widget = self._widgets.pop(editor_id, None)
        self._contexts.pop(editor_id, None)
        if widget is None:
            return
        self._dispose_widget(editor_id, widget)
        self.unmounted.emit(editor_id)

    def _on_registry_unregistered(self, editor_id: str) -> None:
        """注册描述注销时同步移除已挂载编辑器。"""
        self.unmount(editor_id)

    def _dispose_widget(self, editor_id: str, widget: QWidget) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(editor_id, widget)
        finally:
            if not destroyed:
                widget.deleteLater()
