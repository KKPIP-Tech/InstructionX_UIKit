# -*- coding: utf-8 -*-
"""基于 Qt Model/View 的虚拟化数据表格。

``DataGrid`` 只负责视图行为和空态呈现，数据由调用方通过
``InstructionX_UIKit.data.DataModel`` 或其他 ``QAbstractItemModel`` 提供。
视口按可见区域绘制，不为每个单元格创建 QWidget，适合后续扩展高密度数据
场景。组件不包含演示数据、业务筛选和排序规则。
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableView,
)

from InstructionX_UIKit.theme import ThemeManager, T, set_font, set_property

__all__ = ["DataGrid"]

_ROW_HEIGHT = 28
_COMPACT_ROW_HEIGHT = 22


class DataGrid(QTableView):
    """高密度 Model/View 数据表格。

    参数:
        model: 可选的 Qt ``QAbstractItemModel``，数据由调用方提供。
        row_height: 初始数据行高，默认 28px。
        empty_text: 无模型或模型无数据时的占位文案。
        parent: 父控件。

    ``DataGrid`` 不复制或解释模型数据。调用方可以使用 ``set_model`` 或
    Qt 原生的 ``setModel`` 更换模型，组件会自动更新空态监听和生命周期。
    """

    def __init__(
        self,
        model: QAbstractItemModel | None = None,
        row_height: int = _ROW_HEIGHT,
        empty_text: str = "暂无数据",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._row_height = max(16, int(row_height))
        self._empty_text = str(empty_text)
        self._model_signals = []

        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        vertical = self.verticalHeader()
        vertical.setVisible(False)
        vertical.setSectionResizeMode(QHeaderView.Fixed)
        vertical.setDefaultSectionSize(self._row_height)

        horizontal = self.horizontalHeader()
        horizontal.setHighlightSections(False)
        horizontal.setStretchLastSection(True)
        horizontal.setSectionResizeMode(QHeaderView.Interactive)

        self._empty_label = QLabel(self.viewport())
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)

        if model is not None:
            self.setModel(model)
        else:
            self._update_empty_overlay()

    # ------------------------------------------------------------------ 模型
    def setModel(self, model: QAbstractItemModel | None) -> None:  # noqa: N802
        """设置模型并绑定行数变化监听。"""
        self._disconnect_model_signals()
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
                signal.connect(self._on_model_changed)
                self._model_signals.append(signal)
        self._update_empty_overlay()

    def set_model(self, model: QAbstractItemModel | None) -> None:
        """使用 snake_case 别名设置模型。"""
        self.setModel(model)

    def set_sorting_enabled(self, enabled: bool) -> None:
        """启用或关闭表头排序，具体排序由模型的 ``sort`` 实现决定。"""
        self.setSortingEnabled(bool(enabled))

    def _disconnect_model_signals(self) -> None:
        for signal in self._model_signals:
            try:
                signal.disconnect(self._on_model_changed)
            except (RuntimeError, TypeError):
                pass
        self._model_signals.clear()

    def _on_model_changed(self, *_args) -> None:
        self._update_empty_overlay()

    # ------------------------------------------------------------------ 空态
    def set_empty_text(self, text: str) -> None:
        """设置无数据时的占位文案。"""
        self._empty_text = str(text)
        self._update_empty_overlay()

    def empty_text(self) -> str:
        """返回当前空态文案。"""
        return self._empty_text

    def _update_empty_overlay(self) -> None:
        viewport = self.viewport()
        self._empty_label.setGeometry(viewport.rect())
        available = max(0, viewport.width() - T("space.6"))
        self._empty_label.setText(
            self._empty_label.fontMetrics().elidedText(
                self._empty_text, Qt.ElideRight, available
            )
        )
        model = self.model()
        empty = model is None or model.rowCount(QModelIndex()) == 0
        self._empty_label.setVisible(empty)
        self._empty_label.raise_()

    # ------------------------------------------------------------------ 密度
    def set_compact(self, compact: bool) -> None:
        """在紧凑 22px 与常规 28px 行高之间切换。"""
        self.set_row_height(
            _COMPACT_ROW_HEIGHT if compact else _ROW_HEIGHT
        )

    def set_row_height(self, height: int) -> None:
        """设置统一数据行高，最小值为 16px。"""
        self._row_height = max(16, int(height))
        self.verticalHeader().setDefaultSectionSize(self._row_height)
        self.viewport().update()

    def row_height(self) -> int:
        """返回当前数据行高。"""
        return self._row_height

    # --------------------------------------------------------------- 生命周期
    def eventFilter(self, watched, event) -> bool:
        if watched is self.viewport() and event.type() == QEvent.Resize:
            self._update_empty_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_empty_overlay()

    def closeEvent(self, event) -> None:
        self._disconnect_model_signals()
        super().closeEvent(event)
