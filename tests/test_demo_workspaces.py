# -*- coding: utf-8 -*-
"""从 Demo 主导航操作各个桌面工作区示例。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTabBar

from demo.main_window import MainWindow
from demo.pages import USAGE, workspaces
from InstructionX_UIKit.theme import ThemeManager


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
    for _ in range(8):
        demo.add_button.click()
    assert tabs.count() == 8 and not demo.add_button.isEnabled()
    assert len(set(tabs.tab_ids)) == 8
    print("[通过] 标签页搜索、排序、关闭、恢复、常驻首页与内容容量")


def main():
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.show()
    try:
        check_tabs(window)
    finally:
        window.close()
        app.processEvents()


if __name__ == "__main__":
    main()
