# -*- coding: utf-8 -*-
"""UIKit 桌面工作区的无 QWidget 布局模型。"""

from .layout import PanelPlacement, WorkspaceLayout
from .dock import DockManager, DockPanelSpec
from .tab_workspace import TabWorkspace
from .floating_panel import FloatingPanel
from .commands import CommandRegistry, CommandSpec
from .shortcuts import ShortcutManager
from .command_palette import CommandPalette
from .bottom_panel import BottomPanel
from .workspace_view import WorkspaceView

__all__ = [
    "PanelPlacement", "WorkspaceLayout", "DockPanelSpec", "DockManager",
    "TabWorkspace",
    "FloatingPanel",
    "CommandSpec", "CommandRegistry",
    "ShortcutManager",
    "CommandPalette",
    "BottomPanel", "WorkspaceView",
]
