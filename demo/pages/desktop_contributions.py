# -*- coding: utf-8 -*-
"""桌面 UI Contribution 演示页。

本页只在 Demo 中创建示例页面、菜单、工具栏、命令、导航、Dock、属性编辑器和编辑器数据。
UIKit 贡献 API 不保存这些业务对象，宿主回调和示例文案也全部属于 Demo。
"""

from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QPushButton,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit import (
    CommandContribution,
    CommandContributionHost,
    CommandContributionRegistry,
    CommandRegistry,
    ContextMenuContribution,
    ContextMenuContributionHost,
    ContextMenuContributionRegistry,
    DockManager,
    EditorContribution,
    EditorContributionHost,
    EditorContributionRegistry,
    MenuContribution,
    MenuContributionHost,
    MenuContributionRegistry,
    NavigationContribution,
    NavigationContributionHost,
    NavigationContributionRegistry,
    PageContribution,
    PageContributionHost,
    PageContributionRegistry,
    PanelContribution,
    PanelContributionHost,
    PanelContributionRegistry,
    PropertyEditorContribution,
    PropertyEditorContributionHost,
    PropertyEditorContributionRegistry,
    TabWorkspace,
    ToolbarContribution,
    ToolbarContributionHost,
    ToolbarContributionRegistry,
    WorkspaceView,
)
from InstructionX_UIKit.components import NavMenu

from .common import Section, hint_label, make_page, usage_section
from ..standalone_host import StandaloneHostWindow

__all__ = ["create_page"]


