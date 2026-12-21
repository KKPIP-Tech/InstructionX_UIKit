# -*- coding: utf-8 -*-
"""从 Demo 主导航操作各个桌面工作区示例。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget, QTabBar, QToolButton
from shiboken6 import isValid

from demo.main_window import MainWindow
from demo.pages import USAGE, docking, workspaces
from InstructionX_UIKit.desktop import AutoHideDockWidget, MissingDockPanel, set_screen_adaptation
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import wait_for_scene


def open_example(window, key, cls, component):
    assert component in USAGE[key]
    window._sidebar._search.setText(component)
    assert not window._sidebar._items[key].isHidden()
    window._sidebar._search.clear()
    window.navigate(key)
    QApplication.processEvents()
    example = window._page_cache[key].findChild(cls)
    assert example and example.isVisible()
    return example


def check_tabs(window):
    demo = open_example(window, "tab_workspace", workspaces.TabExample, "TabWorkspace")
    tabs = demo.tabs
    assert tabs.tab_ids == ("home", "note-1", "note-2")
    tabs.set_current_tab("home")
    assert not demo.close_button.isEnabled()
    tabs.tabCloseRequested.emit(0)
    assert tabs.count() == 3 and tabs.current_tab_id == "home"
    tabs.set_current_tab("note-1")
    tabs.currentWidget().setPlainText("编辑后内容")
    bar = tabs.tabBar()
    bar.moveTab(1, 2)
    assert tabs.current_tab_id == "note-1" and tabs.tab_ids[-1] == "note-1"
    assert demo.status.text().endswith("note-1")
    button = bar.tabButton(2, QTabBar.RightSide) or bar.tabButton(2, QTabBar.LeftSide)
    assert button is not None
    QTest.mouseClick(button, Qt.LeftButton)
    assert tabs.count() == 2 and demo.reopen_button.isEnabled()
    demo.reopen_button.click()
    assert tabs.current_tab_id == "note-1" and tabs.currentWidget().toPlainText() == "编辑后内容"
    assert not demo.reopen_button.isEnabled()
    bar.setFocus()
    accessible = QAccessible.queryAccessibleInterface(bar)
    assert "固定" in accessible.child(0).text(QAccessible.Description)
    assert "Delete" in accessible.child(tabs.currentIndex()).text(QAccessible.Description)
    QTest.keyClick(bar, Qt.Key_Delete)
    assert tabs.count() == 2 and bar.hasFocus() and demo.reopen_button.isEnabled()
    demo.reopen_button.click()
    assert tabs.current_tab_id == "note-1" and tabs.currentWidget().toPlainText() == "编辑后内容"
    for _ in range(8):
        demo.add_button.click()
    assert tabs.count() == 8 and not demo.add_button.isEnabled()
    assert len(set(tabs.tab_ids)) == 8
    print("[通过] 标签页搜索、排序、关闭、恢复、常驻首页与内容容量")


def check_workspace(window):
    demo = open_example(window, "workspace_view", workspaces.WorkspaceExample, "WorkspaceView")
    workspace = demo.workspace
    assert workspace.is_bottom_panel_visible() and demo.output.line_count() == 1
    workspace.tab_workspace.set_current_tab("check")
    assert "检查清单" in demo.output.toPlainText() and demo.output.line_count() == 2
    handle = workspace.splitter.handle(1)
    initial = workspace.splitter_sizes()
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.LeftButton, pos=start)
    QTest.mouseMove(handle, start - QPoint(0, 35), delay=20)
    QTest.mouseRelease(handle, Qt.LeftButton, pos=start)
    QApplication.processEvents()
    saved = workspace.splitter_sizes()
    assert saved[0] < initial[0] and saved[1] > initial[1], (saved, initial)
    demo.save_button.click()
    assert demo.restore_button.isEnabled()
    workspace.restore_splitter_sizes(initial)
    workspace.bottom_panel._hide_button.click()
    QApplication.processEvents()
    assert not demo.save_button.isEnabled() and not workspace.is_bottom_panel_visible()
    demo.restore_button.click()
    QApplication.processEvents()
    assert workspace.is_bottom_panel_visible() and demo.save_button.isEnabled()
    assert saved == workspace.splitter_sizes(), (saved, workspace.splitter_sizes())
    print("[通过] 实际拖动分隔条、底栏关闭后恢复比例并保留文档")


def check_bottom(window):
    demo = open_example(window, "bottom_panel", workspaces.BottomExample, "BottomPanel")
    demo.choice.set_current(1)
    demo.note.setPlainText("临时记录")
    demo.panel._hide_button.click()
    assert demo.show_button.isEnabled() and not demo.panel.isVisible()
    demo.show_button.click()
    demo.allow_close.click()
    assert not demo.panel.is_closable() and demo.panel._hide_button.isHidden()
    for _ in range(12):
        demo.choice.set_current(0)
        assert demo.panel.content() is demo.output and demo.output.isVisible()
        assert demo.note.parent() is demo and not demo.note.isVisible()
        demo.choice.set_current(1)
        assert demo.panel.content() is demo.note and demo.note.isVisible()
        assert demo.output.parent() is demo and not demo.output.isVisible()
    assert demo.note.toPlainText() == "临时记录"
    print("[通过] 底部面板切换、隐藏和复用后内容与父子关系正确")


def check_floating(window):
    demo = open_example(window, "floating_panel", workspaces.FloatingExample, "FloatingPanel")
    assert not demo.panel.isVisible() and not demo.restore_button.isEnabled()
    demo.open_button.click()
    QApplication.processEvents()
    assert demo.note.isVisible() and not demo.panel.isModal()
    demo.note.setPlainText("保留浮窗内容")
    demo.panel.setGeometry(42, 62, 365, 224)
    demo.save_button.click()
    expected = demo.panel.geometry_state()
    demo.panel.setGeometry(65, 80, 460, 290)
    QTest.keyClick(demo.panel, Qt.Key_Escape)
    assert not demo.panel.isVisible() and not demo.close_button.isEnabled()
    demo.restore_button.click()
    QApplication.processEvents()
    assert demo.panel.isVisible() and demo.panel.geometry_state() == expected
    window.navigate("tokens")
    QApplication.processEvents()
    assert not demo.panel.isVisible()
    window.navigate("floating_panel")
    assert not demo.panel.isVisible()
    demo.open_button.click()
    assert demo.note.toPlainText() == "保留浮窗内容"
    demo.close_button.click()
    assert not demo.save_button.isEnabled() and not demo.panel.isVisible()
    print("[通过] 独立浮窗几何恢复、Esc 关闭、切页关闭和再次打开")


def check_commands(window):
    demo = open_example(window, "command_palette", workspaces.CommandExample, "CommandPalette")
    assert demo._palette is None
    original = demo.note.toPlainText()
    demo.open_button.click()
    QApplication.processEvents()
    palette = demo._palette
    search = palette.search_input()
    assert palette.isVisible() and len(palette.visible_command_ids()) == 4
    search.setText("追加")
    QTest.keyClick(search, Qt.Key_Return)
    assert not palette.isVisible() and "note.add" in demo.status.text()
    assert demo.note.toPlainText().startswith(original + "\n")
    demo.open_button.click()
    search.setText("note.clear")
    QTest.keyClick(search, Qt.Key_Return)
    assert not demo.note.toPlainText() and not demo.commands.command("note.clear").enabled
    demo.open_button.click()
    search.setText("清空")
    QTest.keyClick(search, Qt.Key_Return)
    assert palette.isVisible() and not demo.note.toPlainText()
    search.setText("恢复")
    QTest.keyClick(search, Qt.Key_Return)
    assert demo.note.toPlainText() == original and demo.commands.command("note.select").enabled
    demo.open_button.click()
    window.navigate("tokens")
    QApplication.processEvents()
    assert not palette.isVisible() and demo.note.toPlainText() == original
    print("[通过] 命令面板懒加载、搜索、执行、动态禁用与切页清理")


def check_docks(window):
    demo = open_example(window, "dock_manager", docking.DockExample, "DockManager")
    assert not demo.host.isWindow() and demo.host.isVisible()
    demo.document.setPlainText("仅保留在本页")
    demo.group_button.click()
    QApplication.processEvents()
    assert demo.tools in demo.host.tabifiedDockWidgets(demo.outline)
    demo.split_button.click()
    QApplication.processEvents()
    wait_for_scene(lambda: demo.host.height() >= demo.host.sizeHint().height(),
                   "滚动页扩展至上下分栏的完整高度")
    assert demo.outline.geometry().bottom() < demo.tools.y()
    demo.host.resizeDocks([demo.outline, demo.tools], [128, 170], Qt.Vertical)
    QApplication.processEvents()
    before = (demo.outline.geometry(), demo.tools.geometry())
    demo.save_button.click()
    assert demo.restore_button.isEnabled()
    demo.float_button.click()
    QApplication.processEvents()
    assert demo.tools.isFloating() and demo.tools.isVisible()
    demo.reset_button.click()
    QApplication.processEvents()
    assert demo.docks.panel_area("tools") == "right" and not demo.tools.isFloating()
    demo.outline.close()
    demo.restore_button.click()
    QApplication.processEvents()
    assert demo.outline.isVisible() and demo.tools.isVisible()
    assert (demo.outline.geometry(), demo.tools.geometry()) == before
    assert demo.document.toPlainText() == "仅保留在本页"
    demo.float_button.click()
    window.navigate("tokens")
    QApplication.processEvents()
    assert not demo.tools.isVisible()
    window.navigate("dock_manager")
    demo.reset_button.click()
    QApplication.processEvents()
    assert not demo.tools.isFloating() and demo.tools.isVisible()
    print("[通过] 停靠页合并拆分、浮动回收、手调高度保存与恢复")


def check_dock_sizes():
    """滚动区跨过换行和滚动条阈值时，同一尺寸的原生分栏应精确往返。"""
    for size in ((1080, 796), (1220, 845), (1440, 900)):
        window = MainWindow()
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        # 分别固定三种逻辑尺寸，隔离测试机当前屏幕可用区对窗口的限制。
        set_screen_adaptation(window, False)
        window.resize(*size)
        window.show()
        try:
            assert QTest.qWaitForWindowExposed(window, 3000)
            check_docks(window)
        finally:
            window.close()
            window.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    print("[通过] 窄屏、临界宽度与默认尺寸下恢复嵌入式停靠区的分栏比例")


def check_auto_hide(window):
    demo = open_example(window, "auto_hide_dock", docking.AutoHideExample, "AutoHideDockWidget")
    assert isinstance(demo.dock, AutoHideDockWidget)
    demo.content.setCurrentRow(1)
    demo.collapse_button.click()
    QTest.qWait(40)
    assert not demo.dock.auto_hide_revealed and demo.content.isHidden()
    previous = demo.document.height()
    assert demo.dock.titleBarWidget().isVisible() and demo.expand_button.isEnabled()
    demo.expand_button.click()
    QTest.qWait(40)
    assert demo.content.isVisible() and demo.content.currentRow() == 1
    assert demo.document.height() < previous
    pin = demo.dock.titleBarWidget().findChild(QToolButton)
    QTest.mouseClick(pin, Qt.LeftButton)
    assert not demo.dock.auto_hide_enabled and demo.content.isVisible()
    assert not demo.collapse_button.isEnabled() and not demo.expand_button.isEnabled()
    demo.pin_button.click()
    assert demo.dock.auto_hide_enabled and demo.collapse_button.isEnabled()
    print("[通过] 自动隐藏面板收起后释放空间，展开保留选择，固定按钮双向同步")


def check_missing(window):
    demo = open_example(window, "missing_dock", docking.MissingExample, "MissingDockPanel")
    demo.document.setPlainText("不应丢失")
    for _ in range(10):
        placeholder = demo.docks.panel("review").widget()
        assert isinstance(placeholder, MissingDockPanel) and placeholder.panel_id == "review"
        assert placeholder.isVisible() and demo.docks.panel_area("review") == "right"
        demo.load_button.click()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QApplication.processEvents()
        panel = demo.docks.panel("review")
        assert not isValid(placeholder) and panel.widget().count() == 2
        assert panel.isVisible() and demo.remove_button.isEnabled()
        demo.remove_button.click()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QApplication.processEvents()
        assert not isValid(panel) and len(demo.host.findChildren(QDockWidget)) == 1
        assert demo.document.toPlainText() == "不应丢失"
    print("[通过] 重复加载和卸载十次，旧面板释放、占位位置和中央正文保持")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.show()
    try:
        check_tabs(window)
        check_workspace(window)
        check_bottom(window)
        check_floating(window)
        check_commands(window)
        check_docks(window)
        check_auto_hide(window)
        check_missing(window)
    finally:
        window.close()
        app.processEvents()
    check_dock_sizes()


if __name__ == "__main__":
    main()
