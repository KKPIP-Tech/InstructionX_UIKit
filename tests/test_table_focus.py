# -*- coding: utf-8 -*-
"""表格焦点能在首末格离开，也能经单元格编辑器正常提交。"""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QLineEdit, QPushButton, QTableView,
    QTableWidget, QVBoxLayout, QWidget,
)

from InstructionX_UIKit import DataColumn, DataModel, ThemeManager
from InstructionX_UIKit.components import DataGrid, PropertyGrid, Table
from tests.perf.qt_window_check import checked_callbacks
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


def check_editor(view, before, after, row, column, reverse=False):
    changed = []
    model = view.model()
    connection = model.dataChanged.connect(lambda *_: changed.append(True))
    try:
        view.setFocus()
        index = model.index(row, column)
        view.setCurrentIndex(index)
        key(Qt.Key_F2)
        editor = QApplication.focusWidget()
        assert isinstance(editor, QLineEdit), editor
        editor.selectAll()
        QTest.keyClicks(editor, "123")
        key(Qt.Key_Backtab if reverse else Qt.Key_Tab, Qt.ShiftModifier if reverse else Qt.NoModifier)
        assert (before if reverse else after).hasFocus()
        assert str(index.data(Qt.EditRole)) == "123"
        assert changed == [True], changed
    finally:
        model.disconnect(connection)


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
            key(Qt.Key_F2)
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
        for theme in ("light", "dark"):
            ThemeManager.instance().set_mode(theme)
            for cls in (Table, DataGrid, PropertyGrid):
                exercise(cls)
