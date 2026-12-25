# -*- coding: utf-8 -*-
"""数据视图交互演示。示例记录、校验、筛选范围和追加操作只属于 Demo。"""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt, QTimer
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QLabel, QMenu, QPlainTextEdit, QWidget,
)

from InstructionX_UIKit import DENSITY_PROFILES, DataColumn, DataFilterProxyModel, DataModel
from InstructionX_UIKit.components import (
    Button, CheckBox, DataGrid, DataInspector, FilterPanel, PropertyEditorSpec,
    PropertyEntry, PropertyGrid, SegmentedControl, TreeTable,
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


class FilterExample(Card):
    """用同一批记录对比全表匹配和指定列匹配。"""

    def __init__(self, parent=None) -> None:
        super().__init__("筛选检查项", parent=parent)
        self.source = DataModel([
            DataColumn("code", "编号"), DataColumn("group", "模块"),
            DataColumn("task", "检查项"), DataColumn("owner", "负责人"),
        ], _records(0, 20), parent=self)
        self.proxy = DataFilterProxyModel(self)
        self.proxy.setSourceModel(self.source)
        self.filters = FilterPanel(self.proxy, placeholder="输入模块、检查项或姓名", parent=self)
        self.filters.search_input().setAccessibleName("筛选检查项")
        self.scope = SegmentedControl(["全部列", "模块", "检查项", "负责人"], parent=self)
        self.scope.setAccessibleName("筛选范围")
        self.example_button = Button("筛选图表", parent=self)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        set_property(self.status, "role", "secondary")
        set_font(self.status, "sm")
        self.grid = DataGrid(
            self.proxy, empty_text="当前范围没有匹配项，请切换列或清空筛选",
            parent=self, accessible_name="筛选结果",
        )
        self.grid.setMinimumHeight(T("layout.control.h.md") * 9)
        for index, units in enumerate((16, 14, 26, 18)):
            self.grid.setColumnWidth(index, units * T("layout.inline.gap"))
        self.layout().addWidget(self.filters)
        self.layout().addWidget(flow_row(self.scope, self.example_button, self.status))
        self.layout().addWidget(self.grid)
        self.filters.filter_changed.connect(self._refresh)
        self.scope.currentChanged.connect(self._change_scope)
        self.example_button.clicked.connect(self._example)
        self._refresh()

    def _change_scope(self, index: int) -> None:
        self.filters.set_filter_columns([index] if index else None)
        self._refresh()

    def _example(self) -> None:
        self.scope.set_current(1)
        self.filters.set_filter_text("图表")

    def _refresh(self, *_args) -> None:
        self.status.setText(f"匹配 {self.proxy.rowCount()} / {self.source.rowCount()} 条")


def create_filter_page() -> QWidget:
    """筛选面板的独立入口。"""
    return make_page(
        "FilterPanel 筛选面板",
        "在搜索框输入关键词，切换匹配列查看结果。点击「筛选图表」后换至负责人列，再清空筛选。",
        [FilterExample()],
    )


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


class _ModuleTree(QStandardItemModel):
    """按 Qt 的懒加载接口，仅为用户展开的模块构造检查项。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setHorizontalHeaderLabels(["模块与检查项", "负责人", "进度", "编号"])
        self._pending = {}
        for record in _records(0, 24):
            self._pending.setdefault(record["group"], []).append(record)
        for group, records in self._pending.items():
            name = QStandardItem(group)
            name.setData(group, Qt.UserRole)
            self.appendRow([
                name, QStandardItem(), QStandardItem(f"{len(records)} 项"), QStandardItem(),
            ])

    def hasChildren(self, parent=QModelIndex()) -> bool:
        return self.canFetchMore(parent) or super().hasChildren(parent)

    def canFetchMore(self, parent) -> bool:
        return (parent.isValid() and parent.column() == 0
                and parent.data(Qt.UserRole) in self._pending)

    def fetchMore(self, parent) -> None:
        if not self.canFetchMore(parent):
            return
        group = self.itemFromIndex(parent)
        for record in self._pending.pop(parent.data(Qt.UserRole)):
            item = QStandardItem(record["task"])
            item.setData(record["code"], Qt.UserRole)
            group.appendRow([
                item, QStandardItem(record["owner"]), QStandardItem(record["stage"]),
                QStandardItem(record["code"]),
            ])


class TreeExample(Card):
    """提供排序、展开恢复和右键菜单，按当前选择生成路径文本。"""

    def __init__(self, parent=None) -> None:
        super().__init__("按模块浏览", parent=parent)
        self.source = _ModuleTree(self)
        self.tree = TreeTable(self.source, parent=self)
        self.tree.setAccessibleName("分组检查清单")
        self.tree.setMinimumHeight(T("layout.control.h.md") * 12)
        self.tree.setColumnWidth(0, T("layout.sidebar.w"))
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.header().setSortIndicator(0, Qt.AscendingOrder)
        self.tree.set_sorting_enabled(True)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self._menu = QMenu(self.tree)
        self._copy = self._menu.addAction("复制当前路径")
        self._copy.triggered.connect(self._copy_path)
        self._toggle = self._menu.addAction("展开分组")
        self._toggle.triggered.connect(self._toggle_group)
        self.expand_button = Button("展开全部", parent=self)
        self.expand_button.clicked.connect(self._expand_all)
        self.collapse_button = Button("全部折叠", parent=self)
        self.collapse_button.clicked.connect(self.tree.collapseAll)
        self.save_button = Button("记住展开状态", variant="primary", parent=self)
        self.save_button.clicked.connect(self._save)
        self.restore_button = Button("恢复展开状态", parent=self)
        self.restore_button.setEnabled(False)
        self.restore_button.clicked.connect(self._restore)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        set_property(self.status, "role", "secondary")
        set_font(self.status, "sm")
        self.layout().addWidget(flow_row(
            self.expand_button, self.collapse_button, self.save_button, self.restore_button,
        ))
        self.layout().addWidget(self.tree)
        self.layout().addWidget(self.status)
        self._saved = []
        self.source.rowsInserted.connect(self._selection_changed)
        self.tree.selectionModel().currentChanged.connect(self._selection_changed)
        self.tree.expanded.connect(self._selection_changed)
        self.tree.collapsed.connect(self._selection_changed)
        first = self.source.index(0, 0)
        self.tree.expand(first)
        self.tree.setCurrentIndex(first)
        self._selection_changed()

    def _expand_all(self) -> None:
        for row in range(self.source.rowCount()):
            self.tree.expand(self.source.index(row, 0))

    def _path(self) -> str:
        index = self.tree.currentIndex().siblingAtColumn(0)
        parts = []
        while index.isValid():
            parts.append(index.data())
            index = index.parent()
        return " / ".join(reversed(parts))

    def _selection_changed(self, *_args) -> None:
        count = self.source.rowCount()
        loaded = count - len(self.source._pending)
        self.status.setText(f"已加载 {loaded} / {count} 个模块    当前路径    {self._path()}")

    def _save(self) -> None:
        self._saved = self.tree.expansion_state(role=Qt.UserRole)
        self.restore_button.setEnabled(True)
        self.status.setText(f"已记住 {len(self._saved)} 个展开分组。可以重新排序后恢复。")

    def _restore(self) -> None:
        diagnostics = self.tree.restore_expansion_state(self._saved, role=Qt.UserRole)
        self.status.setText("、".join(diagnostics) or f"已恢复 {len(self._saved)} 个展开分组。")

    def _context_menu(self, point) -> None:
        index = self.tree.indexAt(point)
        if not index.isValid():
            return
        self.tree.setCurrentIndex(index.siblingAtColumn(0))
        self._toggle.setVisible(not index.parent().isValid())
        self._toggle.setText("折叠分组" if self.tree.isExpanded(self.tree.currentIndex())
                             else "展开分组")
        self._menu.popup(self.tree.viewport().mapToGlobal(point))

    def _toggle_group(self) -> None:
        index = self.tree.currentIndex()
        self.tree.setExpanded(index, not self.tree.isExpanded(index))

    def _copy_path(self) -> None:
        path = self._path()
        if path:
            QApplication.clipboard().setText(path)
            self.status.setText(f"已复制    {path}")


def create_tree_page() -> QWidget:
    """返回可排序并按需加载子项的层级表格示例。"""
    return make_page(
        "TreeTable 层级表格",
        "首次展开模块时加载检查项。记住展开状态后，点击列头排序或折叠分组，再恢复展开状态。"
        "右键点击任意行可以复制路径。",
        [TreeExample()],
    )


class PropertyExample(Card):
    """Demo 将属性值映射到同页按钮，属性表不感知预览目标。"""

    _VARIANTS = {"强调": "primary", "默认": "default", "虚线": "dashed", "危险": "danger"}
    _SIZES = {"小": "sm", "中": "md", "大": "lg"}

    def __init__(self, parent=None) -> None:
        super().__init__("编辑按钮属性", parent=parent)
        self.properties = PropertyGrid(parent=self)
        self.properties.setAccessibleName("按钮属性")
        self.properties.setColumnWidth(1, T("layout.sidebar.w"))
        self.properties.setMinimumHeight(T("layout.control.h.md") * 7)
        self.preview = Button(parent=self)
        self.preview.setAccessibleName("按钮预览")
        self.reset_button = Button("还原属性", parent=self)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        set_font(self.status, "sm")
        set_property(self.status, "role", "secondary")
        self.layout().addWidget(self.properties)
        self.layout().addWidget(flow_row(self.preview, self.reset_button))
        self.layout().addWidget(self.status)
        self.properties.property_changed.connect(self._refresh)
        self.reset_button.clicked.connect(self._reset)
        self.preview.clicked.connect(self._count)
        self._reset()

    def _reset(self) -> None:
        self._clicks = 0
        self.properties.set_entries([
            PropertyEntry("type", "控件类型", "Button", editable=False),
            PropertyEntry("text", "按钮文字", "保存草稿", group="内容"),
            PropertyEntry("variant", "样式", "强调", group="外观",
                          editor=PropertyEditorSpec("enum", {"choices": tuple(self._VARIANTS)})),
            PropertyEntry("size", "尺寸", "中", group="外观",
                          editor=PropertyEditorSpec("enum", {"choices": tuple(self._SIZES)})),
            PropertyEntry("enabled", "启用", True, group="交互"),
        ])
        self._refresh()

    def _count(self) -> None:
        self._clicks += 1
        self._refresh()

    def _refresh(self, *_args) -> None:
        value = self.properties.value
        self.preview.setText(value("text") or "未命名")
        self.preview.set_variant(self._VARIANTS.get(value("variant"), "default"))
        self.preview.set_size(self._SIZES.get(value("size"), "md"))
        self.preview.setEnabled(value("enabled"))
        state = "可用" if self.preview.isEnabled() else "已禁用"
        self.status.setText(f"按钮{state}，已点击 {self._clicks} 次。预览操作只影响本页。")


def create_property_page() -> QWidget:
    """属性表的独立入口。"""
    return make_page(
        "PropertyGrid 属性表",
        "双击右侧的值，修改下方预览按钮的文字、样式或尺寸。取消勾选「启用」可以禁用按钮。"
        "控件类型为只读。",
        [PropertyExample()],
    )


class InspectorExample(Card):
    """在 Demo 中选择样本、写回属性并决定能否复制或导出。"""

    def __init__(self, parent=None) -> None:
        super().__init__("检查项属性", parent=parent)
        self.records = _records(0, 3)
        for index, record in enumerate(self.records):
            record["enabled"] = index != 1
            record["options"] = {"顺序": index + 1, "标签": [record["group"], "复核"]}
        self.selector = SegmentedControl([r["code"] for r in self.records], parent=self)
        self.selector.setAccessibleName("选择要检查的记录")
        self.allow_export = CheckBox("允许复制与导出", parent=self)
        self.allow_export.setChecked(True)
        self.copy_button = Button("复制所选属性", parent=self)
        self.preview_button = Button("预览全部属性", variant="primary", parent=self)
        self.inspector = DataInspector(title="", parent=self)
        self.inspector.property_grid().setAccessibleName("当前检查项属性")
        self.inspector.property_grid().setFixedHeight(T("layout.control.h.md") * 8)
        self.inspector.property_grid().setColumnWidth(1, T("layout.sidebar.w"))
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        set_font(self.status, "sm")
        set_property(self.status, "role", "secondary")
        self.preview = QPlainTextEdit(self)
        self.preview.setAccessibleName("属性导出预览")
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(T("layout.control.h.md") * 6)
        self.preview.hide()
        self.layout().addWidget(flow_row(
            self.selector, self.allow_export, self.copy_button, self.preview_button,
        ))
        self.layout().addWidget(self.inspector)
        self.layout().addWidget(self.status)
        self.layout().addWidget(self.preview)
        self.selector.currentChanged.connect(self._load_record)
        self.inspector.property_changed.connect(self._write_back)
        self.inspector.property_grid().selectionModel().selectionChanged.connect(
            self._update_actions
        )
        self.copy_button.clicked.connect(self._copy)
        self.preview_button.clicked.connect(self._export)
        self.allow_export.toggled.connect(self._update_permission)
        self._load_record(0)

    def _load_record(self, index: int) -> None:
        record = self.records[index]
        self.inspector.set_title(f"{record['group']} / {record['task']}")
        self.inspector.set_entries([
            PropertyEntry("code", "编号", record["code"], group="基本信息", editable=False),
            PropertyEntry("owner", "负责人", record["owner"], group="基本信息"),
            PropertyEntry("stage", "进度", record["stage"], group="基本信息",
                          editor=PropertyEditorSpec(
                              "enum", {"choices": ("待检查", "进行中", "已完成")},
                          )),
            PropertyEntry("enabled", "启用", record["enabled"], group="设置"),
            PropertyEntry("options", "检查参数", record["options"], group="设置"),
            PropertyEntry("note", "备注", record["note"], group="说明"),
        ])
        self.inspector.property_grid().selectRow(1)
        self._update_permission()

    def _update_actions(self, *_args) -> None:
        selected = self.inspector.property_grid().selectionModel().hasSelection()
        self.copy_button.setEnabled(self.allow_export.isChecked() and selected)
        self.preview_button.setEnabled(self.allow_export.isChecked())

    def _update_permission(self) -> None:
        self._update_actions()
        self.preview.clear()
        self.preview.hide()
        self.status.setText(
            "双击属性值进行编辑，编号为只读。修改只保存在当前页面。"
            if self.allow_export.isChecked() else "示例权限已关闭，复制与导出操作不可用。"
        )

    def _write_back(self, key: str, value: object) -> None:
        record = self.records[self.selector.current()]
        record[key] = value
        self._update_permission()
        if self.allow_export.isChecked():
            self.status.setText(f"已更新 {record['code']}。切换记录后可返回查看修改。")

    def _copy(self) -> None:
        if self.allow_export.isChecked() and self.inspector.copy_selection():
            self.status.setText("已复制当前选中的属性和值。")

    def _export(self) -> None:
        if self.allow_export.isChecked():
            self.preview.setPlainText(self.inspector.export_entries(","))
            self.preview.setVisible(self.preview.isHidden())


def create_inspector_page() -> QWidget:
    """返回主导航中的属性检查器示例。"""
    return make_page(
        "DataInspector 属性检查器",
        "切换记录，使用 PropertyGrid 编辑文本、枚举、布尔值或结构化参数。"
        "勾选框模拟宿主如何控制复制和导出入口。",
        [InspectorExample()],
    )
