# -*- coding: utf-8 -*-
"""从命令注册表、冲突信号和 Qt 解析后的绑定共同回读，区分语义等价与大小写。"""

from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit import CommandRegistry, CommandSpec, ShortcutManager
from tests.formal.protocol import Scenario
from tests.perf.qt_workspace import dispose

TEXT = ("Ctrl+Shift+K", "ctrl+shift+k", "Shift+Ctrl+K", "Alt+Shift+K", "CTRL+SHIFT+K")


def samples():
    yield Scenario("手动调整修饰键书写顺序", [[0, 2], [1], [4], [2]], "equivalent_shortcuts")
    yield Scenario("按反方向注册，禁用后重新启用", [[2, 1], [1], [3, 0], [3, 1], [2]],
                   "equivalent_shortcuts")
    yield Scenario("不同修饰键独立", [[2, 3], [1], [3, 0], [2], [3, 1], [1]])
    yield Scenario("重复删除已注销命令后重装", [[0, 4], [1], [2], [2], [1], [4], [2]])
    yield Scenario("完全相同的倒序拼写", [[2, 2], [1], [3, 0], [3, 1], [2]])


def observe(events):
    a, b = (TEXT[k] for k in events[0])
    left, right = QKeySequence(a), QKeySequence(b)
    assert left.count() == right.count() == 1 and left.toString() and right.toString()
    host = QWidget()
    registry = CommandRegistry()
    manager = ShortcutManager(host, registry)
    try:
        report = QSignalSpy(manager.conflict_detected)
        results = []
        for row in [None, *events[1:]]:
            before = report.count()
            match row:
                case None:
                    registry.register(CommandSpec("a", "第一条", shortcut=a))
                case [1]:
                    registry.register(CommandSpec("b", "第二条", shortcut=b))
                case [2]:
                    existed = registry.command("b") is not None
                    assert registry.unregister("b") == existed
                case [3, value] if value in (0, 1):
                    assert registry.set_enabled("a", bool(value))
                case [4]:
                    assert manager.refresh() == manager.conflicts
                case _:
                    raise ValueError(f"未知快捷键操作 {row}")
            found = manager.conflicts
            assert found == registry.shortcut_conflicts()
            if found:
                assert list(found.values()) == [("a", "b")]
                assert report.count() and list(report.at(report.count() - 1)[1]) == ["a", "b"]
                if row in ([1], [4]):
                    assert report.count() == before + 1
            else:
                assert report.count() == before
            first, second = manager.shortcut("a"), manager.shortcut("b")
            for actual, expected in ((first, left), (second, right)):
                if actual is not None:
                    assert actual.isEnabled() and actual.key() == expected
            same = registry.command("b") is not None and left == right
            results.append([int(first is not None), int(second is not None), int(bool(found)),
                            int(same), int(registry.command("a").enabled)])
        return results
    finally:
        manager.close()
        dispose(host)


def violation(observed):
    problem = False
    for a, b, conflict, same, enabled in observed:
        assert not a or enabled
        if same and (a, b, conflict) != (0, 0, 1):
            assert (a, b, conflict) == (enabled, 1, 0)
            problem = True
        if not same:
            assert a == enabled and not conflict
    return "equivalent_shortcuts" if problem else ""
