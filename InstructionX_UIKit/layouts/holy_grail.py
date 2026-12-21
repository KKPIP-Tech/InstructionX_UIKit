# -*- coding: utf-8 -*-
"""圣杯布局预设（SPEC §6）。

经典五区结构：页头 / 页脚 + 左导航侧栏 + 主内容区 + 右信息侧栏，
中间三区置于 ``QSplitter`` 中，拖拽手柄可自由调整宽度。

**API 驱动，无内置假数据**：导航项、页头标题、页脚文案与主 / 侧
内容均由调用方传入；主内容区与右侧栏未设置时显示优雅的空占位
（「在此放置内容」）。

响应式（resizeEvent 中按 SPEC §2.6 断点处理）：

- ``md`` 及以上：左右侧栏同时显示；
- ``sm``：隐藏右侧栏，保留左导航；
- ``xs`` 隐藏两侧栏，在页头的「菜单」中继续访问导航。

示例::

    from InstructionX_UIKit.layouts.holy_grail import create_holy_grail
    win = create_holy_grail(
        title="控制台",
        nav_items=["概览", "分析", "设置"],
        center=my_widget,
    )
    win.show()
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..components import Button
from ..theme import T
from ..tokens import Breakpoint
from ._navigation import CompactMenu, NavigationPane, compact_width
from .helpers import apply_token_font, empty_placeholder

__all__ = ["HolyGrail", "create_holy_grail"]


class HolyGrail(QWidget):
    """圣杯布局：页头 / 页脚 / 双侧栏 / 主区，中间以 QSplitter 可调。

    参数:
        title: 页头标题。
        nav_items: 左导航项文本列表（可选项组，首项默认选中）。
        header_actions: 页头右侧文本按钮列表（如 ``("刷新", "设置")``），
            按钮保存在 ``action_buttons`` 属性中供连接信号。
        footer_note: 页脚左侧说明文本。
        status: 页脚右侧状态文本。
        center: 主内容区控件；``None`` 时显示空占位。
        side: 右侧栏控件；``None`` 时显示空占位。
        parent: 父控件。

    ``resizeEvent`` 中按断点折叠侧栏：``sm`` 隐藏右侧栏，``xs`` 双侧栏隐藏。
    运行期可用 :meth:`set_center` / :meth:`set_side` 更换内容。
    """

    def __init__(self, title="", nav_items=(), header_actions=(),
                 footer_note="", status="", center=None, side=None, parent=None):
        super().__init__(parent)
        self._bp = ""
        self.action_buttons = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSizeConstraints(QLayout.SetNoConstraint, QLayout.SetDefaultConstraint)
        root.setSpacing(0)
        self._splitter = QSplitter(Qt.Horizontal, self)
        self._left = NavigationPane(nav_items, self._splitter)
        self.nav_buttons = self._left.buttons
        self._ratios = {}
        self._header = self._build_header(title, header_actions)
        root.addWidget(self._header)
        self._center_host = self._build_panel()
        self._side_host = self._build_panel()
        self._splitter.addWidget(self._left)
        self._splitter.addWidget(self._center_host)
        self._splitter.addWidget(self._side_host)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.splitterMoved.connect(self._remember)
        root.addWidget(self._splitter, 1)
        self._footer = self._build_footer(footer_note, status)
        root.addWidget(self._footer)
        self.set_center(center)
        self.set_side(side)
        # 初始按宽屏断点构建，首次 resize 时再按实际宽度修正
        self._sync("lg")

    # -- 页头 / 页脚 ------------------------------------------------------
    def _build_header(self, title, header_actions):
        bar = QFrame(self)
        bar.setProperty("role", "topbar")
        lay = QHBoxLayout(bar)
        pad = T("layout.page.pad")
        lay.setContentsMargins(pad, T("space.3"), pad, T("space.3"))
        lay.setSpacing(T("layout.inline.gap"))
        self._compact = CompactMenu(self.nav_buttons, bar)
        lay.addWidget(self._compact)
        self._title_label = None
        if title:
            self._title_label = QLabel(title, bar)
            apply_token_font(self._title_label, "title.md", "semibold")
            self._title_label.setWordWrap(True)
            lay.addWidget(self._title_label)
        lay.addStretch(1)
        for text in header_actions:
            btn = Button(text, variant="text", parent=bar)
            lay.addWidget(btn)
            self.action_buttons.append(btn)
        self._has_header = bool(title or self.action_buttons)
        return bar

    def _build_footer(self, footer_note, status):
        bar = QFrame(self)
        bar.setProperty("role", "canvas")
        lay = QHBoxLayout(bar)
        pad = T("layout.page.pad")
        lay.setContentsMargins(pad, T("space.2"), pad, T("space.2"))
        self._note = QLabel(footer_note, bar)
        self._note.setProperty("role", "secondary")
        self._note.setWordWrap(True)
        self._note.setVisible(bool(footer_note))
        lay.addWidget(self._note)
        lay.addStretch(1)
        self._status = QLabel(status, bar)
        self._status.setWordWrap(True)
        self._status.setTextFormat(Qt.PlainText)
        lay.addWidget(self._status)
        bar.setVisible(bool(footer_note or status))
        return bar

    def set_status(self, text: str) -> None:
        """更新页脚右侧的状态文字。说明和状态同时为空时收起页脚。"""
        self._status.setText(text)
        self._footer.setVisible(bool(self._note.text() or text))

    def _build_panel(self):
        panel = QWidget(self._splitter)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(*(T("layout.page.pad"),) * 4)
        return panel

    def _set_host_content(self, host, widget):
        """把内容控件装入宿主面板（替换旧内容；None 则显示空占位）。"""
        lay = host.layout()
        while lay.count():
            item = lay.takeAt(0)
            old = item.widget()
            if old is not None:
                if old is widget:
                    lay.addWidget(old, 1)
                    return
                old.hide()
                old.setParent(None)
        if widget is None:
            widget = empty_placeholder()
        lay.addWidget(widget, 1)
        widget.show()

    def set_center(self, widget):
        """设置主内容区控件；``None`` 时显示空占位。"""
        self._set_host_content(self._center_host, widget)

    def set_side(self, widget):
        """设置右侧信息栏控件；``None`` 时显示空占位。"""
        self._set_host_content(self._side_host, widget)

    # -- 响应式 ----------------------------------------------------------
    def minimumSizeHint(self):
        """给外层布局报告单栏所需宽度，左右栏随断点单独收起。"""
        size = super().minimumSizeHint()
        menu = self._compact if self.nav_buttons else None
        top = compact_width(self._header, menu, self._title_label, *self.action_buttons)
        bottom = 0 if self._footer.isHidden() else self._footer.minimumSizeHint().width()
        size.setWidth(max(top, bottom, self._center_host.minimumSizeHint().width()))
        return size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync(Breakpoint.from_width(self.width()))

    def _sync(self, bp):
        """按断点折叠侧栏：sm 隐藏右侧栏，xs 双侧栏均隐藏。"""
        if bp == self._bp:
            return
        self._bp = bp
        left = bool(self.nav_buttons) and bp != "xs"
        right = bp not in ("xs", "sm")
        compact = bool(self.nav_buttons) and not left
        self._compact.setVisible(compact)
        self._header.setVisible(self._has_header or compact)
        self._left.setVisible(left)
        self._side_host.setVisible(right)
        self._panes = (left, right)
        # 拖动比例按可见区组合单独保存，避免从小窗切回时覆盖三栏设置。
        weights = self._ratios.get(self._panes, [1 if left else 0, 3, 1 if right else 0])
        total = max(self.width(), T("breakpoint.sm"))
        self._splitter.setSizes([round(value * total / sum(weights)) for value in weights])

    def _remember(self):
        sizes = self._splitter.sizes()
        if (len(sizes) == 3 and sizes[1] and bool(sizes[0]) == self._panes[0]
                and bool(sizes[2]) == self._panes[1]):
            self._ratios[self._panes] = [size / sum(sizes) for size in sizes]


def create_holy_grail(title="", nav_items=(), header_actions=(),
                      footer_note="", status="", center=None, side=None,
                      parent=None) -> QWidget:
    """创建圣杯布局部件（内容全部由调用方传入）。"""
    return HolyGrail(title=title, nav_items=nav_items,
                     header_actions=header_actions, footer_note=footer_note,
                     status=status, center=center, side=side, parent=parent)
