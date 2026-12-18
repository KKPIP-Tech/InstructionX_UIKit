# -*- coding: utf-8 -*-
"""管理 Qt 在模型切换期间为表格及其表头自动创建的临时选区。"""

from __future__ import annotations

from contextlib import contextmanager

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication
from shiboken6 import isValid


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
