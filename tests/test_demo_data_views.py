# -*- coding: utf-8 -*-
"""从主窗口验证独立数据视图示例与 Demo 的交互归属。"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QComboBox

from demo.main_window import MainWindow
from demo.pages import USAGE
from demo.pages.data_views import (
    FilterExample, GridExample, InspectorExample, PropertyExample, TreeExample,
)
from InstructionX_UIKit.theme import ThemeManager


def grid_example(window: MainWindow) -> None:
    assert "data_grid" in USAGE
    assert any(key == "data_grid" for key, _, _ in window.nav_leaves())
    window.navigate("data_grid")
    QApplication.processEvents()
    page = window._page_cache["data_grid"]
    example = page.findChild(GridExample)
    assert example.isVisible() and example.source.rowCount() == 24
    assert example.grid.frozen_columns() == (0,)
    example.preview_button.click()
    assert "编号,模块" in example.preview.toPlainText()
    assert "UI-0001" in example.preview.toPlainText()
    assert not example.source.setData(example.source.index(0, 3), "   ", Qt.EditRole)
    assert example.source.setData(example.source.index(0, 3), "示例姓名", Qt.EditRole)
    assert not example.preview.isVisible()
    example.filters.set_filter_text("图表")
    assert example.proxy.rowCount() == 6
    example.append_button.click()
    assert example.grid.is_loading() and not example.append_button.isEnabled()
    finished = QSignalSpy(example.grid.loading_changed)
    assert finished.wait(3000) and not example.grid.is_loading()
    assert example.source.rowCount() == 48 and example.proxy.rowCount() == 12
    example.frozen.click()
    assert not example.grid.frozen_columns()
    example.density.set_current(2)
    assert example.grid.row_height() == 44
    example.filters.set_filter_text("无匹配的样本")
    assert example.proxy.rowCount() == 0 and not example.copy_button.isEnabled()
    example.reset_button.click()
    assert example.source.rowCount() == example.proxy.rowCount() == 24
    assert example.source.value(0, 3) != "示例姓名"
    example.append_button.click()
    window.navigate("tokens")
    QApplication.processEvents()
    assert not example.grid.is_loading() and not example._timer.isActive()
    window.navigate("data_grid")
    assert example.source.rowCount() == 24


def filter_example(window: MainWindow) -> None:
    assert "FilterPanel" in USAGE["filter_panel"]
    window.navigate("filter_panel")
    QApplication.processEvents()
    example = window._page_cache["filter_panel"].findChild(FilterExample)
    assert example.isVisible() and example.proxy.rowCount() == 20
    assert example.filters.proxy() is example.grid.model()
    example.example_button.click()
    assert example.filters.filter_text() == "图表" and example.proxy.rowCount() == 5
    assert example.filters.filter_columns() == (1,)
    example.scope.set_current(3)
    assert example.proxy.rowCount() == 0 and "0 / 20" in example.status.text()
    example.filters.search_input().setText("林青")
    assert example.proxy.rowCount() == 4
    example.scope.set_current(0)
    assert example.filters.filter_columns() is None
    example.proxy.set_filter_text("ui-001")
    assert example.filters.filter_text() == "ui-001" and example.proxy.rowCount() == 10
    example.filters.clear_filter()
    assert example.source.rowCount() == example.proxy.rowCount() == 20


def tree_example(window: MainWindow) -> None:
    assert "tree_table" in USAGE
    window.navigate("tree_table")
    QApplication.processEvents()
    example = window._page_cache["tree_table"].findChild(TreeExample)
    assert example.isVisible() and "1 / 4" in example.status.text()
    assert len(example.source._pending) == 3
    example.save_button.click()
    example.collapse_button.click()
    example.tree.sortByColumn(0, Qt.DescendingOrder)
    example.restore_button.click()
    QApplication.processEvents()
    assert example.tree.expansion_state(role=Qt.UserRole) == example._saved
    example.expand_button.click()
    QApplication.processEvents()
    assert not example.source._pending and "4 / 4" in example.status.text()
    parent = example.source.index(0, 0)
    child = example.source.index(0, 0, parent)
    example.tree.setCurrentIndex(child)
    assert example._path() == f"{parent.data()} / {child.data()}"
    example._copy.trigger()
    assert QApplication.clipboard().text() == example._path()
    window.navigate("tokens")
    window.navigate("tree_table")
    assert example.tree.isExpanded(parent)


def inspector_example(window: MainWindow) -> None:
    assert "data_inspector" in USAGE
    window.navigate("data_inspector")
    QApplication.processEvents()
    example = window._page_cache["data_inspector"].findChild(InspectorExample)
    grid = example.inspector.property_grid()
    assert not grid.set_value("code", "修改")
    assert grid.set_value("owner", "示例用户")
    assert grid.set_value("stage", "已完成")
    assert grid.set_value("options", '{"复查":true}')
    example.selector.set_current(1)
    assert grid.value("owner") != "示例用户"
    example.selector.set_current(0)
    assert grid.value("owner") == "示例用户"
    assert grid.value("stage") == "已完成"
    assert grid.value("options") == {"复查": True}
    example.preview_button.click()
    assert "示例用户" in example.preview.toPlainText()
    example.allow_export.click()
    assert not example.copy_button.isEnabled() and not example.preview_button.isEnabled()
    assert not example.preview.isVisible() and not example.preview.toPlainText()
    QApplication.clipboard().setText("无更改")
    example._copy()
    assert QApplication.clipboard().text() == "无更改"
    example.allow_export.click()
    example.copy_button.click()
    assert "示例用户" in QApplication.clipboard().text()


def property_example(window: MainWindow) -> None:
    assert "PropertyGrid" in USAGE["property_grid"]
    window.navigate("property_grid")
    QApplication.processEvents()
    example = window._page_cache["property_grid"].findChild(PropertyExample)
    grid = example.properties
    assert grid.isVisible() and grid.value("type") == "Button"
    assert not grid.set_value("type", "任意组件")
    grid.edit(grid.model().index(2, 1))
    editor = grid.findChild(QComboBox)
    assert editor is not None and editor.isVisible()
    editor.setCurrentText("虚线")
    QTest.keyClick(editor, Qt.Key_Return)
    QApplication.processEvents()
    assert example.preview.variant() == "dashed"
    assert grid.set_value("text", "提交") and example.preview.text() == "提交"
    assert grid.set_value("size", "大") and example.preview.size_name() == "lg"
    example.preview.click()
    assert "点击 1 次" in example.status.text()
    assert grid.set_value("enabled", False) and not example.preview.isEnabled()
    example.preview.click()
    assert "点击 1 次" in example.status.text()
    example.reset_button.click()
    assert example.preview.isEnabled() and example.preview.text() == "保存草稿"
    assert example.preview.variant() == "primary" and example.preview.size_name() == "md"
    assert "点击 0 次" in example.status.text()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.show()
    failures = []
    for name, callback in (
        ("主导航数据表格、筛选、校验、导出与切页取消", grid_example),
        ("独立筛选范围、结果数、无匹配与双向同步", filter_example),
        ("独立属性表的枚举编辑、只读、实时预览与重置", property_example),
        ("层级表格按需加载、展开恢复与路径复制", tree_example),
        ("属性编辑、切换记录、预览和宿主导出权限", inspector_example),
    ):
        try:
            callback(window)
        except Exception:
            traceback.print_exc()
            failures.append(name)
            print(f"[失败] {name}")
        else:
            print(f"[通过] {name}")
    window.close()
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
