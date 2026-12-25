# -*- coding: utf-8 -*-
"""UIKit 桌面工作区的无 QWidget 布局模型。"""

from .layout import PanelPlacement, WorkspaceLayout
from .screen_adaptation import set_screen_adaptation
from .persistence import LayoutPersistence
from .dock import AutoHideDockWidget, DockManager, DockPanelSpec, MissingDockPanel
from .tab_workspace import TabWorkspace
from .floating_panel import FloatingPanel
from .commands import CommandRegistry, CommandSpec
from .shortcuts import ShortcutManager
from .focus import FocusManager
from .dragdrop import DragDropManager, DragDropPayload
from .clipboard import ClipboardManager
from .undo import UndoRedoCommand, UndoRedoManager
from .command_palette import CommandPalette
from .bottom_panel import BottomPanel
from .workspace_view import WorkspaceView
from .windows import WindowPlacement, WorkspaceWindowLayout, WorkspaceWindowManager
from .paint_contributions import (
    PaintContribution,
    PaintContributionRegistry,
    PaintContributionHost,
)
from .contributions import (
    PageContribution,
    PageContributionRegistry,
    PageContributionHost,
    PanelContribution,
    PanelContributionRegistry,
    PanelContributionHost,
    CommandContribution,
    CommandContributionRegistry,
    CommandContributionHost,
    NavigationContribution,
    NavigationContributionRegistry,
    NavigationContributionHost,
    MenuContribution,
    MenuContributionRegistry,
    MenuContributionHost,
    ContextMenuRequest,
    ContextMenuContribution,
    ContextMenuContributionRegistry,
    ContextMenuContributionHost,
    ToolbarContribution,
    ToolbarContributionRegistry,
    ToolbarContributionHost,
    PropertyEditorContribution,
    PropertyEditorContributionRegistry,
    PropertyEditorContributionHost,
    EditorContribution,
    EditorContributionRegistry,
    EditorContributionHost,
)

__all__ = [
    "PanelPlacement", "WorkspaceLayout", "LayoutPersistence",
    "DockPanelSpec", "MissingDockPanel", "AutoHideDockWidget", "DockManager",
    "TabWorkspace",
    "FloatingPanel", "set_screen_adaptation",
    "CommandSpec", "CommandRegistry",
    "ShortcutManager", "FocusManager",
    "DragDropManager", "DragDropPayload", "ClipboardManager",
    "UndoRedoCommand", "UndoRedoManager",
    "CommandPalette",
    "BottomPanel", "WorkspaceView",
    "WindowPlacement", "WorkspaceWindowLayout", "WorkspaceWindowManager",
    "PaintContribution", "PaintContributionRegistry", "PaintContributionHost",
    "PageContribution", "PageContributionRegistry", "PageContributionHost",
    "PanelContribution", "PanelContributionRegistry", "PanelContributionHost",
    "CommandContribution", "CommandContributionRegistry", "CommandContributionHost",
    "NavigationContribution", "NavigationContributionRegistry", "NavigationContributionHost",
    "MenuContribution", "MenuContributionRegistry", "MenuContributionHost",
    "ContextMenuRequest", "ContextMenuContribution",
    "ContextMenuContributionRegistry", "ContextMenuContributionHost",
    "ToolbarContribution", "ToolbarContributionRegistry", "ToolbarContributionHost",
    "PropertyEditorContribution", "PropertyEditorContributionRegistry",
    "PropertyEditorContributionHost",
    "EditorContribution", "EditorContributionRegistry", "EditorContributionHost",
]
