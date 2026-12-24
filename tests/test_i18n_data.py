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


from InstructionX_UIKit.components import DataGrid, LogViewer, Table, TaskItem, TaskPanel, TreeTable


def main():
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
