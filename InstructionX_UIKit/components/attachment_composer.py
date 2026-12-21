# -*- coding: utf-8 -*-
"""原生多行附件编辑器。选择文件、内容处理和提交策略由调用方负责。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRectF, QSize, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..theme import T, set_property
from ._attachment_row import Attachment, AttachmentRow
from ._composer_controls import DraftEdit, ModeControl, ModelButton, ToolAction, local_files
from ._motion import MotionMixin, Spring, blend, unit
from .combo_box import ComboBox

__all__ = ["Attachment", "ComposerDraft", "AttachmentComposer"]


@dataclass(frozen=True, slots=True)
class ComposerDraft:
    """提交时的独立快照。应用可按 attachment_id 关联自己的资源。"""

    text: str
    attachments: tuple[Attachment, ...]
    mode: str
    model: str
    assist: bool


def _options(items, selected):
    if isinstance(items, str):
        raise TypeError("选项应为字符串序列")
    values = tuple(items)
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("选项名称应为非空字符串")
    if len(set(values)) != len(values):
        raise ValueError("选项名称不能重复")
    if selected and selected not in values:
        raise ValueError("选中值不在选项中")
    return values, selected or (values[0] if values else "")


class AttachmentComposer(MotionMixin, QWidget):
    """带上方标签或下方预览卡的纯文本编辑器。

    使用 add_requested 和 files_received 接收添加意图，宿主确认后调用
    add_attachment 或 set_attachments。submitted 仅提交当前快照，提交结果
    由应用回填。除非宿主调用 clear，否则组件不会自行清空草稿。
    """

    add_requested = Signal()
    files_received = Signal(object)
    attachment_activated = Signal(str)
    attachment_removed = Signal(str)
    attachments_changed = Signal()
    text_changed = Signal(str)
    mode_changed = Signal(str)
    model_changed = Signal(str)
    assist_changed = Signal(bool)
    submitted = Signal(object)

    def __init__(self, items: Iterable[Attachment | Mapping] = (), *, presentation: str = "chips",
                 text: str = "", placeholder: str = "", modes: Iterable[str] = (),
                 models: Iterable[str] = (), show_assist: bool = False,
                 reduced_motion: bool = False, parent=None):
        super().__init__(parent)
        self._init_motion(reduced_motion)
        set_property(self, "role", "plain")
        self.setAcceptDrops(True)
        self.setAccessibleName("附件编辑器")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._dragging = self._submitting = self._emitting = False
        self._feedback = 0.0
        self._modes = self._models = ()
        self._height = Spring()
        self._focus = Spring()
        self._root = QVBoxLayout(self)
        self._root.setSpacing(0)
        inset = T("space.05")
        self._root.setContentsMargins(inset, inset, inset, inset)

        self._panel = QWidget(self)
        set_property(self._panel, "role", "plain")
        panel = QVBoxLayout(self._panel)
        x, y = T("layout.card.pad_x"), T("layout.card.pad_top")
        panel.setContentsMargins(x, y, x, y)
        panel.setSpacing(T("layout.inline.gap"))
        self._editor = DraftEdit(self._panel)
        self.setFocusProxy(self._editor)
        self._editor.installEventFilter(self)
        self._editor.files.connect(self.files_received)
        self._editor.submit.connect(self.submit)
        self._editor.textChanged.connect(self._text_change)
        self._editor.metrics_changed.connect(self._fit)
        panel.addWidget(self._editor)
        self._root.addWidget(self._panel)
        self._row = AttachmentRow(presentation, reduced_motion, self)
        self._row.activated.connect(self.attachment_activated)
        self._row.removed.connect(self.attachment_removed)
        self._row.changed.connect(self.attachments_changed)
        self._root.insertWidget(0 if presentation == "chips" else 1, self._row)

        self._toolbar = QHBoxLayout()
        self._toolbar.setSpacing(T("layout.icon.gap"))
        panel.addLayout(self._toolbar)
        self._add = ToolAction("add", "添加附件", self, self._panel)
        self._assist = ToolAction("assist", "辅助选项", self, self._panel)
        self._assist.setVisible(show_assist)
        self._model = ModelButton(self, self._panel)
        self._send = ToolAction("submit", "提交", self, self._panel)
        self._mode = ModeControl(parent=self._panel)
        self._panel.installEventFilter(self)
        self._mode.setAccessibleName("编辑模式")
        self._mode.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._mode.reduced = reduced_motion
        self._mode_list = ComboBox(parent=self._panel)
        self._mode_list.setAccessibleName("编辑模式")
        self._mode_list.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._mode_list.setMinimumWidth(72)
        self._mode_list.setMaximumWidth(144)
        self._tools = (self._add, self._assist, self._model, self._send)
        self._toolbar.addWidget(self._add)
        self._toolbar.addWidget(self._assist)
        self._toolbar.addWidget(self._mode, 1)
        self._toolbar.addWidget(self._mode_list, 1)
        self._toolbar.addWidget(self._model)
        self._toolbar.addStretch()
        self._toolbar.addWidget(self._send)
        self._add.clicked.connect(self._request)
        self._assist.toggled.connect(self.assist_changed)
        self._mode.currentChanged.connect(self._mode_changed)
        self._mode_list.currentIndexChanged.connect(self._mode.set_current)
        self._model.changed.connect(self.set_model)
        self._send.clicked.connect(self.submit)

        self.set_modes(modes)
        self.set_models(models)
        self.set_placeholder(placeholder)
        self._row.set_items(items, animate=False)
        self.set_text(text)
        self._height.snap(self._editor.preferred_height())
        self._editor.setFixedHeight(round(self._height.value))
        self._send.setToolTip("提交（Ctrl / Command + 回车）")
        self._sync_send()

    def sizeHint(self):  # noqa: N802
        return QSize(max(self.minimumSizeHint().width(), T("breakpoint.sm")),
                     self._root.sizeHint().height())

    def _request(self):
        self._add.add_feedback()
        self.add_requested.emit()

    def _sync_send(self):
        ready = bool(self.text().strip()) and not self._submitting and self._feedback <= 0
        self._send.setEnabled(ready)

    def _text_change(self):
        # 有正文时立即让出文本区域，只有清空后才淡入占位符。
        if self._editor.document().isEmpty() and self._active and not self._reduced_motion:
            self._editor.fade.target = 1.0
        else:
            self._editor.fade.snap(float(self._editor.document().isEmpty()))
        self._fit()
        self._sync_send()
        self._wake()
        self.text_changed.emit(self.text())

    def _fit(self):
        self._height.target = self._editor.preferred_height()
        if not self.isVisible() or self._reduced_motion:
            self._height.snap(self._height.target)
            self._editor.setFixedHeight(round(self._height.value))
        self._wake()

    def _advance(self, seconds):
        if self._feedback > 0:
            self._feedback = max(0.0, self._feedback - seconds)
            if not self._feedback:
                self._send.confirm(False)
                self._sync_send()
        moving = self._height.advance(seconds, self._reduced_motion)
        moving |= self._focus.advance(seconds, self._reduced_motion)
        moving |= self._editor.fade.advance(seconds, self._reduced_motion)
        height = round(self._height.value)
        if height != self._editor.height():
            self._editor.setFixedHeight(height)
            self.updateGeometry()
        self._editor.viewport().update()
        for tool in self._tools:
            moving |= tool.advance(seconds, self._reduced_motion)
        return self._feedback > 0 or moving

    def _suspend(self):
        super()._suspend()
        self._model.menu.hide()
        self._dragging = False
        self._focus.snap(0)
        self._mode.set_current(self._mode.current(), animate=False, emit=False)
        for tool in self._tools:
            tool.settle()

    def _motion_theme(self, _key):
        for tool in self._tools:
            tool._icons.clear()
            tool.update()
        self._model.menu.refresh_panel()
        self._model.theme_icons()
        self._editor.viewport().update()
        self._fit()
        self.update()

    def set_reduced_motion(self, reduced: bool) -> None:
        super().set_reduced_motion(reduced)
        self._row.set_reduced_motion(reduced)
        self._mode.reduced = bool(reduced)
        if reduced:
            self._mode.set_current(self._mode.current(), animate=False, emit=False)

    def editor(self) -> QPlainTextEdit:
        return self._editor

    def text(self) -> str:
        return self._editor.toPlainText()

    def set_text(self, text: str) -> None:
        if text != self.text():
            self._editor.setPlainText(text)

    def set_placeholder(self, text: str) -> None:
        self._editor.placeholder = text
        self._editor.setAccessibleDescription(text)
        self._editor.viewport().update()

    def presentation(self) -> str:
        return self._row.presentation()

    def set_presentation(self, value: str) -> None:
        """chips 在上方显示标签，cards 在下方显示预览。切换不替换附件。"""
        if value != self.presentation():
            self._row.set_presentation(value)
            self._root.removeWidget(self._row)
            self._root.insertWidget(0 if value == "chips" else 1, self._row)
            self.updateGeometry()
            self.update()

    def attachments(self) -> tuple[Attachment, ...]:
        return self._row.items()

    def set_attachments(self, items: Iterable[Attachment | Mapping]) -> None:
        self._row.set_items(items)

    def add_attachment(self, item: Attachment | Mapping) -> None:
        self.add_attachments((item,))

    def add_attachments(self, items: Iterable[Attachment | Mapping]) -> None:
        """一次校验并追加整批附件。定位到最后一项，列表变更只通知一次。"""
        self._row.append_items(items)

    def remove_attachment(self, attachment_id: str) -> bool:
        return self._row.remove(attachment_id)

    def clear_attachments(self) -> None:
        self._row.set_items(())

    def set_modes(self, modes: Iterable[str], current: str = "") -> None:
        """设置宿主提供的编辑模式，不提供时隐藏分段选择器。"""
        options, current = _options(modes, current)
        old = self.mode()
        self._modes = options
        self._mode.set_items(options, emit=False)
        with QSignalBlocker(self._mode_list):
            self._mode_list.set_items(options)
            self._mode_list.setCurrentIndex(options.index(current) if current else -1)
        if options:
            self._mode.set_current(options.index(current), animate=False, emit=False)
        self._fit_modes()
        if current != old:
            self.mode_changed.emit(current)

    def mode(self) -> str:
        return self._mode.current_text()

    def set_mode(self, mode: str) -> None:
        if mode not in self._modes:
            raise ValueError("未知编辑模式")
        self._mode.set_current(self._modes.index(mode))

    def _mode_changed(self, _index):
        with QSignalBlocker(self._mode_list):
            self._mode_list.setCurrentIndex(_index)
        self.mode_changed.emit(self.mode())

    def set_models(self, models: Iterable[str], current: str = "") -> None:
        """选项来自宿主，组件不连接模型服务。"""
        options, current = _options(models, current)
        old = self.model()
        self._models = options
        self._model.set_options(options, current)
        self._fit_modes()
        if current != old:
            self.model_changed.emit(current)

    def model(self) -> str:
        return self._model.text()

    def set_model(self, model: str) -> None:
        if model not in self._models:
            raise ValueError("未知模型选项")
        if self.model() != model:
            self._model.set_value(model)
            self._model.theme_icons()
            self._fit_modes()
            self.model_changed.emit(model)

    def set_assist_visible(self, visible: bool) -> None:
        self._assist.setVisible(visible)
        self._fit_modes()

    def set_assist(self, checked: bool) -> None:
        self._assist.setChecked(checked)

    def assist(self) -> bool:
        return self._assist.isChecked()

    def draft(self) -> ComposerDraft:
        return ComposerDraft(self.text(), self.attachments(), self.mode(), self.model(), self.assist())

    def submit(self) -> bool:
        """请求提交。空白正文、禁用、等待期间以及同步重入均不重复发送。"""
        if self._emitting or not self._send.isEnabled():
            return False
        self._emitting = True
        try:
            self.submitted.emit(self.draft())
        finally:
            self._emitting = False
        return True

    def set_submitting(self, busy: bool) -> None:
        """等待宿主处理时禁用提交，允许继续编辑正文。"""
        self._submitting = bool(busy)
        self._sync_send()

    def show_sent(self) -> None:
        """宿主确认成功后播放回执，不改变正在编辑的内容。"""
        self._submitting = False
        self._feedback = 1.32
        self._send.confirm(True)
        self._sync_send()

    def clear(self) -> None:
        """仅清空正文和附件，保留模式与模型选择。"""
        self._editor.clear()
        if isValid(self):
            self.clear_attachments()

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._panel and event.type() == QEvent.LayoutRequest:
            self._fit_modes()
        if obj is self._editor and event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self._focus.target = 1 if event.type() == QEvent.FocusIn else 0
            self._wake()
        return super().eventFilter(obj, event)

    def _fit_modes(self):
        shown = [b for b in self._tools if not b.isHidden()]
        reserved = sum(b.sizeHint().width() for b in shown)
        reserved += (len(shown) + 1) * self._toolbar.spacing() + 2 * T("layout.card.pad_x")
        room = self.width() - 2 * self._root.contentsMargins().left() - reserved
        needed = self._mode.sizeHint().width()
        if self._mode.maximumWidth() != needed:
            self._mode.setMaximumWidth(needed)
        narrow = room < needed
        self._mode.setVisible(bool(self._modes) and not narrow)
        self._mode_list.setVisible(bool(self._modes) and narrow)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit_modes()

    def dragEnterEvent(self, event):  # noqa: N802
        if local_files(event.mimeData()):
            self._dragging = True
            event.acceptProposedAction()
            self.update()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):  # noqa: N802
        self._dragging = False
        self.update()
        event.accept()

    def dropEvent(self, event):  # noqa: N802
        self._dragging = False
        self.update()
        if paths := local_files(event.mimeData()):
            event.acceptProposedAction()
            self.files_received.emit(paths)
        else:
            event.ignore()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._editor.setFocus(Qt.MouseFocusReason)
        else:
            super().mousePressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            frame = QRectF(self.rect().marginsRemoved(self._root.contentsMargins()))
            radius = T("radius.lg")
            ink = QColor(T("color.focus" if self._dragging else "color.border"))
            if self._row.isVisible():
                p.setPen(QPen(ink, 1))
                p.setBrush(QColor(T("color.bg.subtle")))
                p.drawRoundedRect(frame, radius, radius)
            panel = QRectF(self._panel.geometry())
            amount = 1.0 if self._dragging else unit(self._focus.value)
            p.setPen(QPen(blend(ink, QColor(T("color.focus")), amount), 1 + amount * 0.5))
            p.setBrush(QColor(T("color.bg.base")))
            p.drawRoundedRect(panel, radius, radius)
