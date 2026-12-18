# -*- coding: utf-8 -*-
"""日志和任务演示。记录、定时器和状态变更均由 Demo 管理。"""

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.components import Button, CheckBox, LineEdit, LogViewer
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
