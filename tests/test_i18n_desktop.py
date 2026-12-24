# -*- coding: utf-8 -*-
"""工作区文案热切换不污染固定 ID、布局状态与自定义面板。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks
from InstructionX_UIKit.desktop import LayoutPersistence, WorkspaceWindowLayout


from PySide6.QtWidgets import QLabel, QMainWindow, QToolButton

from InstructionX_UIKit.desktop import (
    BottomPanel, CommandPalette, CommandRegistry, CommandSpec, DockManager, DockPanelSpec, PanelPlacement,
    TabWorkspace, WorkspaceLayout,
)


def check_layout():
    set_language("en")
    layout = WorkspaceLayout.from_dict({"panels": [{}, 1, {"panel_id": "ok", "area": "xx"}]})
    assert layout.diagnostics[0] == "Skipped panel 0: panel_id cannot be empty"
    assert layout.diagnostics[-1] == "Skipped panel 2: Unknown panel area: 'xx'"
    assert WorkspaceWindowLayout.from_dict({"windows": "a"}).diagnostics == (
        "Ignored windows because it is not an array",)
    _, errors = LayoutPersistence.load(ROOT / "temp" / "i18n-nonexistent.json")
    assert errors[0].startswith("Layout file not found:")
    set_language(None)
    print("[通过] 无窗口的布局恢复和嵌套诊断使用应用语言")


def main():
    check_layout()
    host = QMainWindow()
    manager = DockManager(host)
    layout = WorkspaceLayout()
    layout.add_panel(PanelPlacement("extra", area="left"))
    layout.add_panel(PanelPlacement("known", area="right"))
    known = manager.add_panel(DockPanelSpec("known", "我的面板", area="right"), QWidget(host))
    registry = CommandRegistry()
    registry.register(CommandSpec("cmd", "打开", "文件", "Ctrl+O"))
    palette = CommandPalette(registry, parent=host)
    palette.search_input().setText("打开")
    current = palette.results_view().currentItem()
    set_translations({"commands.category": "{category}: {title}",
                      "commands.shortcut": "{shortcut} {title}"}, root=palette)
    assert current.text() == "Ctrl+O 文件: 打开"
    assert palette.results_view().currentItem() is current
    assert palette.search_input().text() == "打开" and palette.visible_command_ids() == ("cmd",)
    tabs = TabWorkspace(parent=host)
    bottom = BottomPanel(parent=host)
    set_language("en", root=host)
    assert manager.restore_layout(layout, show_missing=True) == ("Unknown panel: extra",)
    panel = manager.panel("extra")
    panel.set_auto_hide_enabled(True)
    assert panel.windowTitle() == "Missing panel: extra"
    assert palette.windowTitle() == "Command palette" and palette.search_input().placeholderText() == "Search commands…"
    assert tabs.accessibleName() == "Tab workspace" and bottom.accessibleName() == "Bottom panel"
    assert panel.widget()._detail.text() == "Panel not found: extra"
    assert panel._title_bar.findChild(QToolButton).accessibleName() == "Pin panel"
    set_translations({"dock.missing_title": "Unavailable: {panel_id}"}, root=host)
    assert panel.windowTitle() == panel._title_bar.findChild(QLabel).text() == "Unavailable: extra"
    set_language(None, root=host)
    assert panel._title_bar.findChild(QToolButton).text() == "固定"
    assert panel.widget()._detail.text() == "未找到面板: extra"
    assert known.windowTitle() == "我的面板" and panel.objectName() == "extra"
    assert set(manager.panel_ids) == {"known", "extra"}
    assert manager.save_layout().panel("extra").panel_id == "extra"
    delete(host)
    print("[通过] 命令、底栏、标签、停靠区与缺失面板状态相互独立")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
