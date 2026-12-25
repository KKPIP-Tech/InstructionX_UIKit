# -*- coding: utf-8 -*-
"""PropertyGrid 属性条目、编辑和空态测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from datetime import date, datetime, time
from enum import Enum

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, QDateTime, QTime, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components.property_grid import (
    PropertyEditorSpec,
    PropertyEntry,
    PropertyGrid,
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

    def model_roles_and_values() -> None:
        grid = PropertyGrid(
            [
                PropertyEntry("name", "名称", "文档", group="基本"),
                PropertyEntry("count", "数量", 3),
                PropertyEntry("ratio", "比例", 1.5),
                PropertyEntry("enabled", "启用", True),
                PropertyEntry("locked", "锁定", True, editable=False),
            ]
        )
        model = grid.model()
        assert model.rowCount() == 5
        assert model.columnCount() == 2
        assert model.headerData(0, Qt.Horizontal) == "属性"
        assert model.data(model.index(0, 0)) == "基本 / 名称"
        assert model.data(model.index(3, 1), Qt.CheckStateRole) == Qt.Checked
        assert not bool(model.flags(model.index(4, 1)) & Qt.ItemIsEditable)
        assert grid.value("name") == "文档"
        assert grid.value("missing") is None

    def edits_and_signal() -> None:
        grid = PropertyGrid({"count": 3, "enabled": True, "label": "旧"})
        changes = []
        grid.property_changed.connect(lambda key, value: changes.append((key, value)))
        assert grid.set_value("count", "8")
        assert grid.value("count") == 8
        assert grid.set_value("enabled", False)
        assert grid.value("enabled") is False
        assert grid.set_value("label", 42)
        assert grid.value("label") == "42"
        assert not grid.set_value("missing", "值")
        assert changes == [("count", 8), ("enabled", False), ("label", "42")]

        enabled_index = grid.model().index(1, 1)
        assert grid.model().setData(enabled_index, Qt.Checked, Qt.CheckStateRole)
        assert grid.value("enabled") is True

    def empty_and_validation() -> None:
        grid = PropertyGrid(empty_text="没有属性")
        assert grid.model().rowCount() == 0
        assert grid.empty_text() == "没有属性"
        grid.set_entries([])
        assert grid.model().rowCount() == 0
        try:
            grid.set_entries([PropertyEntry("same", "一"), PropertyEntry("same", "二")])
        except ValueError:
            pass
        else:
            raise AssertionError("重复属性 ID 未被拒绝")
        try:
            grid.set_entries([object()])
        except TypeError:
            pass
        else:
            raise AssertionError("非法属性条目未被拒绝")
        try:
            PropertyEntry("", "空")
        except ValueError:
            pass
        else:
            raise AssertionError("空属性 ID 未被拒绝")

    def typed_editors_and_custom_factory() -> None:
        class Mode(Enum):
            BASIC = "基础"
            ADVANCED = "高级"

        custom_spec = PropertyEditorSpec.custom(
            lambda parent: QLineEdit(parent),
            get_value=lambda editor: editor.text(),
            set_value=lambda editor, value: editor.setText(str(value)),
        )
        grid = PropertyGrid([
            PropertyEntry("mode", "模式", Mode.BASIC),
            PropertyEntry("day", "日期", date(2026, 1, 2)),
            PropertyEntry("clock", "时间", time(3, 4, 5)),
            PropertyEntry("stamp", "时间戳", datetime(2026, 1, 2, 3, 4, 5)),
            PropertyEntry("qt_day", "Qt 日期", QDate(2026, 1, 2)),
            PropertyEntry("qt_clock", "Qt 时间", QTime(3, 4, 5)),
            PropertyEntry("qt_stamp", "Qt 时间戳", QDateTime(2026, 1, 2, 3, 4, 5)),
            PropertyEntry("color", "颜色", QColor("#123456")),
            PropertyEntry("data", "结构化", {"enabled": True}),
            PropertyEntry("path", "文件", "", editor="file"),
            PropertyEntry("custom", "自定义", "旧", editor=custom_spec),
        ])
        delegate = grid.itemDelegate()
        expected = {
            0: "QComboBox", 1: "QDateEdit", 2: "QTimeEdit",
            3: "QDateTimeEdit", 4: "QDateEdit", 5: "QTimeEdit",
            6: "QDateTimeEdit", 7: "ColorPicker", 8: "QPlainTextEdit",
            9: "_PathEditor", 10: "QLineEdit",
        }
        for row, class_name in expected.items():
            index = grid.model().index(row, 1)
            editor = delegate.createEditor(grid, None, index)
            assert type(editor).__name__ == class_name
            delegate.setEditorData(editor, index)
            delegate.setModelData(editor, grid.model(), index)
        assert grid.value("mode") is Mode.BASIC
        assert grid.value("day") == date(2026, 1, 2)
        assert grid.value("clock") == time(3, 4, 5)
        assert grid.value("stamp") == datetime(2026, 1, 2, 3, 4, 5)
        assert grid.value("color").name() == "#123456"
        assert grid.value("data") == {"enabled": True}
        assert grid.value("custom") == "旧"
        assert PropertyEntry("enum", "枚举", Mode.BASIC, editor="enum").editor.kind == "enum"
        try:
            PropertyEditorSpec("unknown")
        except ValueError:
            pass
        else:
            raise AssertionError("未知属性编辑器类型未被拒绝")

        explicit = PropertyGrid([
            PropertyEntry("day", "日期", None, editor="date"),
            PropertyEntry("color", "颜色", "", editor="color"),
            PropertyEntry("count", "数量", "", editor="integer"),
            PropertyEntry("data", "结构", {}, editor="structured"),
        ])
        assert explicit.set_value("day", "2026-12-18")
        assert explicit.value("day") == date(2026, 12, 18)
        assert explicit.set_value("color", "#123456")
        assert explicit.value("color").name() == "#123456"
        assert explicit.set_value("count", "4")
        assert explicit.value("count") == 4
        assert explicit.set_value("data", '{"a": 1}')
        assert explicit.value("data") == {"a": 1}
        assert not explicit.set_value("day", "invalid-date")
        assert not explicit.set_value("color", "invalid-color")
        assert not explicit.set_value("data", "invalid-json")

    check("模型角色和属性值", model_roles_and_values)
    check("编辑和变更信号", edits_and_signal)
    check("空态和参数校验", empty_and_validation)
    check("多类型编辑器和自定义工厂", typed_editors_and_custom_factory)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