class _ContributionPreview(QWidget):
    """Demo 自己提供业务上下文的桌面扩展预览。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(430)

        self._window = QMainWindow(self)
        self._window.setWindowTitle("Demo 宿主工作台")
        self._window.setMinimumSize(760, 390)
        self._window.setMenuBar(QMenuBar(self._window))

        self._status = QLabel("等待 Demo 操作")
        self._standalone_window: StandaloneHostWindow | None = None
        self._status.setWordWrap(True)

        self._workspace = WorkspaceView()
        self._workspace.tab_workspace.setMinimumHeight(150)
        central = QWidget()
        central_layout = QHBoxLayout(central)
        central_layout.setContentsMargins(8, 8, 8, 8)
        central_layout.setSpacing(8)
        self._nav_menu = NavMenu()
        self._nav_menu.setMinimumWidth(132)
        central_layout.addWidget(self._nav_menu)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        content_layout.addWidget(self._status)
        content_layout.addWidget(self._workspace, 1)
        central_layout.addWidget(content, 1)
        self._window.setCentralWidget(central)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        open_button = QPushButton("打开独立 PySide6 宿主示例")
        open_button.clicked.connect(self._open_standalone_host)
        root.addWidget(open_button)
        root.addWidget(self._window)

        self._context = {
            "status": self._status,
            "text": "页面内容由 Demo 工厂提供",
            "panel_text": "Dock 内容由 Demo 工厂提供",
            "property_text": "属性编辑器内容由 Demo 工厂提供",
            "editor_text": "编辑器内容由 Demo 工厂提供",
        }
        self._build_pages()
        self._build_editor()
        self._build_navigation()
        self._build_commands()
        self._build_menu()
        self._build_context_menu()
        self._build_toolbar()
        self._build_panel()

    def _build_editor(self) -> None:
        registry = EditorContributionRegistry(self)
        registry.register(EditorContribution(
            "demo.editor",
            "Demo 编辑器",
            owner="demo",
            editor_type="text",
            language="demo",
            factory=lambda context, parent: QLabel(
                context["editor_text"], parent
            ),
        ))
        self._editor_registry = registry
        self._editor_host = EditorContributionHost(
            self._workspace.tab_workspace,
            registry,
            self,
        )
        self._editor_host.mount("demo.editor", self._context)

    def _set_status(self, text: str) -> None:
        self._status.setText(text)

    def _open_standalone_host(self) -> None:
        if self._standalone_window is None:
            self._standalone_window = StandaloneHostWindow()
            self._standalone_window.destroyed.connect(
                lambda: setattr(self, "_standalone_window", None)
            )
        self._standalone_window.show()
        self._standalone_window.raise_()
        self._standalone_window.activateWindow()

    def _build_pages(self) -> None:
        registry = PageContributionRegistry(self)
        registry.register(PageContribution(
            "overview",
            "概览",
            owner="demo",
            factory=lambda context, parent: QLabel(context["text"], parent),
        ))
        registry.register(PageContribution(
            "details",
            "详情",
            owner="demo",
            factory=lambda _context, parent: QLabel("Demo 详情页", parent),
        ))
        self._page_registry = registry
        self._page_host = PageContributionHost(
            self._workspace.tab_workspace,
            registry,
            self,
        )
        self._page_host.mount("overview", self._context, select=True)
        self._page_host.mount("details", self._context)

    def _build_navigation(self) -> None:
        registry = NavigationContributionRegistry(self)
        registry.register(NavigationContribution(
            "overview",
            "概览",
            owner="demo",
            group="工作区",
            activate=lambda _context: self._workspace.tab_workspace.set_current_tab(
                "overview"
            ),
        ))
        registry.register(NavigationContribution(
            "details",
            "详情",
            owner="demo",
            group="工作区",
            activate=lambda _context: self._workspace.tab_workspace.set_current_tab(
                "details"
            ),
        ))
        self._navigation_registry = registry
        self._navigation_host = NavigationContributionHost(
            self._nav_menu,
            registry,
            self,
        )
        self._navigation_host.mount("overview", self._context)
        self._navigation_host.mount("details", self._context)
        self._nav_menu.set_current("overview")

    def _build_commands(self) -> None:
        registry = CommandContributionRegistry(self)
        registry.register(CommandContribution(
            "demo.save",
            "保存 Demo 状态",
            owner="demo",
            category="Demo",
            shortcut="Ctrl+S",
            execute=lambda context: self._set_status("Demo 命令已执行")
            if context is not None else None,
        ))
        commands = CommandRegistry(self)
        self._command_registry = registry
        self._commands = commands
        self._command_host = CommandContributionHost(commands, registry, self)
        self._command_host.mount("demo.save", self._context)

    def _build_menu(self) -> None:
        open_action = QAction("打开 Demo 数据", self)
        open_action.triggered.connect(
            lambda: self._set_status("Demo 菜单动作已触发")
        )
        save_action = QAction("保存 Demo 状态", self)
        save_action.triggered.connect(
            lambda: self._set_status("Demo 保存动作已触发")
        )
        registry = MenuContributionRegistry(self)
        registry.register(MenuContribution(
            "file",
            "文件",
            owner="demo",
            factory=lambda context, parent: self._create_menu(
                context, parent, open_action, save_action
            ),
        ))
        self._menu_registry = registry
        self._menu_host = MenuContributionHost(
            self._window.menuBar(),
            registry,
            self,
        )
        self._menu_host.mount(
            "file",
            {"open_action": open_action, "save_action": save_action},
        )

    @staticmethod
    def _create_menu(context, parent, open_action, save_action) -> QMenu:
        menu = QMenu(parent)
        menu.addAction(context.get("open_action", open_action))
        menu.addAction(context.get("save_action", save_action))
        return menu

    def _build_toolbar(self) -> None:
        action = QAction("执行命令", self)
        action.triggered.connect(lambda: self._commands.execute("demo.save"))
        registry = ToolbarContributionRegistry(self)
        registry.register(ToolbarContribution(
            "main",
            "Demo 工具栏",
            owner="demo",
            area="top",
            factory=lambda context, parent: self._create_toolbar(
                context, parent, action
            ),
        ))
        self._toolbar_registry = registry
        self._toolbar_host = ToolbarContributionHost(
            self._window,
            registry,
            self,
        )
        self._toolbar_host.mount("main", {"action": action})

    def _build_context_menu(self) -> None:
        """为 Demo 状态标签挂载由 Demo 提供的上下文菜单。"""
        refresh_action = QAction("刷新 Demo 状态", self)
        refresh_action.triggered.connect(
            lambda: self._set_status("Demo 上下文菜单动作已触发")
        )
        registry = ContextMenuContributionRegistry(self)
        registry.register(ContextMenuContribution(
            "status",
            "状态操作",
            owner="demo",
            factory=lambda _request, parent: self._create_context_menu(
                parent, refresh_action
            ),
        ))
        self._context_menu_registry = registry
        self._context_menu_host = ContextMenuContributionHost(registry, self)
        self._context_menu_host.mount(
            "status",
            self._status,
            {"source": "demo-status"},
        )

    @staticmethod
    def _create_context_menu(parent, refresh_action) -> QMenu:
        menu = QMenu(parent)
        menu.addAction(refresh_action)
        return menu

    @staticmethod
    def _create_toolbar(context, parent, action) -> QToolBar:
        toolbar = QToolBar(parent)
        toolbar.addAction(context.get("action", action))
        return toolbar

    def _build_panel(self) -> None:
        registry = PanelContributionRegistry(self)
        registry.register(PanelContribution(
            "inspector",
            "Demo 属性",
            owner="demo",
            area="right",
            factory=lambda context, parent: QLabel(
                context["panel_text"], parent
            ),
        ))
        self._panel_registry = registry
        self._dock_manager = DockManager(self._window, "demo")
        self._panel_host = PanelContributionHost(
            self._dock_manager,
            registry,
            self,
        )
        self._panel_host.mount("inspector", self._context)

        property_registry = PropertyEditorContributionRegistry(self)
        property_registry.register(PropertyEditorContribution(
            "demo.property-editor",
            "Demo 属性编辑器",
            owner="demo",
            property_type="selection",
            area="right",
            factory=lambda context, parent: QLabel(
                context["property_text"], parent
            ),
        ))
        self._property_editor_registry = property_registry
        self._property_editor_host = PropertyEditorContributionHost(
            self._dock_manager,
            property_registry,
            self,
        )
        self._property_editor_host.mount(
            "demo.property-editor",
            self._context,
        )


def create_page() -> QWidget:
    """创建桌面扩展 Demo 页面。"""
    preview = _ContributionPreview()
    box = Section(
        "宿主扩展闭环",
        description="页面、导航、命令、菜单、工具栏和 Dock 均由 Demo 提供上下文，Kit 只负责通用宿主适配。",
    )
    box.layout().addWidget(preview)
    return make_page(
        "桌面 UI Contribution",
        "展示宿主如何组合 UIKit 的扩展契约。所有示例内容、菜单动作和页面状态都在 Demo 内创建。",
        [
            usage_section(
                "PageContribution / PanelContribution / PropertyEditorContribution / EditorContribution / CommandContribution / NavigationContribution / MenuContribution / ContextMenuContribution / ToolbarContribution"
            ),
            hint_label(
                "点击左侧导航切换 Demo 页面，编辑器和属性编辑器由 Demo 工厂提供，工具栏、菜单、上下文菜单和 Dock 内容也由 Demo 提供。"
            ),
            box,
        ],
    )
