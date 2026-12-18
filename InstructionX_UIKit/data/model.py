# -*- coding: utf-8 -*-
"""面向数据视图的 Qt Model/View 适配层。

``DataModel`` 只负责列定义、行数据和 Qt Model/View 协议，不包含业务字段、
筛选规则或演示数据。调用方可以传入字典行或序列行，后续 DataGrid、TreeTable
和 PropertyGrid 均可复用这层模型。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

__all__ = ["DataColumn", "DataModel"]


Validator = Callable[[Any], bool | str | None]


@dataclass(frozen=True)
class DataColumn:
    """数据列定义。

    ``key`` 是字典行使用的字段键，``title`` 是表头文本。序列行按列顺序
    读取，``editable`` 决定该列是否允许通过 ``setData`` 修改。
    """

    key: str
    title: str | None = None
    editable: bool = False
    validator: Validator | None = None

    def __post_init__(self) -> None:
        key = str(self.key).strip()
        if not key:
            raise ValueError("数据列 key 不能为空")
        object.__setattr__(self, "key", key)
        object.__setattr__(
            self,
            "title",
            key if self.title is None else str(self.title),
        )
        object.__setattr__(self, "editable", bool(self.editable))
        if self.validator is not None and not callable(self.validator):
            raise TypeError("数据列 validator 必须是可调用对象或 None")


Row = Mapping[str, Any] | Sequence[Any]


class DataModel(QAbstractTableModel):
    """可供 Qt 数据视图复用的二维数据模型。

    参数:
        columns: ``DataColumn`` 或列键字符串组成的序列。
        rows: 字典行或按列顺序排列的序列行。
        parent: Qt 父对象。

    字典行允许字段顺序独立于列定义，缺失字段显示为空。序列行按列下标
    读取，长度不足的单元格同样显示为空。模型不会替调用方解释或生成业务
    数据，只维护当前快照并发出标准 Qt Model/View 变更信号。
    """

    def __init__(
        self,
        columns: Sequence[DataColumn | str],
        rows: Iterable[Row] = (),
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._columns = self._normalize_columns(columns)
        self._rows = self._normalize_rows(rows)

    # ------------------------------------------------------------------ schema
    @staticmethod
    def _normalize_columns(
        columns: Sequence[DataColumn | str],
    ) -> tuple[DataColumn, ...]:
        normalized = tuple(
            column if isinstance(column, DataColumn) else DataColumn(str(column))
            for column in columns
        )
        keys = [column.key for column in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("数据列 key 必须唯一")
        return normalized

    @staticmethod
    def _normalize_row(row: Row) -> dict[str, Any] | list[Any]:
        if isinstance(row, Mapping):
            return dict(row)
        if isinstance(row, Sequence) and not isinstance(row, (str, bytes, bytearray)):
            return list(row)
        raise TypeError("数据行必须是 Mapping 或序列")

    @classmethod
    def _normalize_rows(cls, rows: Iterable[Row]) -> list[dict[str, Any] | list[Any]]:
        return [cls._normalize_row(row) for row in rows]

    @property
    def columns(self) -> tuple[DataColumn, ...]:
        """返回不可变列定义快照。"""
        return self._columns

    def column(self, column: int | str) -> DataColumn:
        """按下标或 key 返回列定义。"""
        if isinstance(column, str):
            for item in self._columns:
                if item.key == column:
                    return item
            raise KeyError(column)
        index = int(column)
        if index < 0 or index >= len(self._columns):
            raise IndexError(index)
        return self._columns[index]

    def row(self, row: int) -> dict[str, Any] | tuple[Any, ...]:
        """返回一行的副本，避免调用方绕过模型信号直接修改内部状态。"""
        value = self._rows[int(row)]
        return dict(value) if isinstance(value, dict) else tuple(value)

    def rows(self) -> tuple[dict[str, Any] | tuple[Any, ...], ...]:
        """返回全部行的副本快照。"""
        return tuple(self.row(index) for index in range(len(self._rows)))

    def set_rows(self, rows: Iterable[Row]) -> None:
        """整体替换行数据并发出模型重置信号。"""
        normalized = self._normalize_rows(rows)
        self.beginResetModel()
        self._rows = normalized
        self.endResetModel()

    def append_rows(self, rows: Iterable[Row]) -> None:
        """追加行数据并发出标准插入信号。"""
        normalized = self._normalize_rows(rows)
        if not normalized:
            return
        first = len(self._rows)
        last = first + len(normalized) - 1
        self.beginInsertRows(QModelIndex(), first, last)
        self._rows.extend(normalized)
        self.endInsertRows()

    def insert_rows(self, row: int, rows: Iterable[Row]) -> bool:
        """在指定位置批量插入行，并发出标准插入信号。"""
        normalized = self._normalize_rows(rows)
        if not normalized:
            return False
        position = max(0, min(int(row), len(self._rows)))
        last = position + len(normalized) - 1
        self.beginInsertRows(QModelIndex(), position, last)
        self._rows[position:position] = normalized
        self.endInsertRows()
        return True

    def remove_rows(self, row: int, count: int = 1) -> bool:
        """从指定位置批量移除行，并发出标准移除信号。"""
        position = int(row)
        amount = int(count)
        if position < 0 or position >= len(self._rows) or amount <= 0:
            return False
        last = min(len(self._rows) - 1, position + amount - 1)
        self.beginRemoveRows(QModelIndex(), position, last)
        del self._rows[position : last + 1]
        self.endRemoveRows()
        return True

    def value(self, row: int, column: int | str) -> Any:
        """读取单元格原始值，缺失字段返回 ``None``。"""
        row_value = self._rows[int(row)]
        column_value = self.column(column)
        if isinstance(row_value, dict):
            return row_value.get(column_value.key)
        index = self._columns.index(column_value)
        return row_value[index] if index < len(row_value) else None

    # ------------------------------------------------------------ Qt Model/View
    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._columns)

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        if role not in (Qt.DisplayRole, Qt.EditRole):
            return None
        value = self.value(index.row(), index.column())
        return "" if role == Qt.DisplayRole and value is None else value

    def setData(self, index: QModelIndex, value: Any, role=Qt.EditRole) -> bool:  # noqa: N802
        if (
            not index.isValid()
            or role != Qt.EditRole
            or index.row() >= len(self._rows)
            or index.column() >= len(self._columns)
            or not self._columns[index.column()].editable
        ):
            return False

        column = self._columns[index.column()]
        if column.validator is not None:
            result = column.validator(value)
            if result is False or isinstance(result, str):
                return False

        row = self._rows[index.row()]
        if isinstance(row, dict):
            row[column.key] = value
        else:
            while len(row) <= index.column():
                row.append(None)
            row[index.column()] = value
        self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
        return True

    def sort(self, column: int, order=Qt.AscendingOrder) -> None:
        """稳定排序，空值始终靠后，选区和持久索引跟随原始记录。"""
        column = int(column)
        if column < 0 or column >= len(self._columns):
            return

        populated = []
        empty = []
        for old_row in range(len(self._rows)):
            value = self.value(old_row, column)
            if value is None:
                empty.append(old_row)
            else:
                populated.append((old_row, self._sort_key(value)))
        descending = order == Qt.DescendingOrder
        populated.sort(key=lambda item: item[1], reverse=descending)
        order_rows = [old_row for old_row, _ in populated]
        order_rows.extend(empty)
        self.layoutAboutToBeChanged.emit()
        # 选区模型和代理在上述信号内创建临时持久索引，必须等通知结束再获取。
        previous = self.persistentIndexList()
        self._rows = [self._rows[i] for i in order_rows]
        if previous:
            # 相同值或完全相同的两行也有不同的旧行号，不能按内容反查。
            positions = [0] * len(order_rows)
            for new_row, old_row in enumerate(order_rows):
                positions[old_row] = new_row
            current = [self.index(positions[i.row()], i.column()) for i in previous]
            self.changePersistentIndexList(previous, current)
        self.layoutChanged.emit()

    @staticmethod
    def _sort_key(value: Any) -> tuple[int, int | float | str]:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return 0, value
        return 1, str(value).casefold()

    def flags(self, index: QModelIndex):
        if not index.isValid():
            return Qt.NoItemFlags
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self._columns[index.column()].editable:
            flags |= Qt.ItemIsEditable
        return flags

    def headerData(self, section: int, orientation, role=Qt.DisplayRole):  # noqa: N802
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self._columns[section].title if 0 <= section < len(self._columns) else None
        return section + 1 if 0 <= section < len(self._rows) else None
