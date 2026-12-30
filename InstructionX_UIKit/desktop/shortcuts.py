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
        self._shortcuts: dict[str, QShortcut] = {}
        self._refreshing = False
        self._pending = False
        self._closed = False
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
        """重建绑定，合并同一轮信号回调中的刷新请求。"""
        if self._closed or self._refreshing:
            return self.conflicts
        self._refreshing = True
        try:
            self._remove(tuple(self._shortcuts))
            # 避免宿主在同一轮刷新中交替启用、禁用相同的命令造成信号循环。
            # 宿主可在通知中修改命令，后续只修正与当前注册表有差异的绑定。
            reported = set()
            while not self._closed:
                self._pending = False
                self._sync(reported)
                if not self._pending:
                    break
            return self.conflicts
        finally:
            self._refreshing = False

    def _sync(self, reported: set) -> None:
        self._conflicts = self._registry.shortcut_conflicts()
        for shortcut, command_ids in self._conflicts.items():
            event = ("conflict", shortcut, command_ids)
            if event not in reported:
                reported.add(event)
                self.conflict_detected.emit(shortcut, command_ids)
                if self._pending or self._closed:
                    return

        blocked = {key for ids in self._conflicts.values() for key in ids}
        desired = {
            spec.command_id: QKeySequence(spec.shortcut)
            for spec in self._registry.commands
            if spec.enabled and spec.shortcut and spec.command_id not in blocked
        }
        obsolete = [key for key, item in self._shortcuts.items() if item.key() != desired.get(key)]
        self._remove(obsolete, reported)
        for command_id, sequence in desired.items():
            if self._pending or self._closed:
                return
            if command_id in self._shortcuts:
                continue
            shortcut = QShortcut(sequence, self._host)
            shortcut.setContext(Qt.WindowShortcut)
            shortcut.activated.connect(
                lambda command_id=command_id: self._registry.execute(command_id)
            )
            self._shortcuts[command_id] = shortcut
            event = ("add", command_id, sequence.toString())
            if event not in reported:
                reported.add(event)
                self.shortcut_added.emit(command_id)

    def close(self) -> None:
        """解除全部快捷键和注册表监听，重复调用没有副作用。"""
        if self._closed:
            return
        self._closed = True
        try:
            self._registry.registered.disconnect(self._on_registry_changed)
            self._registry.unregistered.disconnect(self._on_registry_changed)
            self._registry.changed.disconnect(self._on_registry_changed)
        except (RuntimeError, TypeError):
            pass
        self._conflicts = {}
        self._remove(tuple(self._shortcuts))

    def _on_registry_changed(self, _command_id: str) -> None:
        if self._refreshing:
            self._pending = True
        else:
            self.refresh()

    def _remove(self, keys, reported=None) -> None:
        # 先移交并禁用整批旧绑定。移除监听器可立即查询、刷新或关闭管理器。
        for key in keys:
            shortcut = self._shortcuts.pop(key)
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        for key in keys:
            if reported is not None:
                event = ("remove", key)
                if event in reported:
                    continue
                reported.add(event)
            self.shortcut_removed.emit(key)
