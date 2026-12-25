# -*- coding: utf-8 -*-
"""数据视图按语言刷新空态和诊断，保护宿主提供的数据。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from PySide6.QtWidgets import QStyleOptionViewItem

from InstructionX_UIKit.components import DataInspector, DataGrid, LogViewer, Table, TaskItem, TaskPanel, TreeTable


def check_properties():
    from InstructionX_UIKit.components import PropertyEntry, PropertyGrid
    grouped = PropertyGrid([PropertyEntry("font", "字体", "MiSans", "样式")])
    set_translations({"property_grid.group": "{label} @ {group}"}, root=grouped)
    assert grouped.model().index(0, 0).data() == "字体 @ 样式"
    assert grouped.model().index(0, 1).data() == "MiSans"
    delete(grouped)
    inspector = DataInspector({"enabled": True, "label": "原文"})
    grid = inspector.property_grid()
    model = grid.model()
    index = model.index(0, 1)
    delegate = grid.itemDelegate()
    editor = delegate.createEditor(grid.viewport(), QStyleOptionViewItem(), index)
    delegate.setEditorData(editor, index)
    events = []
    grid.property_changed.connect(lambda *args: events.append(args))
    set_language("en", root=inspector)
    assert inspector.title() == "Properties" and grid.empty_text() == "No properties"
    assert model.headerData(0, Qt.Horizontal) == "Property"
    assert editor.currentText() == model.data(index) == "Yes" and editor.currentData() is True
    editor.setCurrentIndex(0)
    set_translations({"property_grid.yes": "Ja", "property_grid.no": "Nein",
                      "inspector.title": ""}, root=inspector)
    assert inspector._title.isHidden() and editor.currentText() == "Nein"
    assert model.data(index, Qt.EditRole) is True and model.data(index) == "Ja" and not events
    assert grid.set_value("enabled", "Nein") and model.data(index, Qt.EditRole) is False
    assert grid.set_value("enabled", "是") and model.data(index, Qt.EditRole) is True
    assert model.index(1, 1).data() == "原文"
    delete(inspector)
    print("[通过] 属性表头、未提交的布尔选项、原始类型和兼容输入")


def main():
    check_properties()
    grid = DataGrid(empty_text=123, accessible_name=456)
    panel = TaskPanel(title=2, empty_text=3)
    assert grid.empty_text() == "123" and grid.accessibleName() == "456"
    assert panel.title() == "2" and panel.empty_text() == "3"
    delete(panel)
    delete(grid)
    host = QWidget()
    grid = DataGrid(parent=host)
    tree = TreeTable(parent=host)
    table = Table(parent=host)
    panel = TaskPanel(parent=host)
    log = LogViewer(parent=host)
    fixed = DataGrid(parent=host, empty_text="暂无数据", accessible_name=None)
    grid.set_loading(True)
    events = []
    grid.loading_changed.connect(events.append)
    set_language("en_US", root=host)
    assert grid.empty_text() == table.empty_text() == tree.empty_text() == "No data"
    assert grid.accessibleName() == "Data grid" and grid._empty_label.text() == "Loading"
    assert not events and fixed.empty_text() == "暂无数据" and fixed.accessibleName() == ""
    assert log.accessibleName() == "Log viewer" and panel.title() == "Tasks"
    assert panel.empty_text() == "No tasks"
    assert grid.set_frozen_columns("") == ("Frozen columns must be an array",)
    assert tree.restore_expansion_state([[1]]) == ("No tree model set",)
    set_translations({"data_grid.loading": "Warten", "tree_table.empty": "-"}, root=host)
    assert grid._empty_label.text() == "Warten" and tree.empty_text() == "-"
    grid.set_loading(True, "加载中")
    panel.set_title("Tasks")
    panel.set_empty_text("")
    task = TaskItem("42", "用户任务")
    panel.upsert_task(task)
    panel.set_status_labels({task.status: "我的状态"})
    set_language("zh_CN", root=host)
    set_translations(None, root=host)
    assert grid._empty_label.text() == "加载中" and not events
    assert panel.title() == "Tasks" and panel.empty_text() == ""
    assert panel.tasks() == (task,) and panel.status_labels() == {task.status: "我的状态"}
    delete(host)
    print("[通过] 表格与树空态、加载文案、恢复诊断、日志与任务字段")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
