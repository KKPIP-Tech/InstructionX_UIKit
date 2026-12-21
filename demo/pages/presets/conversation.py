# -*- coding: utf-8 -*-
"""本机流式回复、单项格式示例与对话重置。"""

from collections import deque

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QFrame

from InstructionX_UIKit.components import Button, DropdownButton
from InstructionX_UIKit.layouts import ChatConversation
from InstructionX_UIKit.theme import T

from ...manual.primitives import label
from .. import layout_samples as samples
from .common import Symbol, row


class Conversation(ChatConversation):
    """由演示程序管理回复、生成进度与操作信号，不把示例业务交给布局。"""

    def __init__(self):
        super().__init__()
        self._reply_active = True
        self._replies: dict[int, deque[str]] = {}
        self._example_text: dict[int, str] = {}
        self._reply_timer = QTimer(self)
        self._reply_timer.setInterval(50)
        self._reply_timer.timeout.connect(self._next_chunks)
        self._build_header()
        self.input_edit.setPlaceholderText("输入一条消息，试试流式回复")
        self.set_messages(samples.CHAT_MESSAGES)
        self.set_actions_always_visible(True)
        self.messageSubmitted.connect(self._submit)
        self.messageDeleted.connect(self._remove_reply)
        self.regenerateRequested.connect(self._regenerate)
        self.continueRequested.connect(self._continue_reply)

    def _build_header(self):
        head = QFrame(self)
        head.setProperty("role", "topbar")
        line = row("space.2")
        head.setLayout(line)
        x, y = T("space.3"), T("space.2")
        line.setContentsMargins(x, y, x, y)
        line.addWidget(Symbol(head, "chat-bubble"))
        line.addWidget(label(head, "本机对话", "title.sm", "semibold"))
        line.addStretch(1)
        self.examples = DropdownButton("插入示例", head)
        for i, title in enumerate(samples.CHAT_TOPICS):
            self.examples.add_item(str(i), title)
        self.examples.add_separator()
        self.examples.add_item("stream", "综合流式演示")
        self.examples.triggered.connect(self._insert_example)
        line.addWidget(self.examples)
        self.reset = Button("重置", variant="text", parent=head)
        self.reset.setToolTip("停止本机回复，恢复初始消息并保留输入草稿")
        self.reset.clicked.connect(self._reset)
        line.addWidget(self.reset)
        self.layout().insertWidget(0, head)

    def _reset(self):
        self.set_messages(samples.CHAT_MESSAGES)

    def _insert_example(self, key):
        if key == "stream":
            self.add_message("user", "请逐段显示一份包含公式、表格、代码和流程图的回复。")
            index = self.add_message("assistant", info="综合示例")
            self._example_text[index] = samples.CHAT_FORMAT_STREAM
            self._start_reply(index)
            return
        start = int(key) * 2
        question, answer = samples.CHAT_FORMATS[start:start + 2]
        self.add_message(**question)
        index = self.add_message("assistant", answer["content"], info=samples.CHAT_TOPICS[int(key)])
        self._example_text[index] = answer["content"]

    def _start_reply(self, index: int) -> None:
        text = self._example_text.get(index, samples.CHAT_STREAM_REPLY)
        self._replies[index] = deque(text[i:i + 6] for i in range(0, len(text), 6))
        self._schedule_replies()

    def _schedule_replies(self) -> None:
        if not self._reply_active or not self.isVisible() or self.window().isMinimized():
            self._reply_timer.stop()
        elif self._replies and not self._reply_timer.isActive():
            self._reply_timer.start()

    def on_ui_deactivated(self) -> None:
        self._reply_active = False
        self._reply_timer.stop()
        super().on_ui_deactivated()

    def on_ui_activated(self) -> None:
        self._reply_active = True
        super().on_ui_activated()
        self._schedule_replies()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.window().installEventFilter(self)
        self._schedule_replies()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._reply_timer.stop()
        super().hideEvent(event)

    def eventFilter(self, watched, event):  # noqa: N802
        handled = super().eventFilter(watched, event)
        if event.type() == QEvent.WindowStateChange and watched is self.window():
            if watched.isMinimized() or event.oldState() & Qt.WindowMinimized:
                self._schedule_replies()
        return handled

    def _next_chunks(self) -> None:
        # 结束一条时文档信号可同步删除、重排或替换其他消息。跨过已失效的
        # 下标，让仍存活的任务在下次定时器中按新下标继续。
        for index, chunks in tuple(self._replies.items()):
            if not self._reply_timer.isActive():
                break
            if self._replies.get(index) is not chunks:
                continue
            if chunks:
                self.append_to_message(index, chunks.popleft())
            else:
                del self._replies[index]
                self.finish_message(index)
        if not self._replies:
            self._reply_timer.stop()

    def _remove_reply(self, deleted: int) -> None:
        for mapping in (self._replies, self._example_text):
            mapping.pop(deleted, None)
            for index in sorted(key for key in mapping if key > deleted):
                mapping[index - 1] = mapping.pop(index)
        if not self._replies:
            self._reply_timer.stop()

    def clear_messages(self) -> None:
        self._reply_timer.stop()
        self._replies.clear()
        self._example_text.clear()
        super().clear_messages()

    def update_message(self, index: int, content: str) -> None:
        self._replies.pop(index, None)
        if not self._replies:
            self._reply_timer.stop()
        super().update_message(index, content)

    def _submit(self, text: str) -> None:
        user = self.add_message("user", text)
        self.finish_message(user)
        self._start_reply(self.add_message("assistant", "", info="本机示例"))

    def _regenerate(self, index: int) -> None:
        # 全量替换会同步发出文档信号，先登记本轮，删除或清空时才能取消。
        self._start_reply(index)
        super().update_message(index, "")

    def _continue_reply(self, index: int) -> None:
        chunks = self._replies.get(index)
        if chunks is not None:
            # 生成中点击继续，补充说明排在原文之后，连续点击只排一次。
            if not chunks or chunks[-1] != samples.CHAT_STREAM_CONTINUE:
                chunks.append(samples.CHAT_STREAM_CONTINUE)
            return
        self.append_to_message(index, samples.CHAT_STREAM_CONTINUE)
        self.finish_message(index)
