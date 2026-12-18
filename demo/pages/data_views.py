# -*- coding: utf-8 -*-
"""数据视图交互演示。示例记录、校验、筛选范围和追加操作只属于 Demo。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QWidget

from InstructionX_UIKit import DENSITY_PROFILES, DataColumn, DataFilterProxyModel, DataModel
from InstructionX_UIKit.components import (
    Button, CheckBox, DataGrid, FilterPanel, SegmentedControl,
)
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page


def _records(start: int, count: int) -> list[dict]:
    """生成可重复的本地样本，编号由 Demo 独立维护。"""
    groups = ("图表", "工作台", "编辑器", "蓝图")
    actions = ("复核键盘操作", "检查主题切换", "验证缩放", "补充说明", "核对导出")
    owners = ("林青", "何岚", "周遥", "白宁", "叶川")
    stages = ("待检查", "进行中", "已完成")
    return [
        {
            "code": f"UI-{index + 1:04d}",
            "group": groups[index % len(groups)],
            "task": actions[index % len(actions)],
            "owner": owners[(index * 3) % len(owners)],
            "stage": stages[(index // 2) % len(stages)],
            "note": f"第 {index // 8 + 1} 组样本",
        }
        for index in range(start, start + count)
    ]


class GridExample(Card):
    """组合 DataModel、过滤代理和 DataGrid，所有操作作用于当前页内存。"""

    _BATCH = 24

    def __init__(self, parent=None) -> None:
        super().__init__("检查清单", parent=parent)
        self.setObjectName("demo-data-grid")
        self.source = DataModel([
            DataColumn("code", "编号"),
            DataColumn("group", "模块"),
            DataColumn("task", "检查项"),
            DataColumn("owner", "负责人", editable=True,
                       validator=lambda value: bool(str(value).strip())),
            DataColumn("stage", "进度"),
            DataColumn("note", "备注", editable=True),
        ], _records(0, self._BATCH), parent=self)
        self.proxy = DataFilterProxyModel(self)
        self.proxy.setSourceModel(self.source)
        self.filters = FilterPanel(
            self.proxy, placeholder="搜索编号、模块、检查项、负责人或备注", parent=self,
        )
        self.filters.search_input().setAccessibleName("搜索检查清单")
        self.grid = DataGrid(
            self.proxy, empty_text="未找到匹配的记录", parent=self,
            accessible_name="示例检查清单",
        )
        self.grid.setMinimumHeight(T("layout.control.h.md") * 11)
        unit = T("layout.inline.gap")
        for index, units in enumerate((14, 12, 24, 14, 14, 28)):
            self.grid.setColumnWidth(index, units * unit)
        self.grid.horizontalHeader().setSortIndicator(0, Qt.AscendingOrder)
        self.grid.set_sorting_enabled(True)
        self.grid.set_frozen_columns([0])
        self.grid.selectRow(0)
        self.frozen = CheckBox("冻结编号", parent=self)
        self.frozen.setChecked(True)
        self.frozen.toggled.connect(self._toggle_frozen)
        self.density = SegmentedControl(["紧凑", "标准", "触控"], current=1, parent=self)
        self.density.setAccessibleName("数据行密度")
        self.density.currentChanged.connect(self._resize_rows)
        self.append_button = Button(f"追加 {self._BATCH} 行", variant="primary", parent=self)
        self.append_button.clicked.connect(self._start_append)
        self.reset_button = Button("重置样本", parent=self)
        self.reset_button.clicked.connect(self._reset)
        self.preview_button = Button("预览选中行", parent=self)
        self.preview_button.clicked.connect(self._preview_selection)
        self.copy_button = Button("复制选中行", parent=self)
        self.copy_button.clicked.connect(self._copy_selection)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        set_property(self.status, "role", "secondary")
        set_font(self.status, "sm")
        self.preview = QPlainTextEdit(self)
        self.preview.setAccessibleName("选中行的 CSV 预览")
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(T("layout.control.h.md") * 5)
        self.preview.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._finish_append)
        self.layout().addWidget(self.filters)
        self.layout().addWidget(flow_row(
            self.density, self.frozen, self.append_button, self.reset_button,
            self.preview_button, self.copy_button,
        ))
        self.layout().addWidget(self.grid)
        self.layout().addWidget(self.status)
        self.layout().addWidget(self.preview)
        self.grid.selectionModel().selectionChanged.connect(self._refresh)
        self.proxy.filter_text_changed.connect(self._refresh)
        self.proxy.dataChanged.connect(self._refresh)
        self.proxy.layoutChanged.connect(self._refresh)
        self.grid.horizontalHeader().sectionMoved.connect(self._refresh)
        self._refresh()

    def _refresh(self, *_args) -> None:
        selected = len(self.grid.selectionModel().selectedRows())
        self.status.setText(
            f"显示 {self.proxy.rowCount()} / {self.source.rowCount()} 行    "
            f"已选 {selected} 行    双击可编辑负责人和备注，负责人不能为空。"
        )
        self.copy_button.setEnabled(selected > 0)
        self.preview_button.setEnabled(selected > 0)
        self.preview.hide()

    def _resize_rows(self, index: int) -> None:
        name = ("compact", "standard", "touch")[index]
        self.grid.set_row_height(DENSITY_PROFILES[name].row_height)

    def _toggle_frozen(self, checked: bool) -> None:
        self.grid.set_frozen_columns([0] if checked else None)
        self._refresh()

    def _start_append(self) -> None:
        self.append_button.setEnabled(False)
        self.grid.set_loading(True, "正在准备下一批记录")
        self._timer.start(650)

    def _finish_append(self) -> None:
        self.source.append_rows(_records(self.source.rowCount(), self._BATCH))
        self._stop_append()
        self._refresh()

    def _stop_append(self) -> None:
        self._timer.stop()
        self.grid.set_loading(False)
        self.append_button.setEnabled(True)

    def _reset(self) -> None:
        self._stop_append()
        self.filters.clear_filter()
        self.source.set_rows(_records(0, self._BATCH))
        self.grid.sortByColumn(0, Qt.AscendingOrder)
        self.grid.selectRow(0)
        self.grid.scrollToTop()
        self._refresh()

    def _preview_selection(self) -> None:
        if not self.preview.isHidden():
            self.preview.hide()
            return
        self.preview.setPlainText(self.grid.export_selection(",", include_headers=True))
        self.preview.show()

    def _copy_selection(self) -> None:
        if self.grid.copy_selection():
            self.status.setText("已将选中行复制到剪贴板，可粘贴到电子表格。")

    def hideEvent(self, event) -> None:
        self._stop_append()
        super().hideEvent(event)


def create_grid_page() -> QWidget:
    """返回主 Demo 可直接打开的数据表格演示页。"""
    return make_page(
        "DataGrid 数据表格",
        "输入关键词筛选，点击表头排序，拖动表头调整列顺序。按住 Shift 可连续选择多行。"
        "所有记录仅在当前页面中使用，重置即可恢复。",
        [GridExample()],
    )
