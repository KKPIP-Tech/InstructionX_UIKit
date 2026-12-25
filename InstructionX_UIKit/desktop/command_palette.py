# -*- coding: utf-8 -*-
"""基于 CommandRegistry 的命令搜索面板。"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from InstructionX_UIKit.theme import T, set_font, set_property

from ..i18n import bind_text, tr, watch
from .commands import CommandRegistry, CommandSpec

__all__ = ["CommandPalette"]


class CommandPalette(QDialog):
    """搜索并执行调用方注册命令的无模态面板。"""

    command_selected = Signal(str)
    closed = Signal()

    def __init__(self, registry: CommandRegistry, parent=None) -> None:
        if not isinstance(registry, CommandRegistry):
            raise TypeError("CommandPalette 的 registry 必须是 CommandRegistry")
        super().__init__(parent, Qt.Tool | Qt.WindowTitleHint)
        self.setModal(False)
        bind_text(self, "commands.title", "windowTitle")
        self.setMinimumWidth(420)
        self._registry = registry

        self._title = QLabel(self)
        bind_text(self._title, "commands.label")
        set_property(self._title, "role", "tertiary")
        set_font(self._title, "sm", "semibold")
        self._search = QLineEdit(self)
        bind_text(self._search, "commands.search_name", "accessibleName")
        bind_text(self._search, "commands.search", "placeholderText")
        self._results = QListWidget(self)
        bind_text(self._results, "commands.results", "accessibleName")
        self._results.setUniformItemSizes(True)
        self._results.itemActivated.connect(self._on_item_activated)
        self._search.textChanged.connect(self._refresh_results)
        self._search.returnPressed.connect(self._execute_current)
        self._search.installEventFilter(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            T("space.4"), T("space.3"), T("space.4"), T("space.3")
        )
        layout.setSpacing(T("space.2"))
        layout.addWidget(self._title)
        layout.addWidget(self._search)
        layout.addWidget(self._results, 1)

        registry.registered.connect(self._on_registry_changed)
        registry.unregistered.connect(self._on_registry_changed)
        registry.changed.connect(self._on_registry_changed)
        self._refresh_results()
        watch(self)

    def search_input(self) -> QLineEdit:
        """返回搜索输入控件，供宿主绑定快捷键或自动聚焦。"""
        return self._search

    def results_view(self) -> QListWidget:
        """返回结果列表控件。"""
        return self._results

    def visible_command_ids(self) -> tuple[str, ...]:
        """返回当前结果列表中的命令 ID。"""
        return tuple(
            str(self._results.item(index).data(Qt.UserRole))
            for index in range(self._results.count())
        )

    def open_palette(self) -> None:
        """显示面板并把焦点放到搜索输入。"""
        self._search.clear()
        self._refresh_results()
        self.show()
        self.raise_()
        self.activateWindow()
        self._search.setFocus()

    def set_registry(self, registry: CommandRegistry) -> None:
        """更换命令注册表并更新结果。"""
        if not isinstance(registry, CommandRegistry):
            raise TypeError("CommandPalette 的 registry 必须是 CommandRegistry")
        if registry is self._registry:
            return
        self._registry.registered.disconnect(self._on_registry_changed)
        self._registry.unregistered.disconnect(self._on_registry_changed)
        self._registry.changed.disconnect(self._on_registry_changed)
        self._registry = registry
        registry.registered.connect(self._on_registry_changed)
        registry.unregistered.connect(self._on_registry_changed)
        registry.changed.connect(self._on_registry_changed)
        self._refresh_results()

    def _refresh_results(self, _text: str = "") -> None:
        query = self._search.text().casefold().strip()
        current_id = self._current_id()
        self._results.clear()
        first_enabled = None
        restored = None
        for spec in self._registry.commands:
            if not self._matches(spec, query):
                continue
            item = QListWidgetItem(self._display_text(spec))
            item.setData(Qt.UserRole, spec.command_id)
            if not spec.enabled:
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
            elif spec.command_id == current_id:
                restored = item
            elif first_enabled is None:
                first_enabled = item
            self._results.addItem(item)

        self._search.setProperty("uikempty", self._results.count() == 0)
        self._results.setCurrentItem(restored if restored is not None else first_enabled)

    def eventFilter(self, watched, event):  # noqa: N802
        """搜索框保留输入焦点，方向键在可用命令间移动。"""
        if (event.type() == QEvent.KeyPress and watched is self._search
                and event.modifiers() == Qt.NoModifier
                and event.key() in (Qt.Key_Up, Qt.Key_Down)):
            step = 1 if event.key() == Qt.Key_Down else -1
            current = self._results.currentRow()
            if current < 0 and step < 0:
                current = self._results.count()
            row = current + step
            while 0 <= row < self._results.count():
                item = self._results.item(row)
                if item.flags() & Qt.ItemIsEnabled:
                    self._results.setCurrentRow(row)
                    self._results.scrollToItem(item)
                    break
                row += step
            return True
        return super().eventFilter(watched, event)

    @staticmethod
    def _matches(spec: CommandSpec, query: str) -> bool:
        if not query:
            return True
        haystack = " ".join((spec.command_id, spec.title, spec.category)).casefold()
        return query in haystack

    def _display_text(self, spec: CommandSpec) -> str:
        title = (tr(self, "commands.category", category=spec.category, title=spec.title)
                 if spec.category else spec.title)
        return (tr(self, "commands.shortcut", title=title, shortcut=spec.shortcut)
                if spec.shortcut else title)

    def _retranslate(self):
        # 就地更新文字，保留输入、选中项、滚动位置和命令 ID。
        for row in range(self._results.count()):
            item = self._results.item(row)
            spec = self._registry.command(item.data(Qt.UserRole))
            if spec is not None:
                item.setText(self._display_text(spec))

    def _current_id(self) -> str | None:
        item = self._results.currentItem()
        if item is None:
            return None
        return str(item.data(Qt.UserRole))

    def _execute_current(self) -> None:
        command_id = self._current_id()
        if command_id is None or not self._registry.execute(command_id):
            return
        self.command_selected.emit(command_id)
        self.accept()

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        self._results.setCurrentItem(item)
        self._execute_current()

    def _on_registry_changed(self, _command_id: str) -> None:
        self._refresh_results()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed.emit()
        super().closeEvent(event)
