# -*- coding: utf-8 -*-
"""基于 Qt Model/View 的层级数据表格。

``TreeTable`` 只提供 QTreeView 视图、统一行高和空态占位。层级模型、列定义、
排序和业务数据均由调用方通过 Qt ``QAbstractItemModel`` 提供。
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, Qt, QSize, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QStyledItemDelegate,
    QTreeView,
)

from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property
from ..i18n import default_text, resolve, text_value, tr, watch
from ._model_view import model_replacement

__all__ = ["TreeTable"]

_ROW_HEIGHT = 28
_COMPACT_ROW_HEIGHT = 22


class _TreeTableDelegate(QStyledItemDelegate):
    """把可见树行统一到当前密度高度。"""

    def __init__(self, row_height: int = _ROW_HEIGHT, parent=None) -> None:
        super().__init__(parent)
        self._row_height = int(row_height)

    def sizeHint(self, option, index):  # noqa: N802
        size = super().sizeHint(option, index)
        return QSize(max(size.width(), option.rect.width()), self._row_height)

    def set_row_height(self, row_height: int) -> None:
        self._row_height = int(row_height)


class TreeTable(QTreeView):
    """高密度 Model/View 层级表格。"""

    def __init__(
        self,
        model: QAbstractItemModel | None = None,
        row_height: int = _ROW_HEIGHT,
        empty_text: str = default_text("tree_table.empty"),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._row_height = max(16, int(row_height))
        self._empty_text = text_value(empty_text)
        self._model_signals = []
        self._model_refresh = QTimer(self)
        self._model_refresh.setSingleShot(True)
        self._model_refresh.timeout.connect(self._update_empty_overlay)

        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setUniformRowHeights(True)
        self.setHeaderHidden(False)
        self.setAnimated(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        self._delegate = _TreeTableDelegate(self._row_height, self)
        self.setItemDelegate(self._delegate)
        header = self.header()
        header.setHighlightSections(False)
        header.setSectionsMovable(True)
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.Interactive)

        self._empty_label = QLabel(self.viewport())
        self._empty_label.setTextFormat(Qt.PlainText)
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        watch(self, "_update_empty_overlay")
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)
        if model is not None:
            self.setModel(model)
        else:
            self._update_empty_overlay()

    def setModel(self, model: QAbstractItemModel | None) -> None:  # noqa: N802
        """设置层级模型并绑定空态监听。"""
        if model is not None and not isinstance(model, QAbstractItemModel):
            raise TypeError("TreeTable model 必须是 QAbstractItemModel")
        self._disconnect_model_signals()
        with model_replacement(self, self.header()):
            super().setModel(model)
        if model is not None:
            for signal in (
                model.rowsInserted,
                model.rowsRemoved,
                model.modelReset,
                model.layoutChanged,
                model.columnsInserted,
                model.columnsRemoved,
            ):
                self._model_signals.append(signal.connect(self._on_model_changed))
            self._model_signals.append(model.destroyed.connect(self._on_model_destroyed))
        self._update_empty_overlay()

    def set_model(self, model: QAbstractItemModel | None) -> None:
        """使用 snake_case 别名设置层级模型。"""
        self.setModel(model)

    def set_sorting_enabled(self, enabled: bool) -> None:
        """启用或关闭表头排序，具体排序由模型的 ``sort`` 实现决定。"""
        self.setSortingEnabled(bool(enabled))

    def set_root_decoration_visible(self, visible: bool) -> None:
        """设置根节点展开标记是否显示。"""
        self.setRootIsDecorated(bool(visible))

    @staticmethod
    def _node_key(index: QModelIndex, role: int | None) -> str | int:
        key = index.row() if role is None else index.data(role)
        if type(key) not in (str, int) or key == "":
            raise ValueError("展开标识必须是非空字符串或整数")
        return key

    def expansion_state(self, *, role: int | None = None) -> list[list[str | int]]:
        """保存当前根下可见的展开路径。指定角色时按同级唯一标识保存。"""
        model = self.model()
        if model is None:
            return []
        result = []
        pending = [(self.rootIndex(), [])]
        while pending:
            parent, prefix = pending.pop()
            children = []
            for row in range(model.rowCount(parent)):
                index = model.index(row, 0, parent)
                if index.isValid() and self.isExpanded(index):
                    path = [*prefix, self._node_key(index, role)]
                    result.append(path)
                    children.append((index, path))
            pending.extend(reversed(children))
        return result

    def restore_expansion_state(
        self, paths: Sequence[Sequence[str | int]], *, role: int | None = None,
    ) -> tuple[str, ...]:
        """还原展开路径并报告丢失、重复或非法标识，不主动遍历未加载分支。"""
        if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes, bytearray)):
            return (tr(self, "tree_table.paths"),)
        model = self.model()
        if model is None:
            return (tr(self, "tree_table.model"),) if paths else ()
        diagnostics = []
        accepted = []
        for position, path in enumerate(paths):
            if (not isinstance(path, Sequence) or isinstance(path, (str, bytes, bytearray))
                    or not path or any(type(key) not in (str, int) or key == ""
                                       for key in path)):
                diagnostics.append(tr(self, "tree_table.path_format", position=position))
            else:
                accepted.append((position, path))
        if not accepted and paths:
            return tuple(diagnostics)
        self.collapseAll()
        # 同级索引只扫描一次，避免恢复大量同级展开项时反复查找。
        siblings = {}
        for position, path in accepted:
            parent = self.rootIndex()
            for key in path:
                if role is None:
                    index = (model.index(key, 0, parent)
                             if type(key) is int and 0 <= key < model.rowCount(parent)
                             else QModelIndex())
                else:
                    if parent not in siblings:
                        keys = {}
                        for row in range(model.rowCount(parent)):
                            child = model.index(row, 0, parent)
                            try:
                                child_key = self._node_key(child, role)
                            except ValueError:
                                continue
                            keys[child_key] = QModelIndex() if child_key in keys else child
                        siblings[parent] = keys
                    index = siblings[parent].get(key, QModelIndex())
                if not index.isValid():
                    diagnostics.append(tr(self, "tree_table.path_missing", position=position))
                    break
                self.expand(index)
                parent = index
        return tuple(diagnostics)

    def set_empty_text(self, text: str) -> None:
        """设置无模型或无根节点时的占位文案。"""
        self._empty_text = str(text)
        self._update_empty_overlay()

    def empty_text(self) -> str:
        """返回当前空态文案。"""
        return resolve(self, self._empty_text)

    def set_compact(self, compact: bool) -> None:
        """在紧凑 22px 与常规 28px 行高之间切换。"""
        self.set_row_height(_COMPACT_ROW_HEIGHT if compact else _ROW_HEIGHT)

    def set_row_height(self, height: int) -> None:
        """设置统一树行高度，最小值为 16px。"""
        self._row_height = max(16, int(height))
        self._delegate.set_row_height(self._row_height)
        self.doItemsLayout()
        self.viewport().update()

    def row_height(self) -> int:
        """返回当前树行高度。"""
        return self._row_height

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.viewport() and event.type() == QEvent.Resize:
            self._update_empty_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_empty_overlay()

    def _disconnect_model_signals(self) -> None:
        self._model_refresh.stop()
        for connection in self._model_signals:
            self.disconnect(connection)
        self._model_signals.clear()

    def _on_model_destroyed(self) -> None:
        self._model_signals.clear()
        self._model_refresh.start(0)

    def _on_model_changed(self, *_args) -> None:
        self._update_empty_overlay()

    def _update_empty_overlay(self) -> None:
        viewport = self.viewport()
        self._empty_label.setGeometry(viewport.rect())
        available = max(0, viewport.width() - T("space.6"))
        self._empty_label.setText(
            self._empty_label.fontMetrics().elidedText(
                self.empty_text(), Qt.ElideRight, available
            )
        )
        model = self.model()
        empty = model is None or model.rowCount(QModelIndex()) == 0
        self._empty_label.setVisible(empty)
        self._empty_label.raise_()
