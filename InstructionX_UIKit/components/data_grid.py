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

from PySide6.QtCore import (
    QAbstractItemModel, QEvent, QModelIndex, QPersistentModelIndex, Qt, QTimer, Signal,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QLabel,
    QTableView,
)

from InstructionX_UIKit.theme import ThemeManager, T, set_font, set_property
from ..i18n import bind_default, default_text, resolve, text_value, tr, watch
from ._model_view import (
    MIN_ROW_HEIGHT, close_table_editor, configure_fixed_rows, model_replacement,
    notify_table_entry, table_cursor_target,
)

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

    loading_changed = Signal(bool)

    def __init__(
        self,
        model: QAbstractItemModel | None = None,
        row_height: int = _ROW_HEIGHT,
        empty_text: str = default_text("data_grid.empty"),
        parent=None,
        *,
        accessible_name: str | None = default_text("data_grid.name"),
    ) -> None:
        super().__init__(parent)
        if accessible_name is not None:
            bind_default(self, text_value(accessible_name), "accessibleName")
        self._row_height = max(MIN_ROW_HEIGHT, int(row_height))
        self._empty_text = text_value(empty_text)
        self._loading = False
        self._loading_text = default_text("data_grid.loading")
        self._model_signals = []
        self._model_refresh = QTimer(self)
        self._model_refresh.setSingleShot(True)
        self._model_refresh.timeout.connect(self._on_model_changed)
        self._frozen_columns: tuple[int, ...] = ()
        self._frozen_hidden_state: dict[int, bool] = {}
        self._frozen_widths: dict[int, int] = {}
        self._vertical_state: tuple[bool, int, int] | None = None
        self._frozen_active = False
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
        configure_fixed_rows(vertical, self._row_height)

        horizontal = self.horizontalHeader()
        horizontal.setHighlightSections(False)
        horizontal.setSectionsMovable(True)
        horizontal.setStretchLastSection(True)
        horizontal.setSectionResizeMode(QHeaderView.Interactive)

        self._empty_label = QLabel(self)
        self._empty_label.setTextFormat(Qt.PlainText)
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        self._loading_label = QLabel(self)
        self._loading_label.setTextFormat(Qt.PlainText)
        self._loading_label.setAlignment(Qt.AlignCenter)
        self._loading_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._loading_label.setMargin(int(T("layout.inline.gap")))
        set_property(self._loading_label, "role", "card")
        set_font(self._loading_label, "sm", "semibold")
        self._loading_label.hide()
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)

        # 冻结区与主视口同级，避免 QAbstractScrollArea 滚动视口时带走冻结区。
        self._frozen_view = QTableView(self)
        self._frozen_view.setObjectName("uikFrozenColumns")
        self._frozen_view.setStyleSheet(
            "QTableView#uikFrozenColumns { border: none; border-radius: 0; }"
        )
        self._frozen_view.setAlternatingRowColors(True)
        self._frozen_view.setEditTriggers(self.editTriggers())
        self._frozen_view.setFocusPolicy(Qt.NoFocus)
        self._frozen_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._frozen_view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._frozen_view.setShowGrid(False)
        self._frozen_view.setWordWrap(False)
        self._frozen_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._frozen_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        frozen_header = self._frozen_view.horizontalHeader()
        frozen_header.setHighlightSections(False)
        frozen_header.setSectionsClickable(True)
        frozen_header.sectionResized.connect(self._on_frozen_resize)
        frozen_header.sectionClicked.connect(self._sort_frozen_column)
        configure_fixed_rows(self._frozen_view.verticalHeader(), self._row_height)
        self._frozen_view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._frozen_view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._frozen_view.hide()
        self.verticalScrollBar().valueChanged.connect(
            self._frozen_view.verticalScrollBar().setValue
        )
        self._frozen_view.verticalScrollBar().valueChanged.connect(
            self.verticalScrollBar().setValue
        )
        horizontal.sortIndicatorChanged.connect(self._sync_frozen_sort)
        vertical.sectionResized.connect(self._sync_frozen_row)
        watch(self, "_update_empty_overlay")

        if model is not None:
            self.setModel(model)
        else:
            self._update_empty_overlay()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        notify_table_entry(self, event.reason())

    def moveCursor(self, action, modifiers) -> QModelIndex:  # noqa: N802
        return table_cursor_target(self, action, super().moveCursor(action, modifiers))

    def closeEditor(self, editor, hint) -> None:  # noqa: N802
        close_table_editor(self, editor, hint, super().closeEditor)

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
        self._sync_frozen_sort()

    def _visible_columns(self) -> list[int]:
        """返回两个视口合起来的可见逻辑列，按实际展示顺序排列。"""
        header = self.horizontalHeader()
        columns = list(self._frozen_columns) if self._frozen_active else []
        for visual in range(header.count()):
            logical = header.logicalIndex(visual)
            if not header.isSectionHidden(logical):
                columns.append(logical)
        return columns

    def copy_selection(self) -> str:
        """复制可见选区为制表符分隔文本，保留单元格内换行和制表符。"""
        text = self.export_selection()
        if text:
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
        selection = self.selectionModel()
        if model is None or selection is None:
            return ""
        visible = self._visible_columns()
        positions = {column: offset for offset, column in enumerate(visible)}
        cells = {}
        rows = set()
        first, last = len(visible), -1
        for index in selection.selectedIndexes():
            column = index.column()
            if (not index.isValid() or column not in positions
                    or self.isRowHidden(index.row())):
                continue
            position = positions[column]
            first, last = min(first, position), max(last, position)
            rows.add(index.row())
            value = model.data(index, Qt.DisplayRole)
            cells[index.row(), column] = "" if value is None else str(value)
        if not cells:
            return ""
        columns = visible[first:last + 1]
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter=delimiter, lineterminator="\n")
        if include_headers:
            writer.writerow([
                str(model.headerData(column, Qt.Horizontal, Qt.DisplayRole) or "")
                for column in columns
            ])
        for row in sorted(rows):
            writer.writerow([
                cells.get((row, column), "")
                for column in columns
            ])
        return output.getvalue().rstrip("\n")

    def paste_clipboard(self) -> bool:
        """从剪贴板粘贴制表符文本到当前可编辑单元格。"""
        model = self.model()
        if model is None:
            return False
        start = self.currentIndex()
        if not start.isValid():
            indexes = self.selectionModel().selectedIndexes()
            start = indexes[0] if indexes else QModelIndex()
        if not start.isValid():
            return False

        text = QApplication.clipboard().text()
        if not text:
            return False
        columns = self._visible_columns()
        if start.column() not in columns:
            return False
        columns = columns[columns.index(start.column()):]
        # 先记录目标，避免修改排序或过滤字段时后续单元格写入其他记录。
        targets = []
        row = start.row()
        try:
            for values in csv.reader(io.StringIO(text, newline=""), delimiter="\t"):
                while row < model.rowCount() and self.isRowHidden(row):
                    row += 1
                if row >= model.rowCount():
                    break
                for column, value in zip(columns, values):
                    index = model.index(row, column)
                    if index.isValid() and model.flags(index) & Qt.ItemIsEditable:
                        targets.append((QPersistentModelIndex(index), value))
                row += 1
        except csv.Error:
            return False
        changed = False
        for target, value in targets:
            if target.isValid():
                changed = model.setData(QModelIndex(target), value, Qt.EditRole) or changed
        return changed

    def set_frozen_columns(self, columns: Sequence[int] | None) -> tuple[str, ...]:
        """设置固定在左侧的列并返回无法应用的条目诊断。"""
        if columns is None:
            normalized_values = ()
        elif isinstance(columns, (str, bytes, bytearray)):
            return (tr(self, "data_grid.frozen_array"),)
        else:
            try:
                normalized_values = tuple(columns)
            except TypeError:
                return (tr(self, "data_grid.frozen_array"),)

        model = self.model()
        count = model.columnCount(QModelIndex()) if model is not None else 0
        normalized = []
        diagnostics = []
        for position, raw in enumerate(normalized_values):
            try:
                logical = int(raw)
            except (TypeError, ValueError):
                diagnostics.append(tr(self, "data_grid.frozen_index", position=position))
                continue
            if logical < 0 or logical >= count:
                diagnostics.append(tr(self, "data_grid.frozen_range", position=position))
                continue
            if logical not in normalized:
                normalized.append(logical)
        for position, logical in enumerate(normalized):
            if position != logical:
                diagnostics.append(tr(self, "data_grid.frozen_sequence"))
                normalized = normalized[:position]
                break
        self._frozen_columns = tuple(normalized)
        self._apply_frozen_columns()
        self._update_empty_overlay()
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
                    "width": self._frozen_widths.get(logical, header.sectionSize(logical)),
                    "hidden": self._frozen_hidden_state.get(
                        logical, header.isSectionHidden(logical)
                    ),
                }
            )
        return state

    def restore_column_state(
        self,
        state: Sequence[Mapping[str, object]],
    ) -> tuple[str, ...]:
        """恢复列状态并返回无法应用的条目诊断。"""
        if isinstance(state, (str, bytes, bytearray)) or not isinstance(state, Sequence):
            return (tr(self, "data_grid.column_array"),)

        header = self.horizontalHeader()
        count = header.count()
        entries = []
        diagnostics = []
        seen = set()
        for position, raw in enumerate(state):
            if not isinstance(raw, Mapping):
                diagnostics.append(tr(self, "data_grid.column_object", position=position))
                continue
            try:
                logical = int(raw["logical"])
                visual = int(raw["visual"])
                width = max(0, int(raw["width"]))
            except (KeyError, TypeError, ValueError):
                diagnostics.append(tr(self, "data_grid.column_format", position=position))
                continue
            if logical < 0 or logical >= count or visual < 0 or visual >= count:
                diagnostics.append(tr(self, "data_grid.column_range", position=position))
                continue
            if logical in seen:
                diagnostics.append(tr(self, "data_grid.column_duplicate", position=position))
                continue
            seen.add(logical)
            entries.append((visual, logical, width, bool(raw.get("hidden", False))))

        for target, (_, logical, _, _) in enumerate(sorted(entries)):
            current = header.visualIndex(logical)
            if current >= 0 and current != target:
                header.moveSection(current, target)
        for _, logical, width, hidden in entries:
            if logical in self._frozen_columns:
                self._frozen_hidden_state[logical] = hidden
                if width:
                    self._frozen_widths[logical] = max(header.minimumSectionSize(), width)
            else:
                if width:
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
        """按可用空间同步冻结视口，窄窗暂时恢复单视口横向滚动。"""
        if self._updating_frozen_geometry:
            return
        self._updating_frozen_geometry = True
        try:
            self._configure_frozen_columns()
        finally:
            self._updating_frozen_geometry = False
        self.updateGeometries()

    def _frozen_fits(self) -> bool:
        if not self._frozen_columns or self.model() is None:
            return False
        header = self.horizontalHeader()
        if len(self._frozen_columns) >= header.count():
            return False
        space = self.contentsRect().width() - self.verticalScrollBar().sizeHint().width()
        return sum(self._frozen_widths.values()) + header.minimumSectionSize() <= space

    def _configure_frozen_columns(self) -> None:
        header = self.horizontalHeader()
        model = self.model()
        count = model.columnCount(QModelIndex()) if model is not None else 0
        current = tuple(column for column in self._frozen_columns if column < count)
        self._frozen_columns = current

        for column, hidden in tuple(self._frozen_hidden_state.items()):
            if column not in current:
                if column < header.count():
                    header.setSectionHidden(column, hidden)
                    header.resizeSection(column, self._frozen_widths[column])
                self._frozen_hidden_state.pop(column, None)
                self._frozen_widths.pop(column, None)

        for column in current:
            if column not in self._frozen_hidden_state:
                self._frozen_hidden_state[column] = header.isSectionHidden(column)
            if column not in self._frozen_widths:
                self._frozen_widths[column] = (
                    header.sectionSize(column) or header.defaultSectionSize()
                )
        vertical = self.verticalHeader()
        self._frozen_active = self._frozen_fits()
        if not self._frozen_active:
            for column in current:
                header.setSectionHidden(column, self._frozen_hidden_state[column])
                header.resizeSection(column, self._frozen_widths[column])
            self._frozen_view.hide()
            if self._vertical_state is not None:
                hidden, minimum, maximum = self._vertical_state
                vertical.setMinimumWidth(minimum)
                vertical.setMaximumWidth(maximum)
                vertical.setHidden(hidden)
                self._vertical_state = None
            return

        if self._vertical_state is None:
            self._vertical_state = (
                vertical.isHidden(), vertical.minimumWidth(), vertical.maximumWidth(),
            )
        for column in current:
            header.setSectionHidden(column, True)
        for column in range(count):
            self._frozen_view.setColumnHidden(column, column not in current)
        for column in current:
            self._frozen_view.setColumnWidth(column, self._frozen_widths[column])
        self._sync_frozen_sort()
        self._frozen_view.show()

    def _sync_frozen_row(self, row: int, _old: int, height: int) -> None:
        if self._frozen_active and row >= 0:
            self._frozen_view.setRowHeight(row, height)

    def _sync_frozen_sort(self, *_args) -> None:
        header = self.horizontalHeader()
        frozen = self._frozen_view.horizontalHeader()
        frozen.setSortIndicatorShown(self.isSortingEnabled())
        frozen.setSortIndicator(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def _sort_frozen_column(self, column: int) -> None:
        if self.isSortingEnabled():
            header = self.horizontalHeader()
            descending = (header.sortIndicatorSection() == column
                          and header.sortIndicatorOrder() == Qt.AscendingOrder)
            self.sortByColumn(column, Qt.DescendingOrder if descending else Qt.AscendingOrder)

    def _on_frozen_resize(self, column: int, _old: int, width: int) -> None:
        if (self._frozen_active and not self._updating_frozen_geometry and width > 0
                and column in self._frozen_columns):
            self._frozen_widths[column] = width
            if self._frozen_fits():
                self._update_frozen_geometry()
            else:
                self._apply_frozen_columns()

    def updateGeometries(self) -> None:
        super().updateGeometries()
        if hasattr(self, "_frozen_view"):
            self._update_frozen_geometry()

    def _update_frozen_geometry(self, *_args) -> None:
        if (
            self._updating_frozen_geometry
            or not self._frozen_active
            or self.model() is None
        ):
            return
        self._updating_frozen_geometry = True
        try:
            # QTableView 每次布局都会重算 viewportMargins。由它的行表头占位，
            # 让 Qt 一并计算横向滚动范围、列头与两个视口的实际可用面积。
            width = sum(self._frozen_widths.get(i, 0) for i in self._frozen_columns)
            vertical = self.verticalHeader()
            if vertical.width() != width or vertical.isHidden():
                vertical.setFixedWidth(width)
                vertical.show()
                super().updateGeometries()
            viewport = self.viewport().geometry()
            header = self.horizontalHeader()
            top = 0 if header.isHidden() else header.height()
            frozen = self._frozen_view
            frozen.horizontalHeader().setVisible(not header.isHidden())
            frozen.horizontalHeader().setFixedHeight(top)
            frozen.setGeometry(vertical.x(), viewport.y() - top, width,
                               viewport.height() + top)
            frozen.verticalScrollBar().setValue(self.verticalScrollBar().value())
            frozen.raise_()
            self._update_empty_overlay()
        finally:
            self._updating_frozen_geometry = False

    # ------------------------------------------------------------------ 空态
    def set_loading(self, loading: bool, text: str | None = None) -> None:
        """显示或关闭非阻塞加载提示。调用方负责调度、请求和写入数据。"""
        loading = bool(loading)
        changed = self._loading != loading
        self._loading = loading
        if text is not None:
            self._loading_text = str(text)
        self._update_empty_overlay()
        if changed:
            self.loading_changed.emit(loading)

    def is_loading(self) -> bool:
        """返回宿主设置的加载状态。"""
        return self._loading

    def set_empty_text(self, text: str) -> None:
        """设置无数据时的占位文案。"""
        self._empty_text = str(text)
        self._update_empty_overlay()

    def empty_text(self) -> str:
        """返回当前空态文案。"""
        return resolve(self, self._empty_text)

    def _update_empty_overlay(self) -> None:
        area = self.viewport().geometry()
        if self._frozen_active and self._frozen_view.isVisibleTo(self):
            area = area.united(self._frozen_view.geometry()).intersected(
                self.contentsRect()
            )
            area.setTop(self.viewport().y())
        self._empty_label.setGeometry(area)
        available = max(0, area.width() - T("space.6"))
        self._empty_label.setText(
            self._empty_label.fontMetrics().elidedText(
                resolve(self, self._loading_text) if self._loading else self.empty_text(),
                Qt.ElideRight, available,
            )
        )
        model = self.model()
        empty = model is None or model.rowCount(QModelIndex()) == 0
        # 窗口被压缩时，表头和滚动条可能已经占满可用高度。没有一行文字
        # 的空间时先保留加载状态，等视口恢复再显示，避免提示遮盖其他控件。
        show_empty = (empty and bool(self._empty_label.text())
                      and area.height() >= self._empty_label.sizeHint().height())
        self._empty_label.setVisible(show_empty)
        if show_empty:
            self._empty_label.raise_()
        label = self._loading_label
        if not self._loading or empty:
            label.hide()
            return
        gap = int(T("layout.inline.gap"))
        label.setText(label.fontMetrics().elidedText(
            resolve(self, self._loading_text), Qt.ElideRight, max(0, area.width() - 4 * gap),
        ))
        size = label.sizeHint()
        if not label.text() or size.width() > area.width() or size.height() > area.height():
            label.hide()
            return
        label.resize(size)
        label.move(max(area.left(), area.right() - label.width() - gap + 1),
                   max(area.top(), area.bottom() - label.height() - gap + 1))
        label.show()
        label.raise_()

    # ------------------------------------------------------------------ 密度
    def set_compact(self, compact: bool) -> None:
        """在紧凑 22px 与常规 28px 行高之间切换。"""
        self.set_row_height(
            _COMPACT_ROW_HEIGHT if compact else _ROW_HEIGHT
        )

    def set_row_height(self, height: int) -> None:
        """设置统一数据行高，最小值为 16px。"""
        self._row_height = max(MIN_ROW_HEIGHT, int(height))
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
        if self._frozen_fits() != self._frozen_active:
            self._apply_frozen_columns()
        self._update_frozen_geometry()
        self._update_empty_overlay()
