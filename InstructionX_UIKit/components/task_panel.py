# -*- coding: utf-8 -*-
"""宿主驱动的任务状态面板。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from InstructionX_UIKit.theme import T, set_font, set_property

from ..i18n import bind_default, default_text, text_value
from .progress_bar import ProgressBar

__all__ = ["TaskItem", "TaskPanel"]

_STATUSES = ("pending", "running", "success", "error", "canceled")


@dataclass(frozen=True)
class TaskItem:
    """一个由宿主提供的任务状态快照。"""

    task_id: str
    title: str
    status: str = "pending"
    progress: int | None = None
    detail: str = ""

    def __post_init__(self) -> None:
        task_id = str(self.task_id).strip()
        title = str(self.title).strip()
        status = str(self.status).strip().lower()
        if not task_id or not title:
            raise ValueError("任务 ID 和标题不能为空")
        if status not in _STATUSES:
            raise ValueError(f"未知任务状态: {status!r}")
        progress = self.progress
        if progress is not None:
            if isinstance(progress, bool):
                raise TypeError("任务进度必须是 0 到 100 的整数或 None")
            progress = int(progress)
            if progress < 0 or progress > 100:
                raise ValueError("任务进度必须在 0 到 100 之间")
        object.__setattr__(self, "task_id", task_id)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "progress", progress)
        object.__setattr__(self, "detail", str(self.detail))


class _TaskRow(QFrame):
    """单个任务的展示行。"""

    def __init__(self, item: TaskItem, status_text: str, parent=None) -> None:
        super().__init__(parent)
        set_property(self, "role", "plain")
        self._title = QLabel(self)
        self._title.setWordWrap(True)
        set_font(self._title, "md", "semibold")
        self._status = QLabel(self)
        set_font(self._status, "sm", "medium")
        set_property(self._status, "role", "secondary")
        self._detail = QLabel(self)
        for label in (self._title, self._status, self._detail):
            label.setTextFormat(Qt.PlainText)
        self._detail.setWordWrap(True)
        set_font(self._detail, "sm")
        set_property(self._detail, "role", "tertiary")
        self._progress = ProgressBar(show_info=True, size="sm", parent=self)
        self._progress.setVisible(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(T("space.3"), T("space.2"), T("space.3"), T("space.2"))
        root.setSpacing(T("space.1"))
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(T("layout.inline.gap"))
        header.addWidget(self._title, 1)
        header.addWidget(self._status)
        root.addLayout(header)
        root.addWidget(self._detail)
        root.addWidget(self._progress)
        self.update_item(item, status_text)

    def update_item(self, item: TaskItem, status_text: str) -> None:
        self._title.setText(item.title)
        self._status.setText(status_text)
        self._status.setProperty("status", item.status)
        self._status.style().unpolish(self._status)
        self._status.style().polish(self._status)
        self._detail.setText(item.detail)
        self._detail.setVisible(bool(item.detail))
        self._progress.setVisible(item.progress is not None)
        if item.progress is not None:
            progress_status = {
                "success": "success",
                "error": "error",
                "canceled": "warning",
            }.get(item.status, "normal")
            self._progress.set_status(progress_status)
            self._progress.setValue(item.progress)


class TaskPanel(QWidget):
    """展示宿主提供任务状态的有界面板。

    组件只维护任务快照和视觉展示，不执行任务、不创建调度器、不读取服务。
    """

    task_added = Signal(str)
    task_changed = Signal(str)
    task_removed = Signal(str)

    def __init__(
        self,
        tasks: Iterable[TaskItem] = (),
        *,
        title: str = default_text("tasks.title"),
        empty_text: str = default_text("tasks.empty"),
        max_tasks: int = 100,
        parent=None,
    ) -> None:
        super().__init__(parent)
        if isinstance(max_tasks, bool) or not isinstance(max_tasks, int) or max_tasks <= 0:
            raise ValueError("max_tasks 必须是正整数")
        set_property(self, "role", "plain")
        self._max_tasks = max_tasks
        self._items: dict[str, TaskItem] = {}
        self._rows: dict[str, _TaskRow] = {}
        self._status_labels: dict[str, str] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(T("layout.card.gap"))
        self._title = QLabel(self)
        self._title.setTextFormat(Qt.PlainText)
        set_font(self._title, "title.sm", "semibold")
        root.addWidget(self._title)
        self._empty = QLabel(self)
        self._empty.setTextFormat(Qt.PlainText)
        set_property(self._empty, "role", "tertiary")
        set_font(self._empty, "sm")
        root.addWidget(self._empty)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._content = QWidget(self._scroll)
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(T("space.1"))
        self._content_layout.addStretch(1)
        self._scroll.setWidget(self._content)
        root.addWidget(self._scroll, 1)
        self.set_title(title)
        self.set_empty_text(empty_text)
        self.set_tasks(tasks)

    @property
    def max_tasks(self) -> int:
        return self._max_tasks

    def set_title(self, title: str) -> None:
        bind_default(self._title, text_value(title))

    def title(self) -> str:
        return self._title.text()

    def set_empty_text(self, text: str) -> None:
        bind_default(self._empty, text_value(text))
        self._empty.setVisible(not self._items)

    def empty_text(self) -> str:
        return self._empty.text()

    def set_status_labels(self, labels: Mapping[str, str] | None) -> None:
        """设置宿主提供的状态文案。未指定的状态显示原始值，不修改任务数据。"""
        if labels is not None and not isinstance(labels, Mapping):
            raise TypeError("状态文案必须是映射或 None")
        values = dict(labels) if labels is not None else {}
        if any(key not in _STATUSES for key in values):
            raise ValueError("包含未知任务状态")
        if any(not isinstance(text, str) or not text.strip() for text in values.values()):
            raise ValueError("状态文案必须是非空字符串")
        self._status_labels = values
        for key, item in self._items.items():
            self._rows[key].update_item(item, values.get(item.status, item.status))

    def status_labels(self) -> dict[str, str]:
        """返回宿主提供的状态文案副本。"""
        return self._status_labels.copy()

    def tasks(self) -> tuple[TaskItem, ...]:
        return tuple(self._items.values())

    def task(self, task_id: str) -> TaskItem | None:
        return self._items.get(str(task_id))

    def set_tasks(self, tasks: Iterable[TaskItem]) -> None:
        if isinstance(tasks, (str, bytes, bytearray)):
            raise TypeError("tasks 必须是 TaskItem 数组")
        values = list(tasks)
        if not all(isinstance(item, TaskItem) for item in values):
            raise TypeError("tasks 必须是 TaskItem 数组")
        self.clear_tasks()
        for item in values[-self._max_tasks :]:
            self.upsert_task(item)

    def upsert_task(self, item: TaskItem) -> None:
        if not isinstance(item, TaskItem):
            raise TypeError("任务必须是 TaskItem")
        old = self._items.get(item.task_id)
        self._items[item.task_id] = item
        row = self._rows.get(item.task_id)
        status_text = self._status_labels.get(item.status, item.status)
        if row is None:
            row = _TaskRow(item, status_text, self._content)
            self._rows[item.task_id] = row
            self._content_layout.insertWidget(self._content_layout.count() - 1, row)
            self.task_added.emit(item.task_id)
        else:
            row.update_item(item, status_text)
            if old != item:
                self.task_changed.emit(item.task_id)
        while len(self._items) > self._max_tasks:
            oldest_id = next(iter(self._items))
            self.remove_task(oldest_id)
        self._empty.setVisible(not self._items)

    def update_task(self, task_id: str, **changes) -> bool:
        current = self.task(task_id)
        if current is None:
            return False
        allowed = {"title", "status", "progress", "detail"}
        unknown = set(changes) - allowed
        if unknown:
            raise TypeError(f"未知任务字段: {sorted(unknown)!r}")
        self.upsert_task(replace(current, **changes))
        return True

    def remove_task(self, task_id: str) -> bool:
        task_id = str(task_id)
        if task_id not in self._items:
            return False
        self._items.pop(task_id)
        row = self._rows.pop(task_id)
        self._content_layout.removeWidget(row)
        row.hide()
        row.deleteLater()
        self.task_removed.emit(task_id)
        self._empty.setVisible(not self._items)
        return True

    def clear_tasks(self) -> None:
        for task_id in tuple(self._items):
            self.remove_task(task_id)
