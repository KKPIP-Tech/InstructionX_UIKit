# -*- coding: utf-8 -*-
"""宿主无关的 UI 命令注册表。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeySequence

__all__ = ["CommandSpec", "CommandRegistry"]


@dataclass(frozen=True)
class CommandSpec:
    """命令元数据，执行回调由注册调用方提供。"""

    command_id: str
    title: str
    category: str = ""
    shortcut: str | None = None
    owner: str = "core"
    enabled: bool = True

    def __post_init__(self) -> None:
        command_id = str(self.command_id).strip()
        title = str(self.title).strip()
        category = str(self.category).strip()
        owner = str(self.owner).strip()
        shortcut = None if self.shortcut is None else str(self.shortcut).strip()
        if not command_id or not title or not owner:
            raise ValueError("命令 ID、标题和 owner 不能为空")
        if shortcut == "":
            shortcut = None
        object.__setattr__(self, "command_id", command_id)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "category", category)
        object.__setattr__(self, "shortcut", shortcut)
        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "enabled", bool(self.enabled))


@dataclass
class _CommandEntry:
    spec: CommandSpec
    callback: Callable[[], Any] | None


class CommandRegistry(QObject):
    """可注册、查询、执行和按 owner 清理命令的注册表。"""

    registered = Signal(str)
    unregistered = Signal(str)
    changed = Signal(str)
    executed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._entries: dict[str, _CommandEntry] = {}

    @property
    def command_ids(self) -> tuple[str, ...]:
        """按注册顺序返回命令 ID。"""
        return tuple(self._entries)

    @property
    def commands(self) -> tuple[CommandSpec, ...]:
        """返回命令元数据快照。"""
        return tuple(entry.spec for entry in self._entries.values())

    def register(
        self,
        spec: CommandSpec,
        callback: Callable[[], Any] | None = None,
    ) -> None:
        """注册命令和可选执行回调。"""
        if not isinstance(spec, CommandSpec):
            raise TypeError("spec 必须是 CommandSpec")
        if callback is not None and not callable(callback):
            raise TypeError("callback 必须可调用")
        if spec.command_id in self._entries:
            raise ValueError(f"命令 ID 已存在: {spec.command_id!r}")
        self._entries[spec.command_id] = _CommandEntry(spec, callback)
        self.registered.emit(spec.command_id)

    def command(self, command_id: str) -> CommandSpec | None:
        """按 ID 获取命令元数据。"""
        entry = self._entries.get(str(command_id))
        return entry.spec if entry is not None else None

    def set_enabled(self, command_id: str, enabled: bool) -> bool:
        """设置命令启用状态，命令不存在时返回 ``False``。"""
        key = str(command_id)
        entry = self._entries.get(key)
        if entry is None:
            return False
        enabled = bool(enabled)
        if entry.spec.enabled == enabled:
            return True
        entry.spec = replace(entry.spec, enabled=enabled)
        self.changed.emit(key)
        return True

    def execute(self, command_id: str) -> bool:
        """执行启用且有回调的命令，返回是否实际调用了回调。"""
        entry = self._entries.get(str(command_id))
        if entry is None or not entry.spec.enabled or entry.callback is None:
            return False
        entry.callback()
        self.executed.emit(entry.spec.command_id)
        return True

    def shortcut_conflicts(self) -> dict[str, tuple[str, ...]]:
        """按 Qt 解析后的完整按键序列分组，诊断键沿用首条命令的小写拼写。"""
        grouped: dict[str, list[str]] = {}
        labels: dict[str, str] = {}
        for entry in self._entries.values():
            shortcut = entry.spec.shortcut
            if not shortcut:
                continue
            sequence = QKeySequence(shortcut)
            key = shortcut.casefold()
            # Qt 会把不同的未知键都序列化为空串，仍按原拼写区分它们。
            if sequence.count() and all(
                sequence[i].key() != Qt.Key_unknown for i in range(sequence.count())
            ):
                key = sequence.toString(QKeySequence.PortableText).casefold()
            labels.setdefault(key, shortcut.casefold())
            grouped.setdefault(key, []).append(entry.spec.command_id)
        return {
            labels[key]: tuple(command_ids)
            for key, command_ids in grouped.items()
            if len(command_ids) > 1
        }

    def owner_command_ids(self, owner: str) -> tuple[str, ...]:
        """返回 owner 拥有的命令 ID。"""
        owner = str(owner)
        return tuple(
            command_id
            for command_id, entry in self._entries.items()
            if entry.spec.owner == owner
        )

    def unregister(self, command_id: str) -> bool:
        """移除命令，重复移除安全返回 ``False``。"""
        key = str(command_id)
        if self._entries.pop(key, None) is None:
            return False
        self.unregistered.emit(key)
        return True

    def clear_owner(self, owner: str) -> tuple[str, ...]:
        """清理 owner 的全部命令，重复调用保持幂等。"""
        command_ids = self.owner_command_ids(owner)
        for command_id in command_ids:
            self.unregister(command_id)
        return command_ids
