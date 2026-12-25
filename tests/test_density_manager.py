# -*- coding: utf-8 -*-
"""统一 Compact、Standard、Touch 密度契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QMenu, QTableView, QToolButton, QVBoxLayout, QWidget,
)
from shiboken6 import delete

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DENSITY_PROFILES, DensityManager, ThemeManager, components
from InstructionX_UIKit.theme import T
from InstructionX_UIKit.components._mixin import SizeMixin
from InstructionX_UIKit.components import (
    AutoComplete, Button, Cascader, CheckBox, ColorPicker, ComboBox, DataGrid, DatePicker,
    DoubleSpinBox, IconButton, LineEdit, NavMenu, Pagination, RadioButton,
    PropertyGrid, Rating, SegmentedControl,
    Slider, SpinBox, Switch, Table, TimePicker, TreeTable,
)


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)

    def profiles_and_widget_tree() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        button = Button("动作")
        grid = DataGrid()
        layout.addWidget(button)
        layout.addWidget(grid)
        manager = DensityManager(root)
        changes: list[str] = []
        manager.density_changed.connect(changes.append)
        manager.set_density("compact")
        assert manager.density == "compact"
        assert manager.spec == DENSITY_PROFILES["compact"]
        assert button.property("density") == "compact"
        assert button.size_name() == "sm"
        assert grid.verticalHeader().defaultSectionSize() == 22
        manager.set_density("touch")
        assert manager.density == "touch"
        assert button.size_name() == "lg"
        assert button.minimumHeight() >= 44
        assert grid.verticalHeader().defaultSectionSize() == 44
        manager.set_density("standard")
        assert button.size_name() == "md"
        assert changes == ["compact", "touch", "standard"]
        manager.apply("touch")
        assert manager.density == "touch"
        assert changes == ["compact", "touch", "standard", "touch"]
        manager.apply()
        assert manager.density == "touch"
        root.close()

    def fixed_table_rows() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        model = QStandardItemModel(3, 2, root)
        grid = DataGrid(model=model, parent=root)
        grid.set_frozen_columns([0])
        table = Table(parent=root)
        table.setColumnCount(1)
        table.setRowCount(2)
        properties = PropertyGrid({"name": "示例"}, parent=root)
        host = QTableView(root)
        host.setModel(model)
        host.verticalHeader().setMinimumSectionSize(31)
        for view in (grid, table, properties, host):
            layout.addWidget(view)
        root.resize(640, 720)
        root.show()
        try:
            manager = DensityManager(root)
            for mode in ("compact", "touch", "standard", "compact"):
                manager.apply(mode)
                app.processEvents()
                height = DENSITY_PROFILES[mode].row_height
                for view in (grid, grid._frozen_view, table, properties):
                    assert view.verticalHeader().defaultSectionSize() == height
                    assert view.rowHeight(0) == height, (mode, type(view), view.rowHeight(0))
                assert host.verticalHeader().minimumSectionSize() == 31
                assert host.rowHeight(0) == max(31, height)
            for view in (grid, table):
                view.set_row_height(1)
                assert view.rowHeight(0) == view.row_height() == 16
            assert grid._frozen_view.rowHeight(0) == 16
        finally:
            root.close()

    def measured_heights() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        check_box, radio = CheckBox("复选"), RadioButton("单选")
        picker = ColorPicker()
        switch = Switch()
        controls = [
            Button("动作"), IconButton(text="+", shape="circle"), LineEdit(),
            switch, SegmentedControl(["甲", "乙"]), Slider(), check_box,
            ComboBox(), DatePicker(), TimePicker(), DoubleSpinBox(), SpinBox(),
            radio, Rating(), picker, Cascader(), AutoComplete(),
        ]
        public = {cls for name, cls in vars(components).items()
                  if not name.startswith("_") and isinstance(cls, type)
                  and issubclass(cls, SizeMixin)}
        tested = {type(widget) for widget in controls}
        assert tested == public, ("统一尺寸测试与公开控件不一致", public ^ tested)
        for widget in controls:
            layout.addWidget(widget)
        grid, tree = DataGrid(parent=root), TreeTable(parent=root)
        model = QStandardItemModel(2, 2, root)
        for view in (grid, tree):
            view.setModel(model)
            layout.addWidget(view)
        root.show()
        manager = DensityManager(root)
        changes = []
        manager.density_changed.connect(changes.append)
        names = ["compact", "touch", "standard", "touch", "compact"]
        try:
            for name in names:
                manager.set_density(name)
                manager.set_density(name)
                manager.apply(name)
                height = manager.spec.control_height
                for theme in ("light", "dark"):
                    ThemeManager.instance().set_mode(theme)
                    app.processEvents()
                    for widget in controls:
                        assert widget.height() == height, (
                            type(widget).__name__, name, theme, widget.height()
                        )
                    assert picker._swatch.height() == height
                    assert controls[1].width() == height
                    inset = int(T("space.05"))
                    diameter = height - 2 * inset
                    assert switch.width() - 2 * inset == 2 * diameter, (
                        "开关手柄行程须等于直径", name, theme, switch.size()
                    )
                    assert switch.sizeHint() == switch.size()
                    assert grid.row_height() == tree.row_height() == height
                    assert grid.rowHeight(0) == height, grid.rowHeight(0)
                    assert tree.visualRect(model.index(0, 0)).height() == height
                if name == "touch":
                    for widget in (check_box, radio):
                        widget.setChecked(False)
                        QTest.mouseClick(widget, Qt.LeftButton, pos=QPoint(4, 2))
                        assert widget.isChecked(), type(widget).__name__
            assert changes == names, changes
            switch.set_size("lg")
            assert (switch.width(), switch.height()) == (64, 34)
        finally:
            root.close()
            ThemeManager.instance().set_mode("light")

    def navigation_targets() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        nav = NavMenu(root)
        nav.add_item("entry", "入口", group="类别")
        pager = Pagination(total=300, parent=root)
        pager.set_size("lg")
        layout.addWidget(nav)
        layout.addWidget(pager)
        menu = QMenu(root)
        action = menu.addAction("选择")
        menu.addSeparator()
        menu.addAction("预览")
        root.show()
        manager = DensityManager(root)
        try:
            for name in ("touch", "compact", "standard", "touch"):
                manager.apply(name)
                height = manager.spec.row_height
                for mode in ("dark", "light"):
                    ThemeManager.instance().set_mode(mode)
                    app.processEvents()
                    assert nav._items["entry"].height() == height
                    assert nav._groups["类别"]["header"].height() == height
                    assert menu.actionGeometry(action).height() >= height
                    buttons = [button for button in pager.findChildren(QToolButton)
                               if button.isVisible()]
                    assert len(buttons) >= 3
                    assert all(b.width() == b.height() == height for b in buttons)
                pager.set_current(10)
                app.processEvents()
                assert pager._next_btn.height() == height
        finally:
            root.close()
            ThemeManager.instance().set_mode("light")

    def rescan_and_host_boundary() -> None:
        class Host(QWidget):
            def set_size(self, count):
                raise AssertionError("不应调用宿主同名方法")

        root = Host()
        manager = DensityManager(root)
        manager.set_density("touch")
        for _ in range(12):
            button = Button("新增", parent=root)
            manager.apply("touch")
            assert button.minimumHeight() >= 44
            delete(button)
        manager.apply("compact")
        root.close()

    def invalid_root_and_density() -> None:
        try:
            DensityManager(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法根控件未被拒绝")
        root = QWidget()
        manager = DensityManager(root)
        for value in ("", "desktop", None):
            try:
                manager.set_density(value)
            except ValueError:
                pass
            else:
                raise AssertionError(f"非法密度未被拒绝: {value!r}")
        root.close()

    check("密度档位和 QWidget 树应用", profiles_and_widget_tree)
    check("组件表格与冻结列行高一致，保留宿主表格的最小行高", fixed_table_rows)
    check("亮暗切换后十六种输入控件与数据视图实测高度、触控点击", measured_heights)
    check("重扫新增和已销毁控件，不触发宿主业务方法", rescan_and_host_boundary)
    check("大号切触控、导航分组、菜单与分页点击区域匹配档位", navigation_targets)
    check("密度管理器参数校验", invalid_root_and_density)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
