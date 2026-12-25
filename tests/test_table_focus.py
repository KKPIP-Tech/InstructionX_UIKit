# -*- coding: utf-8 -*-
"""表格焦点能在首末格离开，也能经单元格编辑器正常提交。"""

from __future__ import annotations

import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QLineEdit, QPushButton, QTableView,
    QTableWidget, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import DataColumn, DataModel, ThemeManager
from InstructionX_UIKit.components import DataGrid, PropertyGrid, Table
from InstructionX_UIKit.components import _model_view
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose


def key(code=Qt.Key_Tab, modifier=Qt.NoModifier):
    widget = QApplication.focusWidget()
    assert widget is not None
    QTest.keyClick(widget, code, modifier)
    QApplication.processEvents()


def check_chain(view, before, after, positions):
    before.setFocus()
    for expected in positions:
        key()
        index = view.currentIndex()
        assert view.hasFocus() and (index.row(), index.column()) == expected, (expected, index)
    key()
    assert after.hasFocus(), QApplication.focusWidget()
    for expected in reversed(positions):
        key(Qt.Key_Tab, Qt.ShiftModifier)
        index = view.currentIndex()
        assert view.hasFocus() and (index.row(), index.column()) == expected, (expected, index)
    key(Qt.Key_Tab, Qt.ShiftModifier)
    assert before.hasFocus(), QApplication.focusWidget()


def start_edit(view):
    """通过 QAbstractItemView 对应平台的 EditKeyPressed 路径进入编辑。"""
    assert view.hasFocus() and view.currentIndex().isValid()
    key(Qt.Key_Return if sys.platform == "darwin" else Qt.Key_F2)
    wait_for_scene(lambda: view.state() == QAbstractItemView.EditingState,
                   f"{type(view).__name__} 响应键盘编辑")
    editor = QApplication.focusWidget()
    assert isinstance(editor, QLineEdit) and view.isAncestorOf(editor), type(editor)
    return editor


def check_editor(view, before, after, row, column, reverse=False):
    changed = []
    model = view.model()
    connection = model.dataChanged.connect(lambda *_: changed.append(True))
    try:
        view.setFocus()
        index = model.index(row, column)
        view.setCurrentIndex(index)
        editor = start_edit(view)
        editor.selectAll()
        QTest.keyClicks(editor, "123")
        key(Qt.Key_Backtab if reverse else Qt.Key_Tab, Qt.ShiftModifier if reverse else Qt.NoModifier)
        assert (before if reverse else after).hasFocus()
        assert str(index.data(Qt.EditRole)) == "123"
        assert changed == [True], changed
    finally:
        model.disconnect(connection)


def check_cell_notifications():
    """首格通知必须绑定真实焦点和原索引，离开、换模、销毁后不可补报。"""
    root = QWidget()
    layout = QVBoxLayout(root)
    before = QPushButton("进入前", root)
    model = DataModel([DataColumn("n", "名称"), DataColumn("u", "单位")],
                      [["电压", "伏特"]], parent=root)
    grid = DataGrid(model=model, parent=root)
    table = Table(sortable=False, parent=root)
    table.set_data(["名称"], [["电压"]])
    prop = PropertyGrid({"名称": "电压"}, parent=root)
    for item in (before, grid, table, prop):
        layout.addWidget(item)
    root.show()
    QTest.qWait(40)
    events = []

    def record(event):
        cell = event.accessibleInterface()
        assert event.type() == QAccessible.Focus and cell.role() == QAccessible.Cell
        assert cell.state().focused
        events.append(cell.text(QAccessible.Name))

    def enter(view, reason=Qt.TabFocusReason):
        before.setFocus()
        view.setFocus(reason)
        assert view.hasFocus()

    with patch.object(_model_view, "QAccessible", wraps=QAccessible) as api:
        api.isActive.return_value = True
        api.Cell = QAccessible.Cell
        api.Focus = QAccessible.Focus
        api.updateAccessibility.side_effect = record
        try:
            for view in (grid, table, prop):
                enter(view)
                QApplication.processEvents()
            assert events == ["电压", "电压", "名称"], events
            events.clear()
            enter(grid, Qt.BacktabFocusReason)
            QApplication.processEvents()
            assert events == ["电压"]
            events.clear()
            enter(grid)
            before.setFocus()
            QApplication.processEvents()
            enter(grid)
            grid.setCurrentIndex(model.index(0, 1))
            QApplication.processEvents()
            enter(grid)
            grid.setModel(None)
            QApplication.processEvents()
            enter(table, Qt.MouseFocusReason)
            QApplication.processEvents()
            enter(prop)
            assert prop._cell_focus_timer.isActive()
        finally:
            dispose(root)
        assert not events, events
    print("[通过] 进入表格后的焦点通知、移焦、换模与销毁保护")


