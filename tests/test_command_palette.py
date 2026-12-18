# -*- coding: utf-8 -*-
"""CommandPalette 搜索、执行和动态注册测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import CommandPalette, CommandRegistry, CommandSpec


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

    def search_and_execute() -> None:
        host = QWidget()
        host.show()
        registry = CommandRegistry()
        calls = []
        registry.register(
            CommandSpec("save", "保存", category="文件", shortcut="Ctrl+S"),
            lambda: calls.append("save"),
        )
        registry.register(
            CommandSpec("close", "关闭", category="文件", enabled=False),
            lambda: calls.append("close"),
        )
        palette = CommandPalette(registry, host)
        palette.open_palette()
        app.processEvents()
        assert palette.visible_command_ids() == ("save", "close")
        disabled_item = palette.results_view().item(1)
        assert not bool(disabled_item.flags() & Qt.ItemIsEnabled)
        palette.search_input().setText("保存")
        app.processEvents()
        assert palette.visible_command_ids() == ("save",)
        palette.results_view().setCurrentRow(0)
        palette.search_input().returnPressed.emit()
        app.processEvents()
        assert calls == ["save"]
        palette.close()
        host.close()

    def dynamic_registry_and_invalid_input() -> None:
        host = QWidget()
        registry = CommandRegistry()
        registry.register(CommandSpec("one", "一"))
        palette = CommandPalette(registry, host)
        palette.search_input().clear()
        registry.register(CommandSpec("two", "二"))
        assert palette.visible_command_ids() == ("one", "two")
        registry.set_enabled("one", False)
        assert not bool(palette.results_view().item(0).flags() & Qt.ItemIsEnabled)
        registry.set_enabled("one", True)
        assert bool(palette.results_view().item(0).flags() & Qt.ItemIsEnabled)
        try:
            palette.set_registry(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法 registry 未被拒绝")
        palette.close()
        host.close()

    def keyboard_and_selection() -> None:
        host = QWidget()
        host.show()
        registry = CommandRegistry(host)
        calls = []
        for index in range(4):
            key = f"cmd.{index}"
            registry.register(CommandSpec(key, "同名指令", category="文件", enabled=index != 1),
                              lambda name=key: calls.append(name))
        palette = CommandPalette(registry, host)
        palette.open_palette()
        app.processEvents()
        search = palette.search_input()
        results = palette.results_view()
        assert results.currentRow() == 0
        QTest.keyClick(search, Qt.Key_Down)
        assert results.currentRow() == 2 and palette.focusWidget() is search
        QTest.keyClick(search, Qt.Key_Down)
        QTest.keyClick(search, Qt.Key_Down)
        assert results.currentRow() == 3
        QTest.keyClick(search, Qt.Key_Up)
        assert results.currentRow() == 2
        registry.unregister("cmd.0")
        assert results.currentItem().data(Qt.UserRole) == "cmd.2"
        search.setText("文件")
        assert results.currentItem().data(Qt.UserRole) == "cmd.2"
        registry.set_enabled("cmd.2", False)
        assert results.currentItem().data(Qt.UserRole) == "cmd.3"
        registry.set_enabled("cmd.3", False)
        assert results.currentRow() == -1
        QTest.keyClick(search, Qt.Key_Return)
        assert not calls and palette.isVisible()
        search.setText("找不到此项")
        QTest.keyClick(search, Qt.Key_Up)
        QTest.keyClick(search, Qt.Key_Return)
        assert results.count() == 0 and not calls
        registry.set_enabled("cmd.3", True)
        search.clear()
        QTest.keyClick(search, Qt.Key_Return)
        assert calls == ["cmd.3"] and not palette.isVisible()
        palette.open_palette()
        QTest.keyClick(search, Qt.Key_Escape)
        assert calls == ["cmd.3"] and not palette.isVisible()
        host.close()

    def invalid_registry() -> None:
        try:
            CommandPalette(object())
        except TypeError:
            return
        raise AssertionError("构造时未拒绝非法 registry")

    check("搜索、禁用状态和命令执行", search_and_execute)
    check("方向键跳过禁用项，同名命令按标识保持选中，无结果不执行", keyboard_and_selection)
    check("注册表动态更新和更换校验", dynamic_registry_and_invalid_input)
    check("构造参数校验", invalid_registry)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
