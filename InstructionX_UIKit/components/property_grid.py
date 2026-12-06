# -*- coding: utf-8 -*-
"""基于 Model/View 的属性网格。

``PropertyGrid`` 只展示和编辑调用方提供的属性条目。它不读取对象反射、
不创建业务字段，也不包含演示数据。属性值通过稳定 ID 访问，编辑后由信号
交给宿主处理。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QLabel, QTableView

from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property

__all__ = ["PropertyEntry", "PropertyGrid"]


@dataclass(frozen=True)
class PropertyEntry:
    """一个可展示的属性条目。"""

    property_id: str
    label: str
    value: object = None
    group: str = ""
    editable: bool = True

    def __post_init__(self) -> None:
        property_id = str(self.property_id).strip()
        label = str(self.label).strip()
        group = str(self.group).strip()
        if not property_id or not label:
            raise ValueError("属性 ID 和标签不能为空")
        object.__setattr__(self, "property_id", property_id)
        object.__setattr__(self, "label", label)
        object.__setattr__(self, "group", group)
        object.__setattr__(self, "editable", bool(self.editable))


class _PropertyModel(QAbstractTableModel):
    """PropertyGrid 的内部两列表格模型。"""

    value_changed = Signal(str, object)
    _HEADERS = ("属性", "值")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._entries: list[PropertyEntry] = []

    @property
    def entries(self) -> tuple[PropertyEntry, ...]:
        return tuple(self._entries)

    def set_entries(self, entries: Sequence[PropertyEntry]) -> None:
        self.beginResetModel()
        self._entries = list(entries)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._entries)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else 2

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self._entries):
            return None
        entry = self._entries[index.row()]
        if index.column() == 0:
            if role == Qt.DisplayRole:
                return f"{entry.group} / {entry.label}" if entry.group else entry.label
            if role == Qt.ToolTipRole and entry.group:
                return entry.group
            return None
        if index.column() != 1:
            return None
        if role == Qt.EditRole:
            return entry.value
        if role == Qt.CheckStateRole and isinstance(entry.value, bool):
            return Qt.Checked if entry.value else Qt.Unchecked
        if role == Qt.DisplayRole:
            return _display_value(entry.value)
        return None

    def headerData(self, section: int, orientation, role=Qt.DisplayRole):  # noqa: N802
        if role != Qt.DisplayRole or orientation != Qt.Horizontal:
            return None
        return self._HEADERS[section] if 0 <= section < len(self._HEADERS) else None

    def flags(self, index: QModelIndex):
        flags = super().flags(index)
        if not index.isValid():
            return flags
        entry = self._entries[index.row()]
        if index.column() == 1 and entry.editable:
            flags |= Qt.ItemIsEditable
            if isinstance(entry.value, bool):
                flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index: QModelIndex, value, role=Qt.EditRole) -> bool:  # noqa: N802
        if not index.isValid() or index.column() != 1:
            return False
        entry = self._entries[index.row()]
        if not entry.editable:
            return False
        try:
            normalized = _coerce_value(entry.value, value, role)
        except (TypeError, ValueError):
            return False
        if normalized == entry.value:
            return True
        updated = replace(entry, value=normalized)
        self._entries[index.row()] = updated
        self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole, Qt.CheckStateRole])
        self.value_changed.emit(updated.property_id, updated.value)
        return True

    def index_of(self, property_id: str) -> int:
        key = str(property_id)
        for row, entry in enumerate(self._entries):
            if entry.property_id == key:
                return row
        return -1

    def set_value(self, property_id: str, value: object) -> bool:
        row = self.index_of(property_id)
        if row < 0:
            return False
        return self.setData(self.index(row, 1), value, Qt.EditRole)


def _display_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)


def _coerce_value(old: object, value: object, role: int) -> object:
    if isinstance(old, bool):
        if role == Qt.CheckStateRole:
            return value == Qt.Checked
        if isinstance(value, str):
            normalized = value.strip().casefold()
            if normalized in {"true", "1", "yes", "是"}:
                return True
            if normalized in {"false", "0", "no", "否"}:
                return False
            raise ValueError("布尔值格式无效")
        return bool(value)
    if old is None:
        return value
    if isinstance(old, int) and not isinstance(old, bool):
        return int(value)
    if isinstance(old, float):
        return float(value)
    if isinstance(old, str):
        return str(value)
    return value


class PropertyGrid(QTableView):
    """展示和编辑属性条目的两列表格。"""

    property_changed = Signal(str, object)

    def __init__(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object] | None = None,
        *,
        empty_text: str = "暂无属性",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._empty_text = str(empty_text)
        self._model = _PropertyModel(self)
        self._model.value_changed.connect(self.property_changed)
        self.setModel(self._model)

        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.SelectedClicked
        )
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.ElideRight)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        vertical = self.verticalHeader()
        vertical.setVisible(False)
        vertical.setSectionResizeMode(QHeaderView.Fixed)
        vertical.setDefaultSectionSize(28)
        horizontal = self.horizontalHeader()
        horizontal.setHighlightSections(False)
        horizontal.setStretchLastSection(False)
        horizontal.setSectionResizeMode(0, QHeaderView.Stretch)
        horizontal.setSectionResizeMode(1, QHeaderView.Interactive)
        horizontal.resizeSection(1, 180)

        self._empty_label = QLabel(self.viewport())
        self._empty_label.setAlignment(Qt.AlignCenter)
        self._empty_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        set_property(self._empty_label, "role", "tertiary")
        set_font(self._empty_label, "md")
        self.viewport().installEventFilter(self)
        ThemeManager.instance().theme_changed.connect(self.viewport().update)
        self._model.modelReset.connect(self._update_empty_overlay)
        if entries is not None:
            self.set_entries(entries)
        else:
            self._update_empty_overlay()

    def set_entries(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object],
    ) -> None:
        """替换属性条目，重复 ID 或非法条目会显式失败。"""
        normalized = _normalize_entries(entries)
        self._model.set_entries(normalized)
        self._update_empty_overlay()

    def entries(self) -> tuple[PropertyEntry, ...]:
        """返回属性条目的不可变快照。"""
        return self._model.entries

    def value(self, property_id: str) -> object | None:
        """返回属性值，不存在时返回 ``None``。"""
        row = self._model.index_of(property_id)
        if row < 0:
            return None
        return self._model.entries[row].value

    def set_value(self, property_id: str, value: object) -> bool:
        """按稳定 ID 更新可编辑属性值。"""
        return self._model.set_value(property_id, value)

    def set_empty_text(self, text: str) -> None:
        """设置无属性时的占位文案。"""
        self._empty_text = str(text)
        self._update_empty_overlay()

    def empty_text(self) -> str:
        """返回当前空态文案。"""
        return self._empty_text

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.viewport() and event.type() == QEvent.Resize:
            self._update_empty_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_empty_overlay()

    def _update_empty_overlay(self, *_args) -> None:
        viewport = self.viewport()
        self._empty_label.setGeometry(viewport.rect())
        available = max(0, viewport.width() - T("space.6"))
        self._empty_label.setText(
            self._empty_label.fontMetrics().elidedText(
                self._empty_text, Qt.ElideRight, available
            )
        )
        self._empty_label.setVisible(self._model.rowCount() == 0)
        self._empty_label.raise_()


def _normalize_entries(
    entries: Sequence[PropertyEntry] | Mapping[str, object],
) -> tuple[PropertyEntry, ...]:
    if isinstance(entries, Mapping):
        values = tuple(
            value
            if isinstance(value, PropertyEntry)
            else PropertyEntry(str(key), str(key), value)
            for key, value in entries.items()
        )
    elif isinstance(entries, Sequence) and not isinstance(entries, (str, bytes, bytearray)):
        values = tuple(entries)
    else:
        raise TypeError("属性条目必须是 PropertyEntry 数组或映射")
    if any(not isinstance(entry, PropertyEntry) for entry in values):
        raise TypeError("属性条目必须是 PropertyEntry")
    ids = [entry.property_id for entry in values]
    if len(set(ids)) != len(ids):
        raise ValueError("属性 ID 不能重复")
    return values
