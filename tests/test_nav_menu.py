# -*- coding: utf-8 -*-
"""NavMenu 导航项增删、选中和启用状态测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components import NavMenu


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

    def add_select_and_remove() -> None:
        menu = NavMenu()
        changes: list[str] = []
        added: list[str] = []
        removed: list[str] = []
        menu.currentChanged.connect(changes.append)
        menu.item_added.connect(added.append)
        menu.item_removed.connect(removed.append)
        menu.add_group("工作区")
        menu.add_item("home", "首页", group="工作区")
        menu.add_item("settings", "设置")
        assert menu.item_ids == ("home", "settings")
        assert added == ["home", "settings"]
        menu.set_current("home")
        assert menu.current() == "home"
        assert changes == ["home"]
        assert menu.remove_item("home")
        assert menu.item_ids == ("settings",)
        assert menu.current() is None
        assert changes == ["home", ""]
        assert removed == ["home"]
        assert not menu.remove_item("missing")
        assert menu.remove_item("settings")
        assert menu.item_ids == ()

    def enabled_and_invalid_inputs() -> None:
        menu = NavMenu()
        changes = []
        menu.currentChanged.connect(changes.append)
        menu.add_item("disabled", "禁用", enabled=False)
        menu.show()
        app.processEvents()
        button = menu._items["disabled"]
        assert not menu.item_enabled("disabled")
        QTest.mouseClick(button, Qt.LeftButton)
        menu.set_current("disabled")
        assert menu.current() is None and changes == []
        menu.set_item_enabled("disabled", True)
        assert menu.item_enabled("disabled")
        QTest.mouseClick(button, Qt.LeftButton)
        assert menu.current() == "disabled"
        menu.set_item_enabled("disabled", False)
        menu.set_item_enabled("disabled", False)
        assert menu.current() is None
        assert changes == ["disabled", ""]
        menu.set_item_enabled("disabled", True)
        QTest.keyClick(button, Qt.Key_Space)
        assert changes == ["disabled", "", "disabled"]
        menu.close()
        try:
            menu.add_item("", "空")
        except ValueError:
            pass
        else:
            raise AssertionError("空导航 key 未被拒绝")
        try:
            menu.add_item("disabled", "重复")
        except ValueError:
            pass
        else:
            raise AssertionError("重复导航 key 未被拒绝")
        try:
            menu.set_current("missing")
        except KeyError:
            pass
        else:
            raise AssertionError("未知导航 key 未被拒绝")

    check("导航项添加、选中和移除", add_select_and_remove)
    check("启用状态和非法参数", enabled_and_invalid_inputs)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
