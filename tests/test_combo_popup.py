# -*- coding: utf-8 -*-
"""首次展开下拉框时核对各行边界、鼠标命中、滚动和候选列表。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMenu, QVBoxLayout, QWidget
from shiboken6 import delete

from InstructionX_UIKit.components import AutoComplete, ComboBox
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
    # Qt 会忽略紧随弹出手势的释放事件。几何断言在等待前已经完成。
    QTest.qWait(QApplication.doubleClickInterval() + 30)
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, rows[-1].center())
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
        host.resize(360, 220)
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
        finally:
            host.close()
            delete(host)


if __name__ == "__main__":
    main()
