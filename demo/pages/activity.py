# -*- coding: utf-8 -*-
"""日志和任务演示。记录、定时器和状态变更均由 Demo 管理。"""

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.components import Button, CheckBox, LineEdit, LogViewer, TaskItem, TaskPanel
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page

TASK_STATUS_LABELS = {
    "pending": "等待中", "running": "进行中", "success": "已完成",
    "error": "失败", "canceled": "已取消",
}


class LogExample(Card):
    """用可重复的本地样本演示过滤、跟随与裁剪。"""

    _MESSAGES = (
        "信息    开始检查界面",
        "信息    已载入当前布局",
        "警告    面板宽度不足，已折叠辅助栏",
        "信息    已应用主题",
        "信息    已恢复选中记录",
        "信息    本轮检查完成",
    )

    def __init__(self, parent=None):
        super().__init__("增量日志", parent=parent)
        self.viewer = LogViewer(max_lines=48, parent=self)
        self.viewer.setMinimumHeight(T("layout.control.h.md") * 9)
        self.viewer.setPlaceholderText("尚无记录，点击「追加 12 行」生成示例")
        self.search = LineEdit(placeholder="输入关键词，例如「警告」", clearable=True, parent=self)
        self.search.setAccessibleName("筛选日志")
        self.append_button = Button("追加 12 行", variant="primary", parent=self)
        self.play_button = Button("连续追加", parent=self)
        self.clear_button = Button("清空日志", parent=self)
        self.follow = CheckBox("跟随最新行", parent=self)
        self.follow.setChecked(True)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        set_font(self.status, "sm")
        set_property(self.status, "role", "secondary")
        self.layout().addWidget(self.search)
        self.layout().addWidget(flow_row(
            self.append_button, self.play_button, self.clear_button, self.follow,
        ))
        self.layout().addWidget(self.viewer)
        self.layout().addWidget(self.status)
        self._total = 0
        self._playing = False
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick)
        self.append_button.clicked.connect(self._batch)
        self.play_button.clicked.connect(self._toggle)
        self.clear_button.clicked.connect(self._clear)
        self.search.textChanged.connect(self._filter)
        self.follow.toggled.connect(self._follow)
        self._batch()

    def _tick(self):
        self._append(1)

    def _batch(self):
        self._append(12)

    def _append(self, count: int):
        self.viewer.append_lines(
            f"{index + 1:05d}    {self._MESSAGES[index % len(self._MESSAGES)]}"
            for index in range(self._total, self._total + count)
        )
        self._total += count
        self._refresh()

    def _toggle(self):
        self._playing = not self._playing
        self.play_button.setText("暂停追加" if self._playing else "连续追加")
        self._sync_timer()

    def _clear(self):
        if self._playing:
            self._toggle()
        self.viewer.clear_log()
        self._total = 0
        self._refresh()

    def _follow(self, enabled: bool):
        self.viewer.set_auto_scroll(enabled)
        if enabled:
            bar = self.viewer.verticalScrollBar()
            bar.setValue(bar.maximum())

    def _filter(self, text: str):
        self.viewer.set_filter_text(text)
        self._refresh()

    def _refresh(self):
        kept = self.viewer.line_count()
        shown = sum(self.viewer.document().findBlockByNumber(i).isVisible() for i in range(kept))
        self.status.setText(
            f"匹配 {shown} 行    保留 {kept} / {self.viewer.max_lines} 行    已裁剪 {self._total - kept} 行"
        )

    def _sync_timer(self):
        if self._playing and self.isVisible() and not self.window().isMinimized():
            self._timer.start()
        else:
            self._timer.stop()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.WindowStateChange and obj is self.window():
            self._sync_timer()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.window().installEventFilter(self)
        self._sync_timer()

    def hideEvent(self, event):
        self.window().removeEventFilter(self)
        self._timer.stop()
        super().hideEvent(event)


def create_log_page() -> QWidget:
    """独立日志演示入口。"""
    return make_page(
        "LogViewer 日志查看器",
        "手动或连续追加示例，输入「警告」查看匹配项。最多保留最近 48 行。"
        "切换页面或最小化窗口会暂停生成，返回后继续。",
        [LogExample()],
    )


class TaskExample(Card):
    """由本页推进模拟任务，面板只消费传入的状态快照。"""

    def __init__(self, parent=None):
        super().__init__("任务状态演示", parent=parent)
        self.panel = TaskPanel(
            title="导出检查记录", max_tasks=3, empty_text="没有记录，点击「重置示例」重新开始",
            parent=self,
        )
        self.panel.set_status_labels(TASK_STATUS_LABELS)
        self.panel.setMinimumHeight(T("layout.control.h.md") * 12)
        self.advance_button = Button("推进一步", variant="primary", parent=self)
        self.error_button = Button("模拟失败", parent=self)
        self.cancel_button = Button("取消任务", parent=self)
        self.clear_button = Button("清空记录", parent=self)
        self.reset_button = Button("重置示例", parent=self)
        self.layout().addWidget(flow_row(
            self.advance_button, self.error_button, self.cancel_button,
            self.clear_button, self.reset_button,
        ))
        self.layout().addWidget(self.panel)
        self.advance_button.clicked.connect(self._advance)
        self.error_button.clicked.connect(self._fail)
        self.cancel_button.clicked.connect(self._cancel)
        self.clear_button.clicked.connect(self._clear)
        self.reset_button.clicked.connect(self._reset)
        self._reset()

    def _reset(self):
        self._step = 1
        self.panel.set_tasks([TaskItem("read", "读取选中行", "success", 100, "共 40 行")])
        self._show_progress()

    def _show_progress(self):
        finished = self._step == 4
        self.panel.upsert_task(TaskItem(
            "format", "整理表格", "success" if finished else "running",
            self._step * 25, f"已处理 {self._step * 10} / 40 行",
        ))
        self.panel.upsert_task(TaskItem(
            "preview", "生成预览", "success" if finished else "pending",
            100 if finished else None, "预览就绪" if finished else "等待表格整理完成",
        ))
        self._set_actions(active=not finished)

    def _advance(self):
        if self.panel.task("format").status != "error":
            self._step += 1
        self._show_progress()

    def _fail(self):
        self.panel.update_task("format", status="error", detail="模拟格式错误，点击「重试」继续")
        self._set_actions(active=True, retry=True)

    def _cancel(self):
        self.panel.update_task("format", status="canceled", detail="已停止整理")
        self.panel.update_task("preview", status="canceled", detail="已取消预览")
        self._set_actions(active=False)

    def _clear(self):
        self.panel.clear_tasks()
        self._set_actions(active=False)

    def _set_actions(self, *, active: bool, retry: bool = False):
        self.advance_button.setText("重试" if retry else "推进一步")
        self.advance_button.setEnabled(active)
        self.error_button.setEnabled(active and not retry)
        self.cancel_button.setEnabled(active)
        self.clear_button.setEnabled(bool(self.panel.tasks()))


def create_task_page() -> QWidget:
    """独立任务演示入口。"""
    return make_page(
        "TaskPanel 任务面板",
        "点击「推进一步」更新进度，或模拟失败后重试。示例只在内存里改变状态，不读取或写入文件。",
        [TaskExample()],
    )
