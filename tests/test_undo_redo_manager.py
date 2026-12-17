# -*- coding: utf-8 -*-
"""通用撤销／重做命令栈测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import UndoRedoCommand, UndoRedoManager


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
    QCoreApplication.instance() or QCoreApplication([])

    def execute_undo_redo_and_branch() -> None:
        state: list[str] = []
        manager = UndoRedoManager(limit=3)
        history: list[tuple[bool, bool]] = []
        manager.history_changed.connect(lambda undo, redo: history.append((undo, redo)))
        manager.execute(
            UndoRedoCommand(
                "加入 A",
                lambda: state.remove("A"),
                lambda: state.append("A"),
            )
        )
        assert state == ["A"]
        assert manager.can_undo and not manager.can_redo
        assert manager.undo_title() == "加入 A"
        assert manager.undo()
        assert state == []
        assert manager.redo()
        assert state == ["A"]
        assert manager.undo()
        manager.execute(
            UndoRedoCommand(
                "加入 B",
                lambda: state.remove("B"),
                lambda: state.append("B"),
            )
        )
        assert state == ["B"]
        assert not manager.can_redo
        assert manager.undo_count == 1
        assert history
        manager.clear()
        assert manager.undo() is False

    def record_limit_and_failures() -> None:
        state: list[int] = []
        manager = UndoRedoManager(limit=2)
        for value in (1, 2, 3):
            state.append(value)
            manager.record(
                UndoRedoCommand(
                    f"加入 {value}",
                    lambda value=value: state.remove(value),
                    lambda value=value: state.append(value),
                )
            )
        assert manager.undo_count == 2
        assert manager.undo_title() == "加入 3"
        assert manager.undo()
        assert manager.undo()
        assert state == [1]
        assert manager.undo() is False

        failed = UndoRedoManager()
        try:
            failed.execute(
                UndoRedoCommand("失败", lambda: None, lambda: (_ for _ in ()).throw(RuntimeError("x")))
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("失败命令未抛出异常")
        assert failed.undo_count == 0
        for invalid in (0, -1, True, "2"):
            try:
                failed.set_limit(invalid)
            except (TypeError, ValueError):
                pass
            else:
                raise AssertionError("非法容量未被拒绝")
        for invalid in (None, object()):
            try:
                failed.execute(invalid)
            except TypeError:
                pass
            else:
                raise AssertionError("非法命令未被拒绝")

    check("执行、撤销、重做和新分支", execute_undo_redo_and_branch)
    check("登记、容量边界和异常保持历史", record_limit_and_failures)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
