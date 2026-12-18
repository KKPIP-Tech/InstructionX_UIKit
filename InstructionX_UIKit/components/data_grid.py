# -*- coding: utf-8 -*-
"""基于 Qt Model/View 的虚拟化数据表格。

``DataGrid`` 只负责视图行为和空态呈现，数据由调用方通过
``InstructionX_UIKit.data.DataModel`` 或其他 ``QAbstractItemModel`` 提供。
视口按可见区域绘制，不为每个单元格创建 QWidget，适合后续扩展高密度数据
场景。组件不包含演示数据、业务筛选和排序规则。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
import io

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QLabel,
    QTableView,
)

from InstructionX_UIKit.theme import ThemeManager, T, set_font, set_property
from ._model_view import model_replacement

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
        accessible_name: 无障碍名称，默认为“数据表格”，传入 None 可由宿主自行设置。

    ``DataGrid`` 不复制或解释模型数据。调用方可以使用 ``set_model`` 或
    Qt 原生的 ``setModel`` 更换模型，组件会自动更新空态监听和生命周期。
    """

    def __init__(
        self,
        model: QAbstractItemModel | None = None,
        row_height: int = _ROW_HEIGHT,
        empty_text: str = "暂无数据",
        parent=None,
        *,
        accessible_name: str | None = "数据表格",
    ) -> None:
        super().__init__(parent)
        if accessible_name is not None:
            self.setAccessibleName(str(accessible_name))
        self._row_height = max(16, int(row_height))
        self._empty_text = str(empty_text)
        self._model_signals = []
        self._model_refresh = QTimer(self)
        self._model_refresh.setSingleShot(True)
        self._model_refresh.timeout.connect(self._on_model_changed)
        self._frozen_columns: tuple[int, ...] = ()
        self._frozen_hidden_state: dict[int, bool] = {}
        self._frozen_widths: dict[int, int] = {}
        self._updating_frozen_geometry = False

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
        horizontal.setSectionsMovable(True)
        horizontal.setStretchLastSection(True)
        horizontal.setSectionResizeMode(QHeaderView.Interactive)

        self._empty_label = QLabel(self.viewport())
        self._empty_label.setTextFormat(Qt.PlainText)
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)

        self._frozen_view = QTableView(self.viewport())
        self._frozen_view.setFocusPolicy(Qt.NoFocus)
        self._frozen_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._frozen_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._frozen_view.setShowGrid(False)
        self._frozen_view.setWordWrap(False)
        self._frozen_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._frozen_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._frozen_view.horizontalHeader().setVisible(False)
        self._frozen_view.verticalHeader().setVisible(False)
        self._frozen_view.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self._frozen_view.verticalHeader().setDefaultSectionSize(self._row_height)
        self._frozen_view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._frozen_view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._frozen_view.hide()
        self.verticalScrollBar().valueChanged.connect(
            self._frozen_view.verticalScrollBar().setValue
        )
        self.horizontalHeader().sectionResized.connect(self._update_frozen_geometry)

        if model is not None:
            self.setModel(model)
        else:
            self._update_empty_overlay()

    # ------------------------------------------------------------------ 模型
    def setModel(self, model: QAbstractItemModel | None) -> None:  # noqa: N802
        """设置模型并绑定行数变化监听。"""
        if model is not None and not isinstance(model, QAbstractItemModel):
            raise TypeError("DataGrid model 必须是 QAbstractItemModel")
        self._disconnect_model_signals()
        frozen = self._frozen_view
        with model_replacement(
            self, self.horizontalHeader(), self.verticalHeader(),
            frozen, frozen.horizontalHeader(), frozen.verticalHeader(),
        ):
            super().setModel(model)
            frozen.setModel(model)
            if model is not None and self.selectionModel() is not None:
                frozen.setSelectionModel(self.selectionModel())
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
        self._apply_frozen_columns()
        self._update_empty_overlay()

    def set_model(self, model: QAbstractItemModel | None) -> None:
        """使用 snake_case 别名设置模型。"""
        self.setModel(model)

    def set_sorting_enabled(self, enabled: bool) -> None:
        """启用或关闭表头排序，具体排序由模型的 ``sort`` 实现决定。"""
        self.setSortingEnabled(bool(enabled))

    def copy_selection(self) -> str:
        """复制当前选区为制表符分隔文本并返回复制内容。"""
        model = self.model()
        indexes = self.selectedIndexes()
        if model is None or not indexes:
            return ""

        cells: dict[int, dict[int, str]] = {}
        columns = []
        for index in indexes:
            if not index.isValid():
                continue
            value = model.data(index, Qt.DisplayRole)
            cells.setdefault(index.row(), {})[index.column()] = (
                "" if value is None else str(value)
            )
            columns.append(index.column())
        if not cells or not columns:
            return ""

        first_column = min(columns)
        last_column = max(columns)
        text = "\n".join(
            "\t".join(
                cells[row].get(column, "")
                for column in range(first_column, last_column + 1)
            )
            for row in sorted(cells)
        )
        QApplication.clipboard().setText(text)
        return text

    def export_selection(self, delimiter: str = "\t", include_headers: bool = False) -> str:
        """返回当前选区的分隔文本快照。

        组件只生成宿主可保存或传输的文本，不创建文件、不访问网络。默认使用
        制表符以保持与复制语义一致，也可传入逗号生成 CSV 文本。
        """
        if not isinstance(delimiter, str) or len(delimiter) != 1:
            raise ValueError("delimiter 必须是单个字符")
        model = self.model()
        indexes = self.selectedIndexes()
        if model is None or not indexes:
            return ""
        rows = {index.row() for index in indexes if index.isValid()}
        columns = {index.column() for index in indexes if index.isValid()}
        if not rows or not columns:
            return ""
        first_column, last_column = min(columns), max(columns)
        cells = {
            (index.row(), index.column()): "" if model.data(index, Qt.DisplayRole) is None
            else str(model.data(index, Qt.DisplayRole))
            for index in indexes if index.isValid()
        }
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter=delimiter, lineterminator="\n")
        if include_headers:
            writer.writerow([
                str(model.headerData(column, Qt.Horizontal, Qt.DisplayRole) or "")
                for column in range(first_column, last_column + 1)
            ])
        for row in sorted(rows):
            writer.writerow([
                cells.get((row, column), "")
                for column in range(first_column, last_column + 1)
            ])
        return output.getvalue().rstrip("\n")

    def paste_clipboard(self) -> bool:
        """从剪贴板粘贴制表符文本到当前可编辑单元格。"""
        model = self.model()
        if model is None:
            return False
        start = self.currentIndex()
        if not start.isValid():
            indexes = self.selectedIndexes()
            start = indexes[0] if indexes else QModelIndex()
        if not start.isValid():
            return False

        text = QApplication.clipboard().text()
        if not text:
            return False
        rows = [line.split("\t") for line in text.splitlines()]
        changed = False
        for row_offset, values in enumerate(rows):
            for column_offset, value in enumerate(values):
                index = model.index(
                    start.row() + row_offset,
                    start.column() + column_offset,
                )
                if not index.isValid() or not (
                    model.flags(index) & Qt.ItemIsEditable
                ):
                    continue
                changed = model.setData(index, value, Qt.EditRole) or changed
        return changed

    def set_frozen_columns(self, columns: Sequence[int] | None) -> tuple[str, ...]:
        """设置固定在左侧的列并返回无法应用的条目诊断。"""
        if columns is None:
            normalized_values = ()
        elif isinstance(columns, (str, bytes, bytearray)):
            return ("固定列必须是数组",)
        else:
            try:
                normalized_values = tuple(columns)
            except TypeError:
                return ("固定列必须是数组",)

        model = self.model()
        count = model.columnCount(QModelIndex()) if model is not None else 0
        normalized = []
        diagnostics = []
        for position, raw in enumerate(normalized_values):
            try:
                logical = int(raw)
            except (TypeError, ValueError):
                diagnostics.append(f"固定列 {position} 不是有效索引")
                continue
            if logical < 0 or logical >= count:
                diagnostics.append(f"固定列 {position} 超出当前列范围")
                continue
            if logical not in normalized:
                normalized.append(logical)
        if normalized:
            prefix_length = 0
            while prefix_length in normalized:
                prefix_length += 1
            if tuple(normalized) != tuple(range(prefix_length)):
                diagnostics.append("固定列必须从第 0 列连续指定")
                normalized = normalized[:prefix_length]
        self._frozen_columns = tuple(normalized)
        self._apply_frozen_columns()
        return tuple(diagnostics)

    def frozen_columns(self) -> tuple[int, ...]:
        """返回当前固定列的逻辑索引。"""
        return self._frozen_columns

    def column_state(self) -> list[dict[str, int | bool]]:
        """返回列顺序、宽度和显隐状态的 JSON 友好快照。"""
        header = self.horizontalHeader()
        state = []
        for visual in range(header.count()):
            logical = header.logicalIndex(visual)
            if logical < 0:
                continue
            state.append(
                {
                    "logical": logical,
                    "visual": visual,
                    "width": header.sectionSize(logical),
                    "hidden": header.isSectionHidden(logical),
                }
            )
        return state

    def restore_column_state(
        self,
        state: Sequence[Mapping[str, object]],
    ) -> tuple[str, ...]:
        """恢复列状态并返回无法应用的条目诊断。"""
        if isinstance(state, (str, bytes, bytearray)) or not isinstance(state, Sequence):
            return ("列状态必须是数组",)

        header = self.horizontalHeader()
        count = header.count()
        entries = []
        diagnostics = []
        seen = set()
        for position, raw in enumerate(state):
            if not isinstance(raw, Mapping):
                diagnostics.append(f"列状态 {position} 不是对象")
                continue
            try:
                logical = int(raw["logical"])
                visual = int(raw["visual"])
                width = max(1, int(raw["width"]))
            except (KeyError, TypeError, ValueError):
                diagnostics.append(f"列状态 {position} 缺少有效索引或宽度")
                continue
            if logical < 0 or logical >= count or visual < 0 or visual >= count:
                diagnostics.append(f"列状态 {position} 超出当前列范围")
                continue
            if logical in seen:
                diagnostics.append(f"列状态 {position} 重复列索引")
                continue
            seen.add(logical)
            entries.append((visual, logical, width, bool(raw.get("hidden", False))))

        for target, (_, logical, _, _) in enumerate(sorted(entries)):
            current = header.visualIndex(logical)
            if current >= 0 and current != target:
                header.moveSection(current, target)
        for _, logical, width, hidden in entries:
            header.resizeSection(logical, width)
            header.setSectionHidden(logical, hidden)
        self._apply_frozen_columns()
        return tuple(diagnostics)

    def _disconnect_model_signals(self) -> None:
        self._model_refresh.stop()
        for connection in self._model_signals:
            self.disconnect(connection)
        self._model_signals.clear()

    def _on_model_destroyed(self) -> None:
        # 等待 Qt 先清空内部模型指针，不在析构回调中访问模型。
        self._model_signals.clear()
        self._model_refresh.start(0)

    def _on_model_changed(self, *_args) -> None:
        self._apply_frozen_columns()
        self._update_empty_overlay()

    def _apply_frozen_columns(self) -> None:
        """同步固定列副本、主视口边距和列显隐。"""
        header = self.horizontalHeader()
        model = self.model()
        count = model.columnCount(QModelIndex()) if model is not None else 0
        current = tuple(column for column in self._frozen_columns if column < count)
        self._frozen_columns = current

        for column, hidden in tuple(self._frozen_hidden_state.items()):
            if column < header.count() and column not in current:
                header.setSectionHidden(column, hidden)
                self._frozen_hidden_state.pop(column, None)
                self._frozen_widths.pop(column, None)

        for column in current:
            if column not in self._frozen_hidden_state:
                self._frozen_hidden_state[column] = header.isSectionHidden(column)
            if column not in self._frozen_widths:
                self._frozen_widths[column] = max(1, header.sectionSize(column))
            header.setSectionHidden(column, True)

        if model is None or not current:
            self.setViewportMargins(0, 0, 0, 0)
            self._frozen_view.hide()
            return

        for column in range(count):
            self._frozen_view.setColumnHidden(column, column not in current)
        for column in current:
            self._frozen_view.setColumnWidth(column, self._frozen_widths[column])
        self._frozen_view.show()
        self._update_frozen_geometry()

    def _update_frozen_geometry(self, *_args) -> None:
        if (
            self._updating_frozen_geometry
            or not self._frozen_columns
            or self.model() is None
        ):
            return
        self._updating_frozen_geometry = True
        width = sum(
            self._frozen_widths.get(column, 1)
            for column in self._frozen_columns
        )
        self.setViewportMargins(width, 0, 0, 0)
        self._frozen_view.setGeometry(0, 0, width, self.viewport().height())
        for column in self._frozen_columns:
            self._frozen_view.setColumnWidth(column, self._frozen_widths.get(column, 1))
        self._frozen_view.raise_()
        self._updating_frozen_geometry = False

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
        self._frozen_view.verticalHeader().setDefaultSectionSize(self._row_height)
        self.viewport().update()

    def row_height(self) -> int:
        """返回当前数据行高。"""
        return self._row_height

    # --------------------------------------------------------------- 生命周期
    def eventFilter(self, watched, event) -> bool:
        if watched is self.viewport() and event.type() == QEvent.Resize:
            self._update_empty_overlay()
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_C and event.modifiers() & (
            Qt.ControlModifier | Qt.MetaModifier
        ):
            self.copy_selection()
            event.accept()
            return
        if event.key() == Qt.Key_V and event.modifiers() & (
            Qt.ControlModifier | Qt.MetaModifier
        ):
            self.paste_clipboard()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_frozen_geometry()
        self._update_empty_overlay()
