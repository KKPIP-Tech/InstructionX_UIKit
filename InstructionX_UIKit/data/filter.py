# -*- coding: utf-8 -*-
"""面向数据视图的通用过滤代理模型。"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal

__all__ = ["DataFilterProxyModel"]


class DataFilterProxyModel(QSortFilterProxyModel):
    """按显示文本进行大小写不敏感包含匹配的过滤代理。

    默认搜索全部列，也可以通过 ``set_filter_columns`` 限定列下标。代理只
    解释模型的 ``Qt.DisplayRole`` 文本，不包含业务字段、查询语法或假数据。
    """

    filter_text_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filter_text = ""
        self._filter_terms: tuple[str, ...] = ()
        self._filter_match_all = True
        self._filter_columns: tuple[int, ...] | None = None
        self.setDynamicSortFilter(True)

    def set_filter_text(self, text: str) -> None:
        """设置大小写不敏感的包含匹配文本。空文本恢复全部行。"""
        value = str(text)
        if value == self._filter_text and not self._filter_terms:
            return
        self._filter_text = value
        self._filter_terms = ()
        self.invalidateFilter()
        self.filter_text_changed.emit(value)

    def filter_text(self) -> str:
        """返回当前过滤文本。"""
        return self._filter_text

    def clear_filter(self) -> None:
        """清空过滤文本并显示全部行。"""
        self.set_filter_text("")

    def set_filter_terms(
        self,
        terms: Iterable[str],
        *,
        match_all: bool = True,
    ) -> None:
        """设置多个包含匹配词，并选择全部或任一词命中。"""
        if isinstance(terms, (str, bytes, bytearray)):
            raise TypeError("过滤词必须是字符串数组")
        values = tuple(value for value in (str(term) for term in terms) if value)
        match_all = bool(match_all)
        if (
            values == self._filter_terms
            and not self._filter_text
            and match_all == self._filter_match_all
        ):
            return
        self._filter_text = ""
        self._filter_terms = values
        self._filter_match_all = match_all
        self.invalidateFilter()
        self.filter_text_changed.emit("")

    def filter_terms(self) -> tuple[str, ...]:
        """返回当前多个过滤词快照。"""
        return self._filter_terms

    def filter_match_all(self) -> bool:
        """返回多条件过滤是否要求全部命中。"""
        return self._filter_match_all

    def set_filter_columns(self, columns: Iterable[int] | None) -> None:
        """设置参与匹配的列下标，传入 ``None`` 表示全部列。"""
        if columns is None:
            normalized = None
        else:
            values = []
            for column in columns:
                index = int(column)
                if index < 0:
                    raise ValueError("过滤列下标不能为负数")
                if index not in values:
                    values.append(index)
            normalized = tuple(values)
        if normalized == self._filter_columns:
            return
        self._filter_columns = normalized
        self.invalidateFilter()

    def filter_columns(self) -> tuple[int, ...] | None:
        """返回当前过滤列快照。"""
        return self._filter_columns

    def filterAcceptsRow(self, source_row: int, source_parent=QModelIndex()) -> bool:  # noqa: N802
        if not self._filter_text and not self._filter_terms:
            return True
        source = self.sourceModel()
        if source is None:
            return False

        column_count = source.columnCount(source_parent)
        columns = self._filter_columns
        if columns is None:
            columns = tuple(range(column_count))
        needles = self._filter_terms or (self._filter_text,)
        matches = []
        for needle in needles:
            matched = False
            folded = needle.casefold()
            for column in columns:
                if column >= column_count:
                    continue
                index = source.index(source_row, column, source_parent)
                value = source.data(index, Qt.DisplayRole)
                if value is not None and folded in str(value).casefold():
                    matched = True
                    break
            matches.append(matched)
        return all(matches) if self._filter_match_all else any(matches)
