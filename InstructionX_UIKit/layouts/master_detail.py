# -*- coding: utf-8 -*-
"""列表-详情布局预设（SPEC §6）。

左侧条目列表 + 右侧详情面板的经典结构，二者置于 ``QSplitter``
中可拖拽调宽。点击列表项，右侧详情联动刷新。

**API 驱动，无内置假数据**：条目由调用方通过 ``items`` 传入，每项为
``(标题, 摘要, 详情正文)`` 三元组；不传 ``items`` 时列表为空、详情区
显示优雅的空占位（「在此放置内容」）。

响应式（resizeEvent 中按 SPEC §2.6 断点处理）：

- ``md`` 及以上：左右并排（QSplitter 水平）；
- ``xs`` / ``sm``：上下堆叠（QSplitter 垂直，列表在上、详情在下）。

示例::

    from InstructionX_UIKit.layouts.master_detail import create_master_detail
    win = create_master_detail(items=[
        ("产品周报", "本周核心指标回顾", "正文……"),
    ])
    win.show()
"""

from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLayout, QListWidget, QListWidgetItem,
    QScrollArea, QSplitter, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from ..i18n import bind_default, default_text
from ..components import Button
from ..theme import T, ThemeManager
from ..tokens import Breakpoint, TokenState
from .helpers import apply_token_font, empty_placeholder

__all__ = ["MasterDetail", "create_master_detail"]


