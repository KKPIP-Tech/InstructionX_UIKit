# -*- coding: utf-8 -*-
"""ShortcutManager 绑定、冲突和生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import CommandRegistry, CommandSpec, ShortcutManager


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

    def binding_and_execution() -> None:
        host = QWidget()
        host.show()
        registry = CommandRegistry()
        calls = []
        registry.register(
            CommandSpec("save", "保存", shortcut="Ctrl+S"),
            lambda: calls.append("save"),
        )
        manager = ShortcutManager(host, registry)
        assert manager.shortcut("save") is not None
        manager.shortcut("save").activated.emit()
        assert calls == ["save"]
        manager.close()
        host.close()

    def conflicts_and_refresh() -> None:
        host = QWidget()
        registry = CommandRegistry()
        registry.register(CommandSpec("one", "一", shortcut="Ctrl+K"))
        manager = ShortcutManager(host, registry)
        conflicts = []
        manager.conflict_detected.connect(lambda key, ids: conflicts.append((key, ids)))
        registry.register(CommandSpec("two", "二", shortcut="ctrl+k"))
        assert manager.conflicts == {"ctrl+k": ("one", "two")}
        assert manager.shortcut("one") is None
        assert conflicts[-1] == ("ctrl+k", ("one", "two"))
        registry.unregister("two")
        assert manager.shortcut("one") is not None
        registry.set_enabled("one", False)
        assert manager.shortcut("one") is None
        registry.set_enabled("one", True)
        assert manager.shortcut("one") is not None
        manager.close()
        host.close()

    def invalid_inputs() -> None:
        try:
            ShortcutManager(object(), CommandRegistry())
        except TypeError:
            pass
        else:
            raise AssertionError("非法 host 未被拒绝")
        host = QWidget()
        try:
            ShortcutManager(host, object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法 registry 未被拒绝")
        host.close()

    check("快捷键绑定和命令执行", binding_and_execution)
    check("冲突诊断和注册表刷新", conflicts_and_refresh)
    check("非法 host 与 registry", invalid_inputs)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
