# -*- coding: utf-8 -*-
"""CommandRegistry 命令契约、执行和 owner 清理测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import CommandRegistry, CommandSpec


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
    def registration_and_execution() -> None:
        calls = []
        registry = CommandRegistry()
        registry.register(
            CommandSpec(
                "save",
                "保存",
                category="文件",
                shortcut="Ctrl+S",
                owner="editor",
            ),
            lambda: calls.append("save"),
        )
        executed = []
        registry.executed.connect(executed.append)
        changed = []
        registry.changed.connect(changed.append)
        assert registry.command_ids == ("save",)
        assert registry.execute("save")
        assert calls == ["save"] and executed == ["save"]
        assert registry.set_enabled("save", False)
        assert changed == ["save"]
        assert registry.set_enabled("save", False)
        assert changed == ["save"]
        assert not registry.execute("save")
        assert registry.set_enabled("missing", True) is False

    def conflicts_and_cleanup() -> None:
        registry = CommandRegistry()
        registry.register(CommandSpec("one", "一", shortcut="Ctrl+K", owner="a"))
        registry.register(CommandSpec("two", "二", shortcut="ctrl+k", owner="a"))
        registry.register(CommandSpec("three", "三", owner="b"))
        assert registry.shortcut_conflicts() == {"ctrl+k": ("one", "two")}
        assert registry.owner_command_ids("a") == ("one", "two")
        assert registry.clear_owner("a") == ("one", "two")
        assert registry.clear_owner("a") == ()
        assert registry.command_ids == ("three",)

    def invalid_inputs_expected() -> None:
        for args in (("", "标题"), ("id", "")):
            try:
                CommandSpec(*args)
            except ValueError:
                continue
            raise AssertionError("非法命令规格未被拒绝")
        registry = CommandRegistry()
        try:
            registry.register(CommandSpec("id", "标题"), callback=object())
        except TypeError:
            return
        raise AssertionError("不可调用回调未被拒绝")

    check("命令注册、执行和启用状态", registration_and_execution)
    check("快捷键冲突和 owner 清理", conflicts_and_cleanup)
    check("非法命令输入", invalid_inputs_expected)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
