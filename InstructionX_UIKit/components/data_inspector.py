# -*- coding: utf-8 -*-
"""通用数据属性检查器。

``DataInspector`` 只组合标题和 ``PropertyGrid``。属性快照由调用方传入，
组件不执行对象反射、选择查询或业务字段解析。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
import io

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit.theme import T, set_font, set_property

from ..i18n import default_text, resolve, watch
from .property_grid import PropertyEntry, PropertyGrid

__all__ = ["DataInspector"]


class DataInspector(QWidget):
    """带标题的属性检查器容器。"""

    property_changed = Signal(str, object)

    def __init__(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object] | None = None,
        *,
        title: str = default_text("inspector.title"),
        empty_text: str = default_text("inspector.empty"),
        parent=None,
    ) -> None:
        super().__init__(parent)
        set_property(self, "role", "plain")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.card.gap"))
        self._title = QLabel(self)
        self._title.setTextFormat(Qt.PlainText)
        set_font(self._title, "title.sm", "semibold")
        layout.addWidget(self._title, 0)
        self._grid = PropertyGrid(empty_text=empty_text, parent=self)
        self._grid.property_changed.connect(self.property_changed)
        layout.addWidget(self._grid, 1)
        self.set_title(title)
        watch(self)
        if entries is not None:
            self.set_entries(entries)

    def property_grid(self) -> PropertyGrid:
        """返回内部属性网格。"""
        return self._grid

    def title(self) -> str:
        """返回检查器标题。"""
        return self._title.text()

    def set_title(self, title: str) -> None:
        """设置标题，空标题会隐藏标题栏。"""
        self._title_text = title
        self._retranslate()

    def _retranslate(self):
        title = str(resolve(self, self._title_text))
        self._title.setText(title)
        self._title.setVisible(bool(title.strip()))

    def set_entries(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object],
    ) -> None:
        """替换当前属性快照。"""
        self._grid.set_entries(entries)

    def entries(self) -> tuple[PropertyEntry, ...]:
        """返回当前属性快照。"""
        return self._grid.entries()

    def export_entries(
        self, delimiter: str = "\t", *, include_headers: bool = True,
        selected_only: bool = False,
    ) -> str:
        """将可见属性按展示文本导出。授权、字段脱敏和落盘由宿主处理。"""
        if not isinstance(delimiter, str) or len(delimiter) != 1:
            raise ValueError("delimiter 必须是单个字符")
        grid = self._grid
        model = grid.model()
        rows = (sorted(index.row() for index in grid.selectionModel().selectedRows())
                if selected_only else range(model.rowCount()))
        columns = [index for index in range(model.columnCount())
                   if not grid.isColumnHidden(index)]
        if not columns:
            return ""
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=delimiter, lineterminator="\n")
        written = False
        for row in rows:
            if grid.isRowHidden(row):
                continue
            if not written and include_headers:
                writer.writerow([model.headerData(column, Qt.Horizontal, Qt.DisplayRole)
                                 for column in columns])
            writer.writerow([model.index(row, column).data(Qt.DisplayRole)
                             for column in columns])
            written = True
        return stream.getvalue().removesuffix("\n")

    def copy_selection(self) -> str:
        """复制选中的可见属性，无选区时保留系统剪贴板。"""
        text = self.export_entries(include_headers=False, selected_only=True)
        if text:
            QApplication.clipboard().setText(text)
        return text

    def clear(self) -> None:
        """清空属性并恢复空态。"""
        self._grid.set_entries([])
