# -*- coding: utf-8 -*-
"""把命令注册表绑定到 QWidget 宿主的快捷键管理器。"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from .commands import CommandRegistry

__all__ = ["ShortcutManager"]


class ShortcutManager(QObject):
    """管理命令快捷键绑定并诊断冲突。

    冲突快捷键不会绑定到任意一个命令，避免注册顺序改变用户行为。命令的
    启用状态和执行回调仍由 ``CommandRegistry`` 管理。
    """

    shortcut_added = Signal(str)
    shortcut_removed = Signal(str)
    conflict_detected = Signal(str, object)

    def __init__(
        self,
        host: QWidget,
        registry: CommandRegistry,
        parent=None,
    ) -> None:
        if not isinstance(host, QWidget):
            raise TypeError("ShortcutManager 的 host 必须是 QWidget")
        if not isinstance(registry, CommandRegistry):
            raise TypeError("ShortcutManager 的 registry 必须是 CommandRegistry")
        super().__init__(parent or host)
        self._host = host
        self._registry = registry
        self._shortcuts = {}
        self._conflicts: dict[str, tuple[str, ...]] = {}
        registry.registered.connect(self._on_registry_changed)
        registry.unregistered.connect(self._on_registry_changed)
        registry.changed.connect(self._on_registry_changed)
        self.refresh()

    @property
    def host(self) -> QWidget:
        return self._host

    @property
    def conflicts(self) -> dict[str, tuple[str, ...]]:
        """返回当前冲突快捷键快照。"""
        return dict(self._conflicts)

    def shortcut(self, command_id: str) -> QShortcut | None:
        """返回已绑定命令的 QShortcut。"""
        return self._shortcuts.get(str(command_id))

    def refresh(self) -> dict[str, tuple[str, ...]]:
        """重建全部快捷键绑定并返回冲突诊断。"""
        self._clear_shortcuts()
        self._conflicts = self._registry.shortcut_conflicts()
        for shortcut, command_ids in self._conflicts.items():
            self.conflict_detected.emit(shortcut, command_ids)

        blocked = {key for ids in self._conflicts.values() for key in ids}
        for spec in self._registry.commands:
            if (
                not spec.enabled
                or not spec.shortcut
                or spec.command_id in blocked
            ):
                continue
            shortcut = QShortcut(QKeySequence(spec.shortcut), self._host)
            shortcut.setContext(Qt.WindowShortcut)
            command_id = spec.command_id
            shortcut.activated.connect(
                lambda command_id=command_id: self._registry.execute(command_id)
            )
            self._shortcuts[command_id] = shortcut
            self.shortcut_added.emit(command_id)
        return dict(self._conflicts)

    def close(self) -> None:
        """解除全部快捷键和注册表监听。"""
        try:
            self._registry.registered.disconnect(self._on_registry_changed)
            self._registry.unregistered.disconnect(self._on_registry_changed)
            self._registry.changed.disconnect(self._on_registry_changed)
        except (RuntimeError, TypeError):
            pass
        self._clear_shortcuts()

    def _on_registry_changed(self, _command_id: str) -> None:
        self.refresh()

    def _clear_shortcuts(self) -> None:
        for command_id, shortcut in self._shortcuts.items():
            shortcut.setEnabled(False)
            shortcut.deleteLater()
            self.shortcut_removed.emit(command_id)
        self._shortcuts.clear()