def exercise(kind):
    assert kind.__bases__ == ((QTableWidget,) if kind is Table else (QTableView,))
    window = QWidget()
    layout = QVBoxLayout(window)
    before = QPushButton("之前", window)
    rows = [["电压", "伏特"], ["电流", "安培"]]
    if kind is Table:
        view = Table(sortable=False, parent=window)
        view.set_data(["名称", "单位"], rows)
    elif kind is PropertyGrid:
        view = PropertyGrid({"名称": "电压", "单位": "伏特"}, parent=window)
    else:
        model = DataModel([DataColumn("n", "名称", True), DataColumn("u", "单位", True)],
                          rows, parent=window)
        view = DataGrid(model=model, parent=window)
    after = QPushButton("之后", window)
    for widget in (before, view, after):
        layout.addWidget(widget)
    window.resize(480, 320)
    window.show()
    QTest.qWait(40)
    try:
        check_chain(view, before, after, [(0, 0), (0, 1), (1, 0), (1, 1)])
        view.setLayoutDirection(Qt.RightToLeft)
        view.horizontalHeader().moveSection(1, 0)
        view.setCurrentIndex(view.model().index(0, 1))
        check_chain(view, before, after, [(0, 1), (0, 0), (1, 1), (1, 0)])
        view.horizontalHeader().moveSection(1, 0)
        view.setLayoutDirection(Qt.LeftToRight)
        view.hideColumn(0)
        view.hideRow(1)
        view.setCurrentIndex(view.model().index(0, 1))
        check_chain(view, before, after, [(0, 1)])
        view.showRow(1)
        view.showColumn(0)
        view.setTabKeyNavigation(False)
        check_chain(view, before, after, [(0, 1)])
        view.setTabKeyNavigation(True)
        if kind is Table:
            assert view.editTriggers() == QAbstractItemView.NoEditTriggers
            view.setEditTriggers(QAbstractItemView.EditKeyPressed)
            check_editor(view, before, after, 0, 0, True)
        check_editor(view, before, after, 1, 1)
        if kind is DataGrid:
            check_editor(view, before, after, 0, 0, True)
            view.setFocus()
            view.setCurrentIndex(model.index(0, 0))
            start_edit(view)
            key()
            assert isinstance(QApplication.focusWidget(), QLineEdit)
            assert view.currentIndex() == model.index(0, 1)
            key(Qt.Key_Escape)
            assert view.hasFocus()
            view.set_frozen_columns([0])
            view.setCurrentIndex(model.index(0, 1))
            check_chain(view, before, after, [(0, 1), (1, 1)])
            view.setModel(None)
            before.setFocus()
            key()
            key()
            assert after.hasFocus()
        print(f"[通过] {kind.__name__} 的双向焦点、行列显示顺序及编辑边界")
    finally:
        dispose(window)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_cell_notifications()
        for theme in ("light", "dark"):
            ThemeManager.instance().set_mode(theme)
            for cls in (Table, DataGrid, PropertyGrid):
                exercise(cls)
