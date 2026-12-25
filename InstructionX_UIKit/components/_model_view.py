# -*- coding: utf-8 -*-
"""共享表格的行高、键盘导航和模型切换期间的选区管理。"""

from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import (
    QItemSelectionModel, QModelIndex, QPersistentModelIndex, Qt, QTimer, Slot,
)
from PySide6.QtGui import QAccessible, QAccessibleEvent
from PySide6.QtWidgets import (
    QAbstractItemDelegate, QAbstractItemView, QApplication, QHeaderView, QWidget,
)
from shiboken6 import isValid


MIN_ROW_HEIGHT = 16


def configure_fixed_rows(header: QHeaderView, height: int) -> None:
    """锁定组件自有表格的行高，避免平台字体推导的默认下限覆盖紧凑档。"""
    header.setVisible(False)
    header.setSectionResizeMode(QHeaderView.Fixed)
    header.setMinimumSectionSize(MIN_ROW_HEIGHT)
    header.setDefaultSectionSize(height)


class _CellFocusTimer(QTimer):
    """等待 Qt 完成整表的焦点通知，再报告本次键盘进入的单元格。"""

    def __init__(self, view):
        super().__init__(view)
        self.setSingleShot(True)
        self.timeout.connect(self._notify)

    def schedule(self, index):
        self._index = QPersistentModelIndex(index)
        self.start(0)

    @Slot()
    def _notify(self):
        view = self.parent()
        index, self._index = self._index, QPersistentModelIndex()
        if (not QAccessible.isActive() or not view.hasFocus() or not view.isVisible()
                or not index.isValid() or index != view.currentIndex()):
            return
        table = QAccessible.queryAccessibleInterface(view)
        cell = table.focusChild() if table and table.isValid() else None
        if (cell and cell.isValid() and cell.role() == QAccessible.Cell
                and cell.state().focused):
            QAccessible.updateAccessibility(QAccessibleEvent(cell, QAccessible.Focus))


def notify_table_entry(view, reason) -> None:
    """Tab 进入时整表通知可能覆盖首格的焦点，格间移动仍由 Qt 原生处理。"""
    if reason not in (Qt.TabFocusReason, Qt.BacktabFocusReason) or not QAccessible.isActive():
        return
    index = view.currentIndex()
    if index.isValid():
        if not hasattr(view, "_cell_focus_timer"):
            view._cell_focus_timer = _CellFocusTimer(view)
        view._cell_focus_timer.schedule(index)


def table_cursor_target(view, action, target: QModelIndex) -> QModelIndex:
    """Tab 在表格内逐格移动，越过首末格时交回窗口焦点链。"""
    if action not in (QAbstractItemView.MoveNext, QAbstractItemView.MovePrevious):
        return target
    current = view.currentIndex()
    if not current.isValid() or not target.isValid():
        return target

    # 让 Qt 先处理隐藏、禁用和跨格。只比较可视顺序，不扫描整个模型。
    def position(index):
        return (view.verticalHeader().visualIndex(index.row()),
                view.horizontalHeader().visualIndex(index.column()))

    before, after = position(current), position(target)
    forward = action == QAbstractItemView.MoveNext
    if (forward and after <= before) or (not forward and after >= before):
        return QModelIndex()
    return target


def close_table_editor(view, editor, hint, close) -> None:
    """委托给原生视图提交编辑，确认已经到达边界后转移焦点。"""
    # 委托编辑器用结束提示连续编辑，不经过视图的 Tab 键处理。
    forward = hint == QAbstractItemDelegate.EditNextItem
    advance = forward or hint == QAbstractItemDelegate.EditPreviousItem
    current = view.currentIndex() if advance else QModelIndex()
    close(editor, hint)
    if (current.isValid() and isValid(view) and view.hasFocus()
            and view.currentIndex() == current):
        QWidget.focusNextPrevChild(view, forward)


@contextmanager
def model_replacement(view: QAbstractItemView, *parts: QAbstractItemView):
    """回收本次自动创建的冗余选区和已脱离视图的默认选区。

    Qt 在 setModel 时为每个表头单独创建选区，再统一换成主视图的选区。
    旧选区可能已被其他视图借用，宿主设置或接管的选区也必须保留。
    """
    owners = (view, *parts)

    def selections():
        return {
            item
            for owner in owners
            for item in owner.findChildren(
                QItemSelectionModel, options=Qt.FindChildOption.FindDirectChildrenOnly,
            )
        }

    before = selections()
    previous = getattr(view, "_uik_default_selection", None)
    yield
    created = selections() - before
    active = {owner.selectionModel() for owner in owners}
    for item in created - active:
        item.deleteLater()
    current = view.selectionModel()
    if previous is not None and isValid(previous) and previous not in active:
        if previous.parent() is view and not any(
            isinstance(widget, QAbstractItemView) and widget.selectionModel() is previous
            for widget in QApplication.allWidgets()
        ):
            previous.deleteLater()
    view._uik_default_selection = (
        current if current in created or current is previous else None
    )
