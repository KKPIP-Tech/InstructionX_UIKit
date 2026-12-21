# -*- coding: utf-8 -*-
"""示例中常用的 Qt 继承成员。签名按 PySide6 调用方式展示，归属运行时核验。"""

from PySide6.QtWidgets import (
    QAbstractButton, QAbstractItemView, QAbstractSlider, QCalendarWidget,
    QCheckBox, QComboBox, QDateTimeEdit, QDialog, QDoubleSpinBox, QLineEdit,
    QProgressBar, QSpinBox, QTabWidget, QTextEdit, QListWidget, QTreeWidget,
    QTableWidget, QToolButton,
)


_INHERITED = {
    QAbstractButton: (
        ("clicked(checked: bool = False)", "用户激活按钮时发出。可选中按钮同时给出切换后的勾选状态。"),
        ("pressed()", "按钮刚被按下时发出。"),
        ("released()", "按下状态结束时发出。"),
        ("setText(text: str)", "更新操作文字。"),
        ("setIcon(icon: QIcon)", "设置操作图标。"),
        ("setChecked(checked: bool)", "设置可选中按钮的勾选状态。"),
        ("isChecked() -> bool", "返回当前勾选状态。"),
        ("toggled(checked: bool)", "选中状态发生变化时发出，包含程序调用导致的变化。"),
        ("setCheckable(checkable: bool)", "允许或禁止将按钮用作开关。"),
        ("click()", "以代码触发一次点击，禁用时不执行。"),
    ),
    QCheckBox: (
        ("checkStateChanged(state: Qt.CheckState)", "报告新的选中、未选中或部分选中状态。"),
    ),
    QToolButton: (
        ("setMenu(menu: QMenu)", "关联工具按钮弹出的菜单。"),
    ),
    QLineEdit: (
        ("text() -> str", "取得当前文本。"),
        ("setText(text: str)", "用指定文本替换当前内容。"),
        ("clear()", "清空输入框。"),
        ("setPlaceholderText(text: str)", "设置输入框为空时的提示。"),
        ("setReadOnly(enabled: bool)", "控制只读状态，仍可选择和复制。"),
        ("setMaxLength(length: int)", "限制可输入的最大长度。"),
        ("textChanged(text: str)", "文本变化时发出，包含程序写入。"),
        ("textEdited(text: str)", "用户编辑文字时发出，程序直接设置内容不会触发。"),
        ("returnPressed()", "用户按下回车且输入可接受时发出。"),
        ("editingFinished()", "用户完成编辑时发出。"),
    ),
    QTextEdit: (
        ("toPlainText() -> str", "读取不含富文本格式的正文。"),
        ("setPlainText(text: str)", "替换整段文字并清空撤销记录。"),
        ("insertPlainText(text: str)", "在当前光标处插入文本。"),
        ("setReadOnly(enabled: bool)", "切换为只读或可编辑模式。"),
        ("textChanged()", "文档发生变化后发出，调用 toPlainText() 读取内容。"),
    ),
    QComboBox: (
        ("currentIndex() -> int", "读取当前索引，未选中时为 -1。"),
        ("currentText() -> str", "读取当前展示的文字。"),
        ("setCurrentIndex(index: int)", "按下标切换当前项。"),
        ("currentData(role: int = Qt.UserRole)", "取得当前项指定角色的数据。"),
        ("currentIndexChanged(index: int)", "选择变化时传出当前下标。"),
        ("currentTextChanged(text: str)", "当前文本变化时发出。"),
        ("activated(index: int)", "用户主动确认选项时传出下标。"),
    ),
    QDateTimeEdit: (
        ("date() -> QDate", "取得日期部分。"),
        ("time() -> QTime", "取得时间部分。"),
        ("setDate(date: QDate)", "替换日期。"),
        ("setTime(time: QTime)", "替换时间。"),
        ("setDateRange(minimum: QDate, maximum: QDate)", "限制可以选择的日期区间。"),
        ("setTimeRange(minimum: QTime, maximum: QTime)", "限制一天中的可选时刻。"),
        ("setDisplayFormat(format: str)", "设置显示格式，例如 yyyy-MM-dd 或 HH:mm。"),
        ("dateChanged(date: QDate)", "日期变化时发出新的 QDate。"),
        ("timeChanged(time: QTime)", "时间变化时发出新的 QTime。"),
    ),
    QCalendarWidget: (
        ("selectedDate() -> QDate", "取得日历中选中的日期。"),
        ("setSelectedDate(date: QDate)", "移动到指定日期并选择它。"),
        ("selectionChanged()", "当前选中的日期变化后发出。"),
        ("clicked(date: QDate)", "用户单击有效日期时发出。"),
    ),
    QAbstractSlider: (
        ("sliderPressed()", "开始拖动滑柄时发出。"),
        ("sliderMoved(position: int)", "拖动过程中报告当前滑柄位置。"),
        ("sliderReleased()", "用户松开滑柄时发出。"),
        ("setTracking(enabled: bool)", "配置拖动时是否连续更新值。"),
    ),
    QTabWidget: (
        ("addTab(page: QWidget, label: str) -> int", "加入页面并取得新索引，页面交给标签容器管理。"),
        ("currentIndex() -> int", "取得当前标签索引。"),
        ("setCurrentIndex(index: int)", "按索引选择一个标签。"),
        ("currentChanged(index: int)", "当前页变化后发出新索引。"),
        ("tabCloseRequested(index: int)", "请求关闭相应页面，由宿主确认并执行。"),
        ("removeTab(index: int)", "移除标签，页面对象仍需宿主决定保留或销毁。"),
    ),
    QDialog: (
        ("open()", "非阻塞地显示模态对话框。"),
        ("accept()", "以确认结果关闭对话框。"),
        ("reject()", "以拒绝结果关闭对话框。"),
        ("finished(result: int)", "对话框结束时给出结果码。"),
    ),
    QAbstractItemView: (
        ("model() -> QAbstractItemModel", "取得视图目前绑定的模型。"),
        ("currentIndex() -> QModelIndex", "取得当前单元格的模型索引。"),
        ("clicked(index: QModelIndex)", "点击条目时发出模型索引。"),
        ("doubleClicked(index: QModelIndex)", "双击条目时发出模型索引。"),
    ),
    QListWidget: (
        ("currentRow() -> int", "读取当前行，未选中时为 -1。"),
        ("setCurrentRow(row: int)", "切换到指定行。"),
        ("currentTextChanged(text: str)", "选中项改变后给出新文字。"),
    ),
    QTreeWidget: (
        ("itemClicked(item: QTreeWidgetItem, column: int)", "点击节点时给出节点对象和列号。"),
        ("expandItem(item: QTreeWidgetItem)", "展开一个节点。"),
    ),
    QTableWidget: (
        ("cellChanged(row: int, column: int)", "单元格内容改变时发出行号和列号。"),
        ("item(row: int, column: int) -> QTableWidgetItem | None", "按行列下标读取单元格对象。"),
    ),
}

for _base in (QSpinBox, QDoubleSpinBox, QAbstractSlider, QProgressBar):
    _kind = "float" if _base is QDoubleSpinBox else "int"
    _INHERITED[_base] = _INHERITED.get(_base, ()) + (
        (f"value() -> {_kind}", "读取当前值。"),
        (f"setValue(value: {_kind})", "将数值更新到给定值，受上下界约束。"),
        (f"setRange(minimum: {_kind}, maximum: {_kind})", "同时调整上下界。"),
        (f"valueChanged(value: {_kind})", "数值实际改变时给出新值。"),
    )


def common_members(cls):
    """只返回当前控件实际继承且没有重新定义的便捷入口。"""
    used = set()
    for base in cls.__mro__:
        if base.__module__.startswith("InstructionX_UIKit"):
            used.update(vars(base))
        for signature, note in _INHERITED.get(base, ()):
            name = signature.partition("(")[0]
            if name not in used and hasattr(cls, name):
                used.add(name)
                yield name, signature, note
