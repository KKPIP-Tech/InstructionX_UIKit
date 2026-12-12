# -*- coding: utf-8 -*-
"""宿主无关的页面 UI 贡献契约与注册表。

``PageContribution`` 只描述页面元数据、可见性／启用条件和由宿主提供的
QWidget 工厂。注册表不保存业务数据，不创建 Demo 内容，也不负责插件启停。
页面实例由调用方持有，卸载前可以通过显式销毁回调释放自己的资源。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from .tab_workspace import TabWorkspace

__all__ = [
    "PageContribution",
    "PageContributionRegistry",
    "PageContributionHost",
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
        if self._entries.pop(page_id, None) is None:
            return False
        self.unregistered.emit(page_id)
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

    def _dispose_widget(self, page_id: str, widget: QWidget) -> None:
        destroyed = False
        try:
            destroyed = self._registry.destroy(page_id, widget)
        finally:
            if not destroyed:
                widget.deleteLater()
