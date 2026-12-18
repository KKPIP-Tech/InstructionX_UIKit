# -*- coding: utf-8 -*-
"""独立 PySide6 宿主示例。

该模块只依赖 PySide6 和 InstructionX_UIKit 的公开 API，不依赖 Demo 主窗口、
InstructionX 服务或业务模块。宿主上下文、示例文案和命令回调都由本模块提供，
用于验证 Contribution API 可以嵌入任意 PySide6 QMainWindow。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QToolBar,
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
    MenuContribution,
    MenuContributionHost,
    MenuContributionRegistry,
    PageContribution,
    PageContributionHost,
    PageContributionRegistry,
    PanelContribution,
    PanelContributionHost,
    PanelContributionRegistry,
    TabWorkspace,
    ToolbarContribution,
    ToolbarContributionHost,
    ToolbarContributionRegistry,
    WorkspaceView,
)

__all__ = ["StandaloneHostWindow", "create_standalone_host"]


class StandaloneHostWindow(QMainWindow):
    """可独立运行的公开 Contribution API 宿主窗口。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle("UIKit 独立 PySide6 宿主")
        self.resize(860, 560)
        self.setMenuBar(QMenuBar(self))

        self._status = QLabel("独立宿主已创建")
        self._status.setObjectName("standaloneHostStatus")
        self._workspace = WorkspaceView(tabs=TabWorkspace(parent=self))
        self.setCentralWidget(self._workspace)
        self._context = {
            "status": self._status,
            "message": "页面由独立 PySide6 宿主提供",
            "panel_message": "Dock 内容由独立 PySide6 宿主提供",
        }
        self._workspace.set_bottom_panel(self._status, "状态", visible=True)

        self._build_pages()
        self._build_panels()
        self._build_commands()
        self._build_menu()
        self._build_context_menu()
        self._build_toolbar()

    def _set_status(self, text: str) -> None:
        self._status.setText(str(text))

    def _build_pages(self) -> None:
        registry = PageContributionRegistry(self)
        registry.register(PageContribution(
            "standalone.welcome",
            "独立宿主",
            owner="standalone-example",
            factory=lambda context, parent: self._make_label(
                context["message"], parent
            ),
        ))
        self._page_registry = registry
        self._page_host = PageContributionHost(
            self._workspace.tab_workspace,
            registry,
            self,
        )
        self._page_host.mount("standalone.welcome", self._context, select=True)

    def _build_panels(self) -> None:
        registry = PanelContributionRegistry(self)
        registry.register(PanelContribution(
            "standalone.inspector",
            "独立面板",
            owner="standalone-example",
            area="right",
            factory=lambda context, parent: self._make_label(
                context["panel_message"], parent
            ),
        ))
        self._panel_registry = registry
        self._dock_manager = DockManager(self, "standalone-example", self)
        self._panel_host = PanelContributionHost(
            self._dock_manager,
            registry,
            self,
        )
        self._panel_host.mount("standalone.inspector", self._context)

    def _build_commands(self) -> None:
        registry = CommandContributionRegistry(self)
        registry.register(CommandContribution(
            "standalone.ping",
            "刷新状态",
            owner="standalone-example",
            category="示例",
            shortcut="Ctrl+R",
            execute=lambda _context: self._set_status("独立宿主命令已执行"),
        ))
        self._command_registry = registry
        self._commands = CommandRegistry(self)
        self._command_host = CommandContributionHost(
            self._commands,
            registry,
            self,
        )
        self._command_host.mount("standalone.ping", self._context)

    def _build_menu(self) -> None:
        registry = MenuContributionRegistry(self)
        registry.register(MenuContribution(
            "standalone.file",
            "示例",
            owner="standalone-example",
            factory=lambda _context, parent: self._make_menu(parent),
        ))
        self._menu_registry = registry
        self._menu_host = MenuContributionHost(
            self.menuBar(),
            registry,
            self,
        )
        self._menu_host.mount("standalone.file", self._context)

    def _build_toolbar(self) -> None:
        registry = ToolbarContributionRegistry(self)
        registry.register(ToolbarContribution(
            "standalone.main",
            "独立宿主工具栏",
            owner="standalone-example",
            factory=lambda _context, parent: self._make_toolbar(parent),
        ))
        self._toolbar_registry = registry
        self._toolbar_host = ToolbarContributionHost(self, registry, self)
        self._toolbar_host.mount("standalone.main", self._context)

    def _build_context_menu(self) -> None:
        registry = ContextMenuContributionRegistry(self)
        registry.register(ContextMenuContribution(
            "standalone.status",
            "状态操作",
            owner="standalone-example",
            factory=lambda _request, parent: self._make_context_menu(parent),
        ))
        self._context_menu_registry = registry
        self._context_menu_host = ContextMenuContributionHost(registry, self)
        self._context_menu_host.mount(
            "standalone.status",
            self._status,
            self._context,
        )

    def _make_context_menu(self, parent: QWidget | None) -> QMenu:
        menu = QMenu(parent)
        action = QAction("刷新状态", menu)
        action.triggered.connect(lambda: self._commands.execute("standalone.ping"))
        menu.addAction(action)
        return menu

    def _make_menu(self, parent: QWidget | None) -> QMenu:
        menu = QMenu(parent)
        action = QAction("刷新状态", menu)
        action.triggered.connect(lambda: self._commands.execute("standalone.ping"))
        menu.addAction(action)
        return menu

    def _make_toolbar(self, parent: QWidget | None) -> QToolBar:
        toolbar = QToolBar("独立宿主工具栏", parent)
        action = QAction("执行命令", toolbar)
        action.triggered.connect(lambda: self._commands.execute("standalone.ping"))
        toolbar.addAction(action)
        return toolbar

    @staticmethod
    def _make_label(text: str, parent: QWidget | None) -> QLabel:
        label = QLabel(str(text), parent)
        label.setWordWrap(True)
        label.setMargin(16)
        return label


def create_standalone_host(parent: QWidget | None = None) -> StandaloneHostWindow:
    """创建独立宿主窗口，调用方负责显示和持有实例。"""
    return StandaloneHostWindow(parent)
