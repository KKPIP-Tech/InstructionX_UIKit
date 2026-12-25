# -*- coding: utf-8 -*-
"""原生多行附件编辑器。选择文件、内容处理和提交策略由调用方负责。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRectF, QSize, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QHBoxLayout, QLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from ..i18n import bind_text
from ..theme import T, set_property
from ._attachment_row import Attachment, AttachmentRow
from ._composer_controls import DraftEdit, ModeControl, ModelButton, ToolAction, local_files
from ._motion import MotionMixin, Spring, blend, unit
from .combo_box import ComboBox
from .segmented import SegmentedControl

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
        bind_text(self, "composer.name", "accessibleName")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._dragging = self._submitting = self._emitting = False
        self._feedback = 0.0
        self._modes = self._models = ()
        self._height = Spring()
        self._focus = Spring()
        self._root = QVBoxLayout(self)
        self._root.setSizeConstraint(QLayout.SetNoConstraint)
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

        self._toolbar = QVBoxLayout()
        self._toolbar.setSpacing(T("layout.icon.gap"))
        panel.addLayout(self._toolbar)
        self._add = ToolAction("add", "composer.add", self, self._panel)
        self._assist = ToolAction("assist", "composer.assist", self, self._panel)
        self._assist.setVisible(show_assist)
        self._model = ModelButton(self, self._panel)
        self._send = ToolAction("submit", "composer.submit", self, self._panel)
        self._mode = ModeControl(parent=self._panel)
        self._panel.installEventFilter(self)
        bind_text(self._mode, "composer.mode", "accessibleName")
        self._mode.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._mode.reduced = reduced_motion
        self._mode_list = ComboBox(parent=self._panel)
        bind_text(self._mode_list, "composer.mode", "accessibleName")
        self._mode_list.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._mode_list.setMinimumWidth(72)
        self._mode_list.setMaximumWidth(144)
        self._tools = (self._add, self._assist, self._model, self._send)
        self._defaults = dict(add=self._add, assist=self._assist, mode=self._mode,
                              model=self._model, submit=self._send)
        self._custom = {}
        self._bindings = {}
        self._hidden = set() if show_assist else {"assist"}
        self._lines = ()
        self._fitting = False
        self._add.clicked.connect(self._request)
        self._assist.toggled.connect(self._assist_changed)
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
        bind_text(self._send, "composer.submit_tip", "toolTip")
        self._sync_send()

    def sizeHint(self):  # noqa: N802
        return QSize(max(self.minimumSizeHint().width(), T("breakpoint.sm")),
                     self._root.sizeHint().height())

    def minimumSizeHint(self):  # noqa: N802
        # 当前行的总宽度不应阻止父布局继续缩窄，否则永远没有机会换行。
        width = max((max(tool.minimumWidth(), tool.minimumSizeHint().width()) for tool in self._custom.values()
                     if isValid(tool) and not tool.isHidden()), default=0)
        return QSize(max(T("space.16") * 3, width + 2 * (T("layout.card.pad_x") + T("space.05"))),
                     self._root.minimumSize().height())

    def _request(self):
        self._add.add_feedback()
        self.add_requested.emit()

    def _sync_send(self):
        ready = bool(self.text().strip()) and not self._submitting and self._feedback <= 0
        self._send.setEnabled(ready)
        if "submit" in self._bindings:
            self._custom["submit"].setEnabled(ready)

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
        self._sync_choice("mode", reset=True)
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
        self._sync_choice("mode")
        self.mode_changed.emit(self.mode())

    def set_models(self, models: Iterable[str], current: str = "") -> None:
        """选项来自宿主，组件不连接模型服务。"""
        options, current = _options(models, current)
        old = self.model()
        self._models = options
        self._model.set_options(options, current)
        self._sync_choice("model", reset=True)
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
            self._sync_choice("model")
            self._fit_modes()
            self.model_changed.emit(model)

    def set_assist_visible(self, visible: bool) -> None:
        self.set_tool_visible("assist", visible)

    def set_assist(self, checked: bool) -> None:
        self._assist.setChecked(checked)

    def assist(self) -> bool:
        return self._assist.isChecked()

    def _assist_changed(self, checked):
        if "assist" in self._bindings:
            button = self._custom["assist"]
            with QSignalBlocker(button):
                button.setChecked(checked)
        self.assist_changed.emit(checked)

    def _validate_tool(self, slot):
        if slot not in self._defaults:
            raise ValueError("工具位置应为 add、assist、mode、model 或 submit")

    def tool_widget(self, slot: str) -> QWidget:
        """返回此位置的控件，包括窄栏自动使用的模式下拉框。"""
        self._validate_tool(slot)
        if slot == "mode" and not self._mode_list.isHidden():
            return self._mode_list
        return self._custom.get(slot, self._defaults[slot])

    def set_tool_visible(self, slot: str, visible: bool) -> None:
        """显隐单个工具，保留草稿及选择。"""
        self._validate_tool(slot)
        if visible:
            self._hidden.discard(slot)
        else:
            self._hidden.add(slot)
        self._fit_modes()

    def set_tool_widget(self, slot: str, widget: QWidget | None, *, bind: bool = True) -> QWidget | None:
        """替换一个工具，传 None 恢复内置控件。返回已隐藏、解除父子关系的旧自定义控件。

        默认绑定按钮、分段和下拉框。其它控件由宿主自行绑定，可用 bind=False
        保留任意自定义控件的选项和行为。编辑器接管所传控件的所有权。
        """
        self._validate_tool(slot)
        old = self._custom.get(slot)
        if widget is old:
            return None
        if widget is not None:
            if not isinstance(widget, QWidget) or not isValid(widget):
                raise TypeError("请传入有效的 QWidget 或 None")
            if (widget is self or widget.isAncestorOf(self) or widget in self._defaults.values()
                    or widget is self._mode_list or widget in self._custom.values()
                    or widget in (self._row, self._panel)
                    or (self.isAncestorOf(widget) and widget.parentWidget() is not self)):
                raise ValueError("工具控件不能复用内部控件、祖先或其它位置的控件")
        if old is not None:
            self._custom.pop(slot)
            if link := self._bindings.pop(slot, None):
                old.disconnect(link)
            old.destroyed.disconnect(self._discard_tools)
            old.hide()
            old.setParent(None)
        if slot == "model":
            self._model.menu.hide()
        if widget is not None:
            widget.setParent(self._panel)
            self._custom[slot] = widget
            widget.destroyed.connect(self._discard_tools)
            if bind:
                self._bind_tool(slot, widget)
        self._fit_modes()
        return old

    def _discard_tools(self):
        """宿主主动销毁自定义工具时，下一轮布局恢复内置控件。"""
        for slot, widget in tuple(self._custom.items()):
            if not isValid(widget):
                self._custom.pop(slot)
                self._bindings.pop(slot, None)
        self._panel.updateGeometry()

    def _bind_tool(self, slot, widget):
        if slot in ("mode", "model") and isinstance(widget, (QComboBox, SegmentedControl)):
            changed = (widget.currentIndexChanged if isinstance(widget, QComboBox)
                       else widget.currentChanged)
            self._bindings[slot] = changed.connect(self._custom_selected)
            self._sync_choice(slot, reset=True)
        elif isinstance(widget, QAbstractButton):
            if slot == "assist":
                with QSignalBlocker(widget):
                    widget.setCheckable(True)
                    widget.setChecked(self.assist())
                self._bindings[slot] = widget.toggled.connect(self.set_assist)
            elif slot == "add":
                self._bindings[slot] = widget.clicked.connect(self._request)
            elif slot == "submit":
                self._bindings[slot] = widget.clicked.connect(self.submit)
                self._sync_send()

    def _custom_selected(self, index):
        if index < 0:
            return
        sender = self.sender()
        if sender is self._custom.get("mode") and index < len(self._modes):
            self.set_mode(self._modes[index])
        elif sender is self._custom.get("model") and index < len(self._models):
            self.set_model(self._models[index])

    def _sync_choice(self, slot, *, reset=False):
        if slot not in self._bindings:
            return
        widget = self._custom[slot]
        options, current = ((self._modes, self.mode()) if slot == "mode"
                            else (self._models, self.model()))
        index = options.index(current) if current else -1
        with QSignalBlocker(widget):
            if isinstance(widget, QComboBox):
                if reset:
                    if isinstance(widget, ComboBox):
                        widget.set_items(options)
                    else:
                        widget.clear()
                        widget.addItems(options)
                widget.setCurrentIndex(index)
            else:
                if reset:
                    widget.set_items(options, emit=False)
                if index >= 0 and widget.current() != index:
                    widget.set_current(index, animate=not (reset or self._reduced_motion), emit=False)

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
        if not hasattr(self, "_lines") or self._fitting:
            return
        self._fitting = True
        try:
            self._arrange_tools()
        finally:
            self._fitting = False

    def _arrange_tools(self):
        # 所有位置共用一份显隐状态。窄栏先收起内置分段，再将放不下的工具换行。
        gap = self._toolbar.spacing()
        room = self.width() - 2 * (self._root.contentsMargins().left() + T("layout.card.pad_x"))
        visible = {}
        for slot, default in self._defaults.items():
            tool = self._custom.get(slot, default)
            if slot in self._hidden:
                continue
            if (slot not in self._custom or slot in self._bindings) and (
                    (slot == "mode" and not self._modes) or (slot == "model" and not self._models)):
                continue
            visible[slot] = tool

        def width(widget):
            if widget is self._mode_list:
                return widget.minimumWidth()
            return max(widget.minimumWidth(), min(widget.maximumWidth(), widget.sizeHint().width()))

        if visible.get("mode") is self._mode:
            needed = self._mode.sizeHint().width()
            if self._mode.maximumWidth() != needed:
                self._mode.setMaximumWidth(needed)
            if sum(width(w) for w in visible.values()) + len(visible) * gap > room:
                visible["mode"] = self._mode_list
        for widget in (*self._defaults.values(), self._mode_list, *self._custom.values()):
            show = widget in visible.values()
            if widget.isHidden() == show:
                widget.setVisible(show)

        lines = []
        used = 0
        for slot, widget in visible.items():
            length = width(widget)
            if not lines or (used + gap + length > room):
                lines.append([])
                used = 0
            lines[-1].append((slot, widget))
            used += length + (gap if len(lines[-1]) > 1 else 0)
        if lines == self._lines:
            return
        self._lines = lines
        while self._toolbar.count():
            row = self._toolbar.takeAt(0).layout()
            while row.count():
                row.takeAt(0)
            row.deleteLater()
        previous = self._editor
        for items in lines:
            row = QHBoxLayout()
            row.setSpacing(gap)
            self._toolbar.addLayout(row)
            for slot, widget in items:
                if slot == "submit":
                    row.addStretch()
                row.addWidget(widget, int(widget in (self._mode, self._mode_list)))
                if widget.focusPolicy() & Qt.TabFocus:
                    QWidget.setTabOrder(previous, widget)
                    previous = widget
            if items[-1][0] != "submit":
                row.addStretch()
        self.updateGeometry()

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
