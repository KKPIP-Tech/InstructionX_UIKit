# -*- coding: utf-8 -*-
"""共享表格的键盘导航和模型切换期间的选区管理。"""

from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import QItemSelectionModel, QModelIndex, Qt
from PySide6.QtWidgets import QAbstractItemDelegate, QAbstractItemView, QApplication, QWidget
from shiboken6 import isValid


class _TableNavigationMixin:
    """Tab 在表格内逐格移动，越过首末格时交回窗口焦点链。"""

    def moveCursor(self, action, modifiers) -> QModelIndex:  # noqa: N802
        target = super().moveCursor(action, modifiers)
        if action not in (QAbstractItemView.MoveNext, QAbstractItemView.MovePrevious):
            return target
        current = self.currentIndex()
        if not current.isValid() or not target.isValid():
            return target

        # 让 Qt 先处理隐藏、禁用和跨格。只比较可视顺序，不扫描整个模型。
        def position(index):
            return (self.verticalHeader().visualIndex(index.row()),
                    self.horizontalHeader().visualIndex(index.column()))

        before, after = position(current), position(target)
        forward = action == QAbstractItemView.MoveNext
        if (forward and after <= before) or (not forward and after >= before):
            return QModelIndex()
        return target

    def closeEditor(self, editor, hint) -> None:  # noqa: N802
        # 委托编辑器用结束提示连续编辑，不经过视图的 Tab 键处理。
        forward = hint == QAbstractItemDelegate.EditNextItem
        advance = forward or hint == QAbstractItemDelegate.EditPreviousItem
        current = self.currentIndex() if advance else QModelIndex()
        super().closeEditor(editor, hint)
        if (current.isValid() and isValid(self) and self.hasFocus()
                and self.currentIndex() == current):
            QWidget.focusNextPrevChild(self, forward)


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
