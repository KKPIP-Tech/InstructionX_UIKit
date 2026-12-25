# -*- coding: utf-8 -*-
"""首次展开下拉框时核对各行边界、鼠标命中、滚动和候选列表。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMenu, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit import DensityManager
from InstructionX_UIKit.components import AutoComplete, ComboBox, DropdownButton
from InstructionX_UIKit.tokens import DENSITY_PROFILES
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene


def check_font(widget):
    font = widget.font()
    original = QApplication.font()
    assert font.families() == original.families(), (type(widget).__name__, font.families())
    assert font.hintingPreference() == original.hintingPreference()
    assert font.styleStrategy() == original.styleStrategy()


def check_rows(view):
    wait_for_scene(lambda: view.isVisible() and view.viewport().height() > 0, "候选列表显示")
    QApplication.processEvents()
    check_font(view)
    model = view.model()
    indexes = [model.index(row, 0) for row in range(model.rowCount())]
    rects = [view.visualRect(index) for index in indexes]
    assert len(rects) > 1
    for previous, current in zip(rects, rects[1:]):
        assert current.top() > previous.bottom(), (previous, current)
    for index, rect in zip(indexes, rects):
        assert rect.height() >= view.fontMetrics().height()
        for y in (rect.top() + 1, rect.center().y(), rect.bottom() - 1):
            pos = QPoint(rect.center().x(), y)
            if view.viewport().rect().contains(pos):
                assert view.indexAt(pos) == index, (index.row(), pos, view.indexAt(pos).row())
    return rects


def check_combo(combo):
    # 点击箭头之前不能提前 doItemsLayout 或切换主题，否则会掩盖首开行距错误。
    QTest.mouseClick(combo, Qt.LeftButton, Qt.NoModifier, QPoint(combo.width() - 12, combo.height() // 2))
    view = combo.view()
    rows = check_rows(view)
    if len(rows) > combo.maxVisibleItems():
        assert rows[combo.maxVisibleItems()].top() >= view.viewport().height()
        view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())
        QApplication.processEvents()
        rows = check_rows(view)
    assert view.viewport().rect().contains(rows[-1].center())
    # 真实用户会从箭头移到目标行。把移动事件也交给视口，Qt 就能区分
    # 展开手势的释放与新的选择，无需等待平台各异的双击保护定时器。
    viewport = view.viewport()
    pos = rows[-1].center()
    event = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(viewport.mapToGlobal(pos)),
                        Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(viewport, event)
    QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, pos)
    wait_for_scene(lambda: not view.isVisible(), "点击末项后关闭列表")
    assert combo.currentIndex() == combo.count() - 1, combo.currentIndex()
    combo.showPopup()
    rects = check_rows(view)
    assert view.viewport().rect().contains(rects[-1].center())
    combo.hidePopup()


def check_suggestions(field):
    completer = field.completer()
    completer.setCompletionPrefix("模式")
    completer.complete()
    popup = completer.popup()
    try:
        check_rows(popup)
    finally:
        popup.hide()


def check_density(host, combo, button):
    manager = DensityManager(host)
    menu = button.menu()
    for name in (None, "compact", "standard", "touch", "compact"):
        if name:
            manager.apply(name)
        height = DENSITY_PROFILES[name or "standard"].row_height
        menu.popup(button.mapToGlobal(QPoint(0, button.height())))
        try:
            wait_for_scene(menu.isVisible, "菜单显示")
            actions = menu.actions()
            rects = [menu.actionGeometry(action) for action in actions]
            for previous, current in zip(rects, rects[1:]):
                assert current.top() > previous.bottom(), (name, previous, current)
            for action, rect in zip(actions, rects):
                assert rect.height() == max(menu.fontMetrics().height(), height), (name, rect)
                assert menu.actionAt(rect.center()) is action
            assert actions[1].defaultWidget().height() == rects[1].height()
        finally:
            menu.hide()
        if name:
            combo.setCurrentIndex(0)
            combo.showPopup()
            try:
                rows = check_rows(combo.view())
                assert rows[0].height() == max(combo.view().fontMetrics().height(), height)
                assert rows[combo.maxVisibleItems()].top() >= combo.view().viewport().height()
            finally:
                combo.hidePopup()
    print("[通过] 默认与三档密度的菜单行高、危险操作、禁用操作及下拉列表命中区")


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    data = [f"模式 {n + 1}" for n in range(29)]
    with checked_callbacks():
        host = QWidget()
        host.setAttribute(Qt.WA_ShowWithoutActivating)
        layout = QVBoxLayout(host)
        small = ComboBox(data[:3], size="sm", parent=host)
        ordinary = ComboBox(parent=host)
        for text in data:
            ordinary.addItem(text)
        search = ComboBox(data, searchable=True, size="lg", parent=host)
        native = QComboBox(host)
        native.addItems(data)
        boxes = (small, ordinary, search, native)
        for combo in boxes:
            combo.setMaxVisibleItems(7)
            layout.addWidget(combo)
        menu = QMenu(host)
        menu.addAction("操作")
        completion = AutoComplete(data, parent=host)
        layout.addWidget(completion)
        button = DropdownButton("更多操作", host)
        button.add_item("open", "打开文件")
        button.add_item("remove", "移除文件", danger=True)
        button.add_item("disabled", "暂不可用", enabled=False)
        layout.addWidget(button)
        host.resize(360, 300)
        host.show()
        try:
            wait_for_scene(host.windowHandle().isExposed, "下拉框宿主显示")
            for mode in ("light", "dark", "light"):
                theme.set_mode(mode)
                menu.ensurePolished()
                check_font(menu)
                for combo in boxes:
                    combo.setCurrentIndex(0)
                    check_combo(combo)
                check_suggestions(search)
                check_suggestions(completion)
                ordinary.set_items(data[:4])
                check_combo(ordinary)
                ordinary.set_items(data)
                print(f"[通过] {mode} 首次弹出、命中边界、滚动至末项、重开、重置、搜索补全")
            check_density(host, ordinary, button)
        finally:
            host.close()
            delete(host)


if __name__ == "__main__":
    main()
