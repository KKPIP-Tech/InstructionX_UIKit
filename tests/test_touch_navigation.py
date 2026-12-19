# -*- coding: utf-8 -*-
"""通过 Qt 合成触摸核对按钮、导航、标签标题和关闭按钮的独立操作。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QLabel, QTabBar, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import DENSITY_PROFILES, DensityManager, TabWorkspace, ThemeManager
from InstructionX_UIKit.components import (
    Button, CheckBox, DataGrid, IconButton, NavMenu, Pagination, RadioButton,
    Switch, Tabs, TreeTable,
)
from tests.perf.qt_window_check import checked_callbacks
from tests.test_touch_input import TouchProbe

SIDE = DENSITY_PROFILES["touch"].hit_target


def show(root):
    root.setAttribute(Qt.WA_ShowWithoutActivating)
    density = DensityManager(root)
    density.apply("touch")
    root.show()
    QTest.qWait(45)
    return density, TouchProbe(root)


def dispose(root):
    root.close()
    root.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def check_buttons():
    root = QWidget()
    layout = QVBoxLayout(root)
    buttons = (Button("操作", parent=root), IconButton(text="+", parent=root),
               Switch(parent=root), CheckBox("选项", parent=root), RadioButton("单选", parent=root))
    for widget in buttons:
        layout.addWidget(widget)
    _, probe = show(root)
    try:
        for button in buttons:
            assert min(button.size().toTuple()) >= SIDE
            clicks = []
            link = button.clicked.connect(lambda: clicks.append(True))
            try:
                probe.tap(button, QPoint(1, 1))
                assert clicks == [True]
                if button.isCheckable():
                    assert button.isChecked()
                probe.tap(button, QPoint(SIDE - 2, SIDE - 2))
                assert clicks == [True, True]
                button.setDisabled(True)
                probe.tap(button, button.rect().center())
                assert clicks == [True, True]
            finally:
                button.disconnect(link)
        return probe.starts
    finally:
        dispose(root)


def check_navigation():
    root = QWidget()
    layout = QVBoxLayout(root)
    nav = NavMenu(root)
    nav.add_item("home", "主页", group="分类")
    nav.add_item("tasks", "任务", group="分类")
    pager = Pagination(total=130, parent=root)
    layout.addWidget(nav)
    layout.addWidget(pager)
    grid, tree = DataGrid(parent=root), TreeTable(parent=root)
    model = QStandardItemModel(3, 2, root)
    for view in (grid, tree):
        view.setModel(model)
        view.setMinimumHeight(160)
        layout.addWidget(view)
    _, probe = show(root)
    try:
        probe.tap(nav._items["tasks"], QPoint(1, 1))
        assert nav.current() == "tasks"
        header = nav._groups["分类"]["header"]
        probe.tap(header, QPoint(1, SIDE - 2))
        assert nav.is_collapsed("分类") and not nav._items["tasks"].isVisible()
        probe.tap(header, QPoint(header.width() - 2, 1))
        assert not nav.is_collapsed("分类")
        probe.tap(pager._next_btn, QPoint(1, SIDE - 2))
        assert pager.current() == 2
        probe.tap(pager._prev_btn, QPoint(SIDE - 2, 1))
        assert pager.current() == 1
        for view in (grid, tree):
            for row in (1, 0):
                target = model.index(row, 0)
                rect = view.visualRect(target)
                assert rect.height() >= SIDE
                point = rect.bottomRight() - QPoint(2, 1)
                probe.tap(view.viewport(), point)
                assert view.currentIndex() == target
        return probe.starts
    finally:
        dispose(root)


def close_button(bar, index):
    return bar.tabButton(index, QTabBar.RightSide) or bar.tabButton(index, QTabBar.LeftSide)


def check_tabs():
    root = QWidget()
    layout = QVBoxLayout(root)
    tabs = Tabs(parent=root)
    work = TabWorkspace(parent=root)
    for i in range(3):
        tabs.addTab(QLabel(str(i), tabs), str(i))
        work.add_tab(str(i), QLabel(str(i), work), str(i))
    work.add_tab("pin", QLabel("固定", work), "固定", closable=False)
    layout.addWidget(tabs)
    layout.addWidget(work)
    root.resize(600, 400)
    density, probe = show(root)
    requests = []
    work.tab_close_requested.connect(requests.append)
    bar = work.tabBar()
    try:
        for view in (tabs, work):
            tab_bar = view.tabBar()
            double_clicks = []
            link = view.tabBarDoubleClicked.connect(double_clicks.append)
            for index in (1, 2, 0, 1, 2, 0):
                probe.tap(tab_bar, tab_bar.tabRect(index).topLeft() + QPoint(2, 3))
                assert view.currentIndex() == index and not double_clicks
            QTest.mouseDClick(tab_bar, Qt.LeftButton, pos=QPoint(3, 3))
            assert double_clicks == [0]
            view.disconnect(link)
        for i, variant in enumerate(("line", "card", "segmented")):
            tabs.set_variant(variant)
            target = (i + 1) % 3
            QTest.qWait(25)
            rect = tabs.tabBar().tabRect(target)
            assert min(rect.size().toTuple()) >= SIDE
            probe.tap(tabs.tabBar(), rect.topLeft() + QPoint(2, SIDE - 2))
            assert tabs.currentIndex() == target
        work.setTabsClosable(False)
        work.setTabsClosable(True)
        assert close_button(bar, work.index_of("pin")) is None
        index = work.add_tab("new", QLabel("新增", work), "新")
        QTest.qWait(25)
        button = close_button(bar, index)
        assert min(button.size().toTuple()) >= SIDE
        assert bar.tabRect(index).contains(button.geometry())
        assert work.set_tab_title("new", "文档")
        assert button.accessibleName() == "关闭标签 文档"
        bar.moveTab(index, 1)
        QTest.qWait(65)
        assert work.index_of("new") == 1 and close_button(bar, 1) is button
        rect = bar.tabRect(1)
        left = button.geometry().left() - rect.left()
        right = rect.right() - button.geometry().right()
        assert max(left, right) >= SIDE and rect.contains(button.geometry())
        target_x = rect.left() + 2 if left >= SIDE else rect.right() - 2
        probe.tap(bar, QPoint(target_x, rect.top() + 2))
        assert work.current_tab_id == "new" and not requests
        probe.tap(button, QPoint(2, SIDE - 2))
        assert requests == ["new"] and work.index_of("new") == 1
        for position in (QTabWidget.West, QTabWidget.East, QTabWidget.South, QTabWidget.North):
            work.setTabPosition(position)
            QTest.qWait(25)
            assert bar.tabRect(1).contains(button.geometry())
        tabs.setTabsClosable(True)
        assert min(close_button(tabs.tabBar(), 1).size().toTuple()) >= SIDE
        custom = QToolButton(tabs.tabBar())
        custom.setFixedSize(72, 28)
        tabs.tabBar().setTabButton(0, QTabBar.RightSide, custom)
        for name in ("compact", "touch", "standard"):
            density.apply(name)
            QTest.qWait(30)
            assert custom.size().toTuple() == (72, 28)
            if name == "touch":
                assert min(button.size().toTuple()) >= SIDE
            else:
                assert button.size() == button.sizeHint()
        return probe.starts
    finally:
        dispose(root)


def main():
    app = QApplication.instance() or QApplication([])
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks():
        for mode in ("light", "dark"):
            theme.set_mode(mode)
            counts = check_buttons(), check_navigation(), check_tabs()
            print(f"[通过] {mode} 按钮、导航与表格、标签页的 Qt 合成触摸次数 {counts}")


if __name__ == "__main__":
    main()
