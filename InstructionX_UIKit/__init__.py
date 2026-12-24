# -*- coding: utf-8 -*-
"""InstructionX_UIKit：纯组件 / 布局 / 动画 / 图表 UI 库。

本包为独立 UIKit，**不含任何演示数据与 Demo 逻辑**：所有内容由调用方
通过 API 传入。演示程序见仓库根目录的 ``demo/`` 包（``python main.py``
启动）。

快速上手::

    import sys
    from PySide6.QtWidgets import QApplication
    from InstructionX_UIKit.theme import ThemeManager
    from InstructionX_UIKit.components import Button

    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)   # 应用全局主题（默认亮色）
    btn = Button("确定", variant="primary")
    btn.show()
    app.exec()
"""

from ._misans import MISANS_NOTICE
from .i18n import retranslate, set_language, set_translations, translate, translation_catalog
from .theme import ThemeManager, T, apply_shadow, build_qss, set_font, set_property
from .tokens import (
    LIGHT,
    DARK,
    FONT_FAMILY,
    MONO_FAMILY,
    Breakpoint,
    DURATION,
    EASING,
    TokenState,
    DensitySpec,
    DENSITY_PROFILES,
)
from .icons import (
    Icon,
    get_icon,
    get_pixmap,
    icon_names,
    icon_svg,
    search_icons,
    ICON_NAMES,
    ICONOIR_LICENSE,
    ICONOIR_NAMES,
    ICONOIR_REGULAR_NAMES,
    ICONOIR_SOLID_NAMES,
    ICONOIR_SOURCE,
    ICONOIR_VERSION,
)
from .data import DataColumn, DataFilterProxyModel, DataModel
from .accessibility import accessibility_state, set_accessible
from .density import DensityManager
from .desktop import (
    AutoHideDockWidget,
    DockManager,
    DockPanelSpec,
    MissingDockPanel,
    FloatingPanel,
    set_screen_adaptation,
    CommandRegistry,
    CommandSpec,
    CommandPalette,
    ShortcutManager,
    FocusManager,
    DragDropManager,
    DragDropPayload,
    ClipboardManager,
    UndoRedoCommand,
    UndoRedoManager,
    BottomPanel,
    PanelPlacement,
    LayoutPersistence,
    TabWorkspace,
    WorkspaceView,
    WorkspaceLayout,
    WindowPlacement,
    WorkspaceWindowLayout,
    WorkspaceWindowManager,
    PaintContribution,
    PaintContributionRegistry,
    PaintContributionHost,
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

__version__ = "alpha-v1.0.5"

__all__ = [
    "__version__",
    "set_language", "set_translations", "translation_catalog", "translate", "retranslate",
    # theme
    "ThemeManager",
    "T",
    "build_qss",
    "apply_shadow",
    "set_font",
    "set_property",
    # tokens
    "LIGHT",
    "DARK",
    "MISANS_NOTICE",
    "FONT_FAMILY",
    "MONO_FAMILY",
    "Breakpoint",
    "DURATION",
    "EASING",
    "TokenState",
    "DensitySpec",
    "DENSITY_PROFILES",
    # icons
    "Icon",
    "get_icon",
    "get_pixmap",
    "icon_svg",
    "icon_names",
    "search_icons",
    "ICON_NAMES",
    "ICONOIR_NAMES",
    "ICONOIR_REGULAR_NAMES",
    "ICONOIR_SOLID_NAMES",
    "ICONOIR_VERSION",
    "ICONOIR_SOURCE",
    "ICONOIR_LICENSE",
    # data model
    "DataColumn",
    "DataModel",
    "DataFilterProxyModel",
    # accessibility
    "set_accessible",
    "accessibility_state",
    "DensityManager",
    # desktop layout
    "PanelPlacement",
    "WorkspaceLayout",
    "LayoutPersistence",
    "DockPanelSpec",
    "MissingDockPanel",
    "AutoHideDockWidget",
    "DockManager",
    "TabWorkspace",
    "FloatingPanel",
    "set_screen_adaptation",
    "CommandSpec",
    "CommandRegistry",
    "ShortcutManager",
    "FocusManager",
    "DragDropManager",
    "DragDropPayload",
    "ClipboardManager",
    "UndoRedoCommand",
    "UndoRedoManager",
    "CommandPalette",
    "BottomPanel",
    "WorkspaceView",
    "WindowPlacement",
    "WorkspaceWindowLayout",
    "WorkspaceWindowManager",
    "PaintContribution",
    "PaintContributionRegistry",
    "PaintContributionHost",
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
