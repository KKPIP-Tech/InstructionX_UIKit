# -*- coding: utf-8 -*-
"""宿主可复用的撤销／重做命令栈。

``UndoRedoManager`` 只管理命令顺序和有限容量，不持有业务模型，也不解析
业务数据。命令的实际状态变更由调用方提供的 ``undo``／``redo`` 回调完成，
因此同一套接口可以用于编辑器、图表配置或节点图等不同宿主。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

__all__ = ["UndoRedoCommand", "UndoRedoManager"]


Callback = Callable[[], None]


@dataclass(frozen=True)
class UndoRedoCommand:
    """一条由宿主提供实际变更回调的撤销／重做命令。"""

    title: str
    undo: Callback
    redo: Callback

    def __post_init__(self) -> None:
        title = str(self.title).strip()
        if not title:
            raise ValueError("命令标题不能为空")
        if not callable(self.undo) or not callable(self.redo):
            raise TypeError("undo 和 redo 必须是可调用对象")
        object.__setattr__(self, "title", title)


class UndoRedoManager(QObject):
    """管理有界撤销／重做历史的通用 QObject。

    ``execute`` 适用于状态尚未应用的命令，会先执行 ``redo`` 再加入历史。
    ``record`` 适用于调用方已经完成状态变更的命令，只登记对应的回调。
    回调异常会原样抛出，失败的命令不会改变历史栈。
    """

    history_changed = Signal(bool, bool)

    def __init__(self, parent: QObject | None = None, *, limit: int = 100) -> None:
        super().__init__(parent)
        self._limit = self._validate_limit(limit)
        self._undo_stack: list[UndoRedoCommand] = []
        self._redo_stack: list[UndoRedoCommand] = []

    @property
    def limit(self) -> int:
        """返回历史栈最大容量。"""
        return self._limit

    def set_limit(self, limit: int) -> None:
        """设置历史栈最大容量，并丢弃最旧的超额命令。"""
        self._limit = self._validate_limit(limit)
        self._trim(self._undo_stack)
        self._trim(self._redo_stack)
        self._emit_history_changed()

    @property
    def can_undo(self) -> bool:
        """返回当前是否存在可撤销命令。"""
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        """返回当前是否存在可重做命令。"""
        return bool(self._redo_stack)

    @property
    def undo_count(self) -> int:
        """返回可撤销命令数量。"""
        return len(self._undo_stack)

    @property
    def redo_count(self) -> int:
        """返回可重做命令数量。"""
        return len(self._redo_stack)

    def execute(self, command: UndoRedoCommand) -> None:
        """执行并登记一条新命令，成功后清空重做历史。"""
        self._validate_command(command)
        command.redo()
        self._append(command)

    def record(self, command: UndoRedoCommand) -> None:
        """登记一条已经由调用方执行完成的命令。"""
        self._validate_command(command)
        self._append(command)

    def undo(self) -> bool:
        """撤销最近命令，回调失败时保留原历史并重新抛出异常。"""
        if not self._undo_stack:
            return False
        command = self._undo_stack[-1]
        command.undo()
        self._undo_stack.pop()
        self._redo_stack.append(command)
        # 缩容后两侧可同时有记录，优先保留距当前位置最近的重做命令。
        self._trim(self._redo_stack)
        self._emit_history_changed()
        return True

    def redo(self) -> bool:
        """重做最近撤销的命令，回调失败时保留原历史并重新抛出异常。"""
        if not self._redo_stack:
            return False
        command = self._redo_stack[-1]
        command.redo()
        self._redo_stack.pop()
        self._undo_stack.append(command)
        self._trim(self._undo_stack)
        self._emit_history_changed()
        return True

    def clear(self) -> None:
        """清空撤销和重做历史。"""
        if not self._undo_stack and not self._redo_stack:
            return
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._emit_history_changed()

    def undo_title(self) -> str | None:
        """返回最近可撤销命令标题。"""
        return self._undo_stack[-1].title if self._undo_stack else None

    def redo_title(self) -> str | None:
        """返回最近可重做命令标题。"""
        return self._redo_stack[-1].title if self._redo_stack else None

    def _append(self, command: UndoRedoCommand) -> None:
        self._undo_stack.append(command)
        self._trim(self._undo_stack)
        self._redo_stack.clear()
        self._emit_history_changed()

    def _emit_history_changed(self) -> None:
        self.history_changed.emit(self.can_undo, self.can_redo)

    def _trim(self, stack: list[UndoRedoCommand]) -> None:
        overflow = len(stack) - self._limit
        if overflow > 0:
            del stack[:overflow]

    @staticmethod
    def _validate_limit(limit: int) -> int:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise TypeError("limit 必须是正整数")
        if limit <= 0:
            raise ValueError("limit 必须大于 0")
        return limit

    @staticmethod
    def _validate_command(command: UndoRedoCommand) -> None:
        if not isinstance(command, UndoRedoCommand):
            raise TypeError("command 必须是 UndoRedoCommand")
