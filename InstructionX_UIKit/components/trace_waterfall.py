# -*- coding: utf-8 -*-
"""调用链瀑布图，提供分组、检索、详情、聚合统计和可控制的回放。"""

from collections.abc import Iterable, Mapping

from PySide6.QtCore import QEvent, QRectF, QSize, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QBrush, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..i18n import bind_default, bind_text, default_text, text_value, tr, watch
from ..icons import get_icon
from ..theme import T, ThemeManager, set_font, set_property
from ..tokens import TokenState
from ._mixin import SizeMixin
from ._trace_model import TraceModel, TraceSpan, TraceStats, finite
from ._trace_paint import color, group_color
from ._trace_view import TraceView
from .combo_box import ComboBox
from .icon_button import IconButton
from .line_edit import LineEdit

__all__ = ["TraceSpan", "TraceStats", "TraceWaterfall"]


class _LegendButton(SizeMixin, QAbstractButton):
    """图例项可悬停预览、点击锁定，也可通过键盘聚焦。"""

    preview = Signal(object)

    def __init__(self, text, choice, index, parent):
        super().__init__(parent)
        self.choice = choice
        self.index = index
        self.setText(text)
        self.setToolTip(text.replace("<", "＜"))
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        set_property(self, "role", "plain")
        set_font(self, "sm")
        self.set_size("md")

    def _apply_size(self, size):
        self.setFixedHeight(self._control_height(size))
        self.setMaximumWidth(self.sizeHint().width())

    def sizeHint(self):  # noqa: N802
        width = 32 + self.fontMetrics().horizontalAdvance(self.text())
        return QSize(max(self.height(), width), self.height())

    def enterEvent(self, event):  # noqa: N802
        self.preview.emit(self.choice)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.preview.emit(None)
        super().leaveEvent(event)

    def paintEvent(self, event):  # noqa: N802
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            rect = QRectF(self.rect())
            p.setPen(QPen(color("focus"), 1) if self.hasFocus() else Qt.NoPen)
            p.setBrush(color("primary.subtle") if self.isChecked() or self.underMouse() else Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), T("radius.sm"), T("radius.sm"))
            kind = self.choice[0]
            p.setPen(Qt.NoPen)
            p.setBrush(color("danger") if kind == "failed" else group_color(self.index))
            if kind == "wait":
                p.setBrush(QBrush(color("text.secondary"), Qt.BDiagPattern))
            p.drawRoundedRect(QRectF(6, rect.center().y() - 4, 14, 8), 3, 3)
            p.setPen(color("text.primary" if self.isChecked() else "text.secondary"))
            p.drawText(rect.adjusted(24, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class TraceWaterfall(QWidget):
    """用相对秒数呈现调用区间，播放只影响显示，不发起任何调用。

    默认显示整条记录，可用 replay() 从头回放。费用和令牌计数来自调用方，
    暂停后仍可折叠、检索、查看详情和拖动标尺。
    """

    position_changed = Signal(float)
    playing_changed = Signal(bool)
    finished = Signal()
    span_activated = Signal(str)
    detail_closed = Signal(str)
    collapsed_changed = Signal(str, bool)

    def __init__(self, spans: Iterable[TraceSpan | Mapping] = (), *, title: str = "",
                 cost_unit: str = "", show_stats: bool = True, speed: float = 1.0,
                 empty_text: str = default_text("trace.empty"), reduced_motion: bool = False, parent=None):
        super().__init__(parent)
        set_property(self, "role", "card")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._root = QVBoxLayout(self)
        self._root.setSpacing(0)
        inset = T("space.05")
        self._root.setContentsMargins(inset, inset, inset, inset)
        self._title = QLabel(self)
        self._title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._title.setTextFormat(Qt.PlainText)
        set_font(self._title, "title.sm", "semibold")
        self.set_title(title)
        self._search = LineEdit(clearable=True, parent=self)
        bind_text(self._search, "trace.search", "placeholderText")
        bind_text(self._search, "trace.search_name", "accessibleName")
        self._search.setMaximumWidth(T("layout.sidebar.w"))
        self._search.setMinimumWidth(100)
        self._search.installEventFilter(self)
        header = self._bar()
        header.addWidget(self._title, 1)
        header.addWidget(self._search, 1)

        self._view = TraceView(reduced_motion, self)
        self._view.cost_unit = str(cost_unit)
        self._view.empty_text = text_value(empty_text)
        self._view.show_stats = bool(show_stats)
        self._view.setMinimumHeight(T("space.16") * 4)
        self._root.addWidget(self._view, 1)
        self.setFocusProxy(self._view)
        self._find = QShortcut(QKeySequence.StandardKey.Find, self)
        self._find.setContext(Qt.WidgetWithChildrenShortcut)
        self._find.activated.connect(self.focus_search)
        self._play = IconButton(shape="circle", parent=self)
        self._restart = IconButton(shape="circle", parent=self)
        bind_text(self._restart, "trace.restart", "accessibleName")
        bind_text(self._restart, "trace.restart", "toolTip")
        self._rate = ComboBox(parent=self)
        bind_text(self._rate, "trace.speed", "accessibleName")
        self._rate.setMinimumContentsLength(4)
        footer = self._footer = self._bar()
        footer.addWidget(self._play)
        footer.addWidget(self._restart)
        footer.addWidget(self._rate)
        footer.addStretch(1)
        self._legends = QHBoxLayout()
        self._legends.setSpacing(T("space.05"))
        self._buttons = []
        footer.addLayout(self._legends)
        self._compact = ComboBox(parent=self)
        self._compact.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._compact.setMinimumWidth(84)
        self._compact.setMaximumWidth(158)
        bind_text(self._compact, "trace.filter", "accessibleName")
        footer.addWidget(self._compact, 1)
        self._choice = None
        self._compact.currentIndexChanged.connect(self._select_choice)
        self._play.clicked.connect(self._toggle_play)
        self._restart.clicked.connect(self.replay)
        self._rate.currentIndexChanged.connect(self._change_rate)
        self._search.textChanged.connect(self._filter)
        self._view.playing_changed.connect(self._sync_play)
        self._view.playing_changed.connect(self.playing_changed)
        self._view.position_changed.connect(self.position_changed)
        self._view.span_activated.connect(self.span_activated)
        self._view.detail_closed.connect(self.detail_closed)
        self._view.collapsed_changed.connect(self.collapsed_changed)
        self._view.finished.connect(self.finished)
        ThemeManager.instance().theme_changed.connect(self._theme)
        TokenState.instance().token_changed.connect(self._theme)
        self._theme()
        self.set_speed(speed)
        self.set_spans(spans)
        watch(self)

    def _bar(self):
        row = QHBoxLayout()
        x = T("layout.card.pad_x")
        y = T("layout.card.pad_top")
        row.setContentsMargins(x, y, x, y)
        row.setSpacing(T("layout.inline.gap"))
        self._root.addLayout(row)
        return row

    def sizeHint(self):  # noqa: N802
        return QSize(T("breakpoint.md"), T("space.16") * 7)

    def _theme(self, *_):
        self._search.set_prefix_icon(get_icon("search", 16, T("color.text.secondary")))
        self._restart.set_icon(get_icon("restart", 16, T("color.text.primary")))
        self._sync_play()
        for button in self._buttons:
            button.update()

    def _toggle_play(self):
        self.pause() if self.is_playing() else self.play()

    def _sync_play(self):
        playing = self.is_playing()
        self._play.set_icon(get_icon("pause" if playing else "play", 16, T("color.text.primary")))
        text = tr(self, "trace.pause" if playing else "trace.play")
        self._play.setAccessibleName(text)
        self._play.setToolTip(tr(self, "trace.play_tip", action=text))

    def _change_rate(self, index):
        if index >= 0:
            self._view.speed = self._rate.itemData(index)
            self._view._pulse(self._view._head)
            self._view._wake()

    def _filter(self, *_):
        if self._view._highlight and (self._choice is not None or self._search.text()):
            self._view._clear_selection()
            if not isValid(self):
                return
        self._view.filter(self._search.text(), self._choice)

    def _select_choice(self, index):
        self._choice = self._compact.itemData(index)
        for button in self._buttons:
            button.setChecked(button.choice == self._choice)
        self._filter()

    def _preview_choice(self, choice):
        self._view.filter(self._search.text(), choice or self._choice)

    def _click_choice(self):
        button = self.sender()
        if button in self._buttons:
            index = self._buttons.index(button) + 1
            self._compact.setCurrentIndex(0 if self._choice == button.choice else index)

    def _retranslate(self):
        # 图例只更新标签，保留筛选值、键盘焦点、当前高亮和播放位置。
        self._sync_play()
        with QSignalBlocker(self._compact), QSignalBlocker(self._rate):
            for i in range(self._rate.count()):
                self._rate.setItemText(i, tr(self, "trace.rate", rate=self._rate.itemData(i)))
            for i in range(self._compact.count()):
                choice = self._compact.itemData(i)
                if choice is None:
                    text = tr(self, "trace.all")
                elif choice[0] == "group":
                    continue
                else:
                    text = tr(self, "trace.wait" if choice[0] == "wait" else "trace.failed")
                self._compact.setItemText(i, text)
                if i and self._buttons:
                    button = self._buttons[i - 1]
                    button.setText(text)
                    button.setToolTip(text.replace("<", "＜"))
                    button.setMaximumWidth(button.sizeHint().width())
        self._fit_legend()

    def _build_legend(self, *, keep_choice=False):
        model = self._view.model
        signature = (model.groups, model.has_children, model.has_failures)
        if keep_choice and signature == self._legend_signature:
            return
        self._legend_signature = signature
        previous = self._choice if keep_choice else None
        for button in self._buttons:
            self._legends.removeWidget(button)
            button.hide()
            button.deleteLater()
        self._buttons.clear()
        choices = [(name, ("group", name)) for name in model.groups]
        if model.has_children:
            choices.append((tr(self, "trace.wait"), ("wait", "")))
        if model.has_failures:
            choices.append((tr(self, "trace.failed"), ("failed", "")))
        selected = 0
        with QSignalBlocker(self._compact):
            self._compact.clear()
            self._compact.addItem(tr(self, "trace.all"), None)
            for i, (text, choice) in enumerate(choices):
                self._compact.addItem(text, choice)
                if choice == previous:
                    selected = i + 1
                if len(choices) <= 8:
                    btn = _LegendButton(text, choice, i, self)
                    if self.property("density"):
                        set_property(btn, "density", self.property("density"))
                        btn.set_size(self._play.size_name())
                    btn.preview.connect(self._preview_choice)
                    btn.clicked.connect(self._click_choice)
                    self._buttons.append(btn)
                    self._legends.addWidget(btn)
            self._compact.setCurrentIndex(selected)
        self._select_choice(selected)
        self._fit_legend()

    def _fit_legend(self):
        padding = self._root.contentsMargins().left() + self._footer.contentsMargins().left()
        controls = self._play.width() + self._restart.width() + self._rate.sizeHint().width()
        room = self.width() - controls - 2 * padding - 4 * self._footer.spacing()
        required = sum(b.sizeHint().width() for b in self._buttons)
        required += max(0, len(self._buttons) - 1) * self._legends.spacing()
        full = bool(self._buttons) and required <= room
        for button in self._buttons:
            button.setVisible(full)
        self._compact.setVisible(not full and self._compact.count() > 1)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit_legend()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.LayoutRequest:
            self._fit_legend()
        return result

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._search and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self._search.clear()
            self._view._clear_selection()
            if isValid(self):
                self._view.setFocus()
            return True
        return super().eventFilter(obj, event)

    def set_title(self, title: str) -> None:
        self._title.setText(title)
        self._title.setToolTip(title.replace("<", "＜"))
        bind_default(self, title or default_text("trace.name"), "accessibleName")

    def set_spans(self, spans: Iterable[TraceSpan | Mapping]) -> None:
        """校验后整体替换并定位到结束时刻，保留查询、倍速和动效偏好。"""
        model = TraceModel(spans)
        self._view.set_model(model)
        if not isValid(self) or self._view.model is not model:
            return
        self._build_legend()
        self._sync_controls()

    def _sync_controls(self):
        model = self._view.model
        for control in (self._play, self._restart, self._rate):
            control.setEnabled(model.end > 0)
        self._search.setEnabled(bool(model.spans))

    def append_span(self, span: TraceSpan | Mapping, *, follow: bool | None = None) -> None:
        """追加单个区间。默认只在停留于末尾且未固定详情时跟随。"""
        self.append_spans((span,), follow=follow)

    def append_spans(self, spans: Iterable[TraceSpan | Mapping], *,
                     follow: bool | None = None) -> None:
        """原子追加一批区间，保留播放、检索、选择和折叠。拖动标尺优先于跟随。"""
        if follow is not None and not isinstance(follow, bool):
            raise TypeError("follow 只接受 True、False 或 None")
        view = self._view
        if follow is None:
            follow = not view.playing and not view._pinned and view.position >= view.model.end
        added = view.model.append(spans)
        if not added:
            return
        self._build_legend(keep_choice=True)
        self._sync_controls()
        view.rows_appended(added, follow and not view._scrubbing)

    def spans(self) -> tuple[TraceSpan, ...]:
        return self._view.model.spans

    def span(self, span_id: str) -> TraceSpan | None:
        return self._view.model.by_id.get(span_id)

    def stats(self) -> TraceStats:
        return self._view.stats

    def set_stats_visible(self, visible: bool) -> None:
        self._view.show_stats = bool(visible)
        self._view._geometry()
        self._view.update()

    def set_query(self, text: str) -> None:
        self._search.setText(text)

    def query(self) -> str:
        return self._search.text()

    def focus_search(self) -> None:
        self._search.setFocus(Qt.ShortcutFocusReason)
        self._search.selectAll()

    def clear_highlights(self) -> None:
        """清除搜索、图例高亮和详情，保留播放位置和折叠状态。"""
        self._search.clear()
        self._compact.setCurrentIndex(0)
        self._filter()
        self._view._clear_selection()

    def reveal_span(self, span_id: str, *, pin: bool = True, highlight: bool = False) -> bool:
        """定位到区间末尾。可在固定详情期间按标识临时突出此行，关闭时恢复。"""
        if highlight and not pin:
            raise ValueError("临时高亮需要固定详情")
        if highlight and self.span(span_id) is not None:
            self.clear_highlights()
            if not isValid(self):
                return False
        return self._view.reveal(span_id, pin=pin, highlight=highlight)

    def set_collapsed(self, span_id: str, collapsed: bool) -> bool:
        return self._view.set_collapsed(span_id, bool(collapsed))

    def is_collapsed(self, span_id: str) -> bool:
        return span_id in self._view.collapsed

    def set_reduced_motion(self, reduced: bool) -> None:
        self._view.set_reduced_motion(reduced)

    def reduced_motion(self) -> bool:
        return self._view.reduced_motion()

    def duration(self) -> float:
        return self._view.model.end

    def position(self) -> float:
        return self._view.position

    def seek(self, seconds: float) -> None:
        self._view.seek(seconds)

    def is_playing(self) -> bool:
        return self._view.playing

    def play(self) -> None:
        self._view.play()

    def pause(self) -> None:
        self._view.pause()

    def replay(self) -> None:
        self._view.replay()

    def speed(self) -> float:
        return self._view.speed

    def set_speed(self, speed: float) -> None:
        value = finite(speed, "播放倍速")
        if value <= 0:
            raise ValueError("播放倍速必须大于零")
        # 额外只保留当前自定义速度，避免反复赋值使菜单无限增长。
        rates = sorted({0.5, 1.0, 1.5, 2.0, 4.0, value})
        with QSignalBlocker(self._rate):
            self._rate.clear()
            for rate in rates:
                self._rate.addItem(tr(self, "trace.rate", rate=rate), rate)
            self._rate.setCurrentIndex(rates.index(value))
        self._view.speed = value
        self._fit_legend()
