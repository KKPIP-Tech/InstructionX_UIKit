# -*- coding: utf-8 -*-
"""通用数据属性检查器。

``DataInspector`` 只组合标题和 ``PropertyGrid``。属性快照由调用方传入，
组件不执行对象反射、选择查询或业务字段解析。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit.theme import T, set_font, set_property

from .property_grid import PropertyEntry, PropertyGrid

__all__ = ["DataInspector"]


class DataInspector(QWidget):
    """带标题的属性检查器容器。"""

    property_changed = Signal(str, object)

    def __init__(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object] | None = None,
        *,
        title: str = "属性",
        empty_text: str = "暂无属性",
        parent=None,
    ) -> None:
        super().__init__(parent)
        set_property(self, "role", "plain")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.card.gap"))
        self._title = QLabel(self)
        set_font(self._title, "title.sm", "semibold")
        layout.addWidget(self._title, 0)
        self._grid = PropertyGrid(empty_text=empty_text, parent=self)
        self._grid.property_changed.connect(self.property_changed)
        layout.addWidget(self._grid, 1)
        self.set_title(title)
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
        self._title.setText(str(title))
        self._title.setVisible(bool(str(title).strip()))

    def set_entries(
        self,
        entries: Sequence[PropertyEntry] | Mapping[str, object],
    ) -> None:
        """替换当前属性快照。"""
        self._grid.set_entries(entries)

    def entries(self) -> tuple[PropertyEntry, ...]:
        """返回当前属性快照。"""
        return self._grid.entries()

    def clear(self) -> None:
        """清空属性并恢复空态。"""
        self._grid.set_entries([])