class _Summary(QStyledItemDelegate):
    """两行摘要使用真实字阶，标题与副文案各自省略，保留列表的键盘导航。"""

    def sizeHint(self, option, index):
        return QSize(T("space.16") * 3, T("space.16"))

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(1, 1, -1, -1)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        focus = bool(option.state & QStyle.State_HasFocus)
        if selected or hover or focus:
            painter.setPen(QPen(QColor(T("color.focus")), 1) if focus else Qt.NoPen)
            painter.setBrush(QColor(T("color.primary.subtle" if selected else "color.bg.muted")))
            painter.drawRoundedRect(rect, T("radius.md"), T("radius.md"))
        pad = T("layout.card.pad_x")
        x, w = rect.x() + pad, max(0, rect.width() - 2 * pad)
        title, summary = index.data(Qt.UserRole) or ("", "")
        primary = "primary" if selected else "text.primary"
        for i, (value, scale, weight, tone) in enumerate((
            (title, "lg", "semibold", primary),
            (summary, "md", "regular", "text.secondary"),
        )):
            if not value:
                continue
            font = TokenState.instance().font(scale, weight)
            painter.setFont(font)
            painter.setPen(QColor(T("color." + tone)))
            h = T("space.6")
            y = rect.y() + (rect.height() - h) // 2
            if title and summary:
                y += (2 * i - 1) * h // 2
            text = QFontMetrics(font).elidedText(value, Qt.ElideRight, w)
            painter.drawText(QRect(x, y, w, h), Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()


class MasterDetail(QWidget):
    """列表-详情布局：左列表右详情，窄断点上下堆叠。

    参数:
        items: 条目列表，每项为 ``(标题, 摘要, 详情正文)`` 三元组；
            ``None`` 或空列表时列表为空、详情区显示空占位。
        title: 列表侧栏标题（如「收件箱」；留空则隐藏）。
        actions: 详情区底部操作按钮，每项为 ``(文本, variant)``；按钮
            保存在 ``action_buttons`` 属性中供连接信号。
        parent: 父控件。

    列表使用 ``QListWidget``；选择列表项时详情联动。``resizeEvent``
    中按断点切换 ``QSplitter`` 方向。运行期可调用 :meth:`set_items`
    更换条目。
    """

    currentChanged = Signal(int)

    def __init__(self, items=None, title="", actions=(), parent=None):
        super().__init__(parent)
        self._bp = ""
        self._items = []
        self.action_buttons = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self._ratios = {}
        root.setSpacing(0)

        self._splitter = QSplitter(Qt.Horizontal)
        self._splitter.addWidget(self._build_master(title))
        self._splitter.addWidget(self._build_detail(actions))
        self._splitter.setCollapsible(0, False)
        self._splitter.setCollapsible(1, False)
        self._splitter.splitterMoved.connect(self._remember)
        root.addWidget(self._splitter, 1)

        self.set_items(items)
        # 初始按宽屏断点构建，首次 resize 时再按实际宽度修正
        self._sync("lg")

    # -- 列表侧 ----------------------------------------------------------
    def _build_master(self, title):
        panel = QWidget(self)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(T("space.3"), T("space.3"), T("space.3"), T("space.3"))
        lay.setSpacing(T("space.2"))
        if title:
            head = QLabel(title)
            apply_token_font(head, "font.title.sm", "font.weight.semibold")
            lay.addWidget(head)
        self._list = QListWidget(panel)
        bind_default(self._list, title or default_text("layout.items"), "accessibleName")
        self._list.setItemDelegate(_Summary(self._list))
        self._list.setMouseTracking(True)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._list.setFrameShape(QFrame.NoFrame)
        self._list.currentRowChanged.connect(self._select)
        ThemeManager.instance().theme_changed.connect(self._list.viewport().update)
        lay.addWidget(self._list, 1)
        return panel

    # -- 详情侧 ----------------------------------------------------------
    def _build_detail(self, actions):
        panel = QWidget(self)
        main = QVBoxLayout(panel)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self._scroll = QScrollArea(panel)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        main.addWidget(self._scroll, 1)
        body = QWidget(self._scroll)
        lay = QVBoxLayout(body)
        lay.setSizeConstraint(QLayout.SetMinimumSize)
        lay.setContentsMargins(*(T("layout.page.pad"),) * 4)
        lay.setSpacing(T("layout.gutter"))

        self._d_title = QLabel(body)
        apply_token_font(self._d_title, "display", "bold")
        self._d_meta = QLabel(body)
        self._d_meta.setProperty("role", "secondary")
        self._d_body = QLabel(body)
        apply_token_font(self._d_body, "lg")
        for line in (self._d_title, self._d_meta, self._d_body):
            line.setTextFormat(Qt.PlainText)
            line.setWordWrap(True)
            line.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(line)

        self._custom = None
        self._slot = QVBoxLayout()
        self._slot.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self._slot)
        self._placeholder = empty_placeholder(parent=body)
        lay.addWidget(self._placeholder, 1)
        self._tail = QWidget(body)
        lay.addWidget(self._tail, 1)
        self._scroll.setWidget(body)

        self._tools = QWidget(panel)
        action_row = QHBoxLayout(self._tools)
        pad = T("layout.page.pad")
        action_row.setContentsMargins(pad, T("space.2"), pad, pad)
        action_row.setSpacing(T("layout.inline.gap"))
        for text, variant in actions:
            btn = Button(text, variant=variant, parent=self._tools)
            action_row.addWidget(btn)
            self.action_buttons.append(btn)
        action_row.addStretch(1)
        main.addWidget(self._tools)
        return panel

    def set_items(self, items):
        """替换全部条目并选中首项。仅索引改变时发出 currentChanged，空列表为 -1。"""
        previous = self.current_index()
        records = [(str(name), str(summary), str(body)) for name, summary, body in (items or [])]
        with QSignalBlocker(self._list):
            self._items = records
            self._list.clear()
            for title, summary, _body in records:
                item = QListWidgetItem(f"{title}\n{summary}")
                item.setData(Qt.UserRole, (title, summary))
                self._list.addItem(item)
            if records:
                self._list.setCurrentRow(0)
        index = self.current_index()
        self._show_detail(index)
        if previous != index:
            self.currentChanged.emit(index)

    def current_index(self) -> int:
        """返回当前行，从 0 开始。空列表返回 -1。"""
        return self._list.currentRow()

    def set_current_index(self, index: int) -> None:
        """选中指定行并更新详情。超出范围时抛出 IndexError。"""
        if not 0 <= index < len(self._items):
            raise IndexError("选择的行超出列表范围")
        self._list.setCurrentRow(index)

    def set_detail_widget(self, widget: QWidget | None) -> QWidget | None:
        """在正文后嵌入一个由调用方更新的控件，传入 None 即可移除。

        该控件跨条目复用。用 currentChanged 连接内容更新。替换时返回已隐藏、
        脱离父级的旧控件，由调用方复用或释放。
        """
        previous = self._custom
        if previous is widget:
            return None
        if previous is not None:
            self._slot.removeWidget(previous)
            previous.hide()
            previous.setParent(None)
        self._custom = widget
        if widget is not None:
            self._slot.addWidget(widget)
            widget.setVisible(self.current_index() >= 0)
        return previous

    def _select(self, row):
        self._show_detail(row)
        self.currentChanged.emit(row)

    def _show_detail(self, row):
        has = 0 <= row < len(self._items)
        lines = (self._d_title, self._d_meta, self._d_body)
        for line, text in zip(lines, self._items[row] if has else ("", "", "")):
            line.setText(text)
            line.setVisible(bool(text))
        self._placeholder.setVisible(not has)
        self._tail.setVisible(has)
        self._tools.setVisible(has and bool(self.action_buttons))
        if self._custom is not None:
            self._custom.setVisible(has)
        self._scroll.verticalScrollBar().setValue(0)

    def _remember(self):
        sizes = self._splitter.sizes()
        if all(sizes):
            self._ratios[self._splitter.orientation()] = sizes[0] / sum(sizes)

    # -- 响应式 ----------------------------------------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync(Breakpoint.from_width(self.width()))

    def _sync(self, bp):
        """按断点切换分栏方向：md 及以上水平，xs/sm 垂直堆叠。"""
        if bp == self._bp:
            return
        self._bp = bp
        horizontal = bp in ("md", "lg", "xl")
        orientation = Qt.Horizontal if horizontal else Qt.Vertical
        self._splitter.setOrientation(orientation)
        extent = self.width() if horizontal else self.height()
        ratio = self._ratios.get(orientation, .34)
        self._splitter.setSizes([round(extent * ratio), round(extent * (1 - ratio))])


def create_master_detail(items=None, title="", actions=(), parent=None) -> QWidget:
    """创建列表-详情布局部件。

    参数:
        items: 条目列表，每项为 ``(标题, 摘要, 详情正文)``；不传时
            列表为空、详情区显示空占位。
        title: 列表侧栏标题。
        actions: 详情区底部操作按钮 ``(文本, variant)`` 列表。
        parent: 父控件，默认 ``None``（作为独立窗口使用）。
    """
    return MasterDetail(items=items, title=title, actions=actions, parent=parent)
