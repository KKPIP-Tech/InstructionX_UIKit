# -*- coding: utf-8 -*-
"""PropertyGrid 属性条目、编辑和空态测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components.property_grid import PropertyEntry, PropertyGrid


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

    check("模型角色和属性值", model_roles_and_values)
    check("编辑和变更信号", edits_and_signal)
    check("空态和参数校验", empty_and_validation)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
