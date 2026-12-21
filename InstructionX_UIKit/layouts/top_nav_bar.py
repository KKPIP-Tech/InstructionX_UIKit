# -*- coding: utf-8 -*-
"""顶部导航栏布局预设（SPEC §6）。

窗口级结构：顶部导航栏（Logo + 菜单 + 搜索框 + 头像）+ 下方内容区。
响应式（按 SPEC §2.6 断点，在 resizeEvent 中处理）：

- ``md`` 及以上显示搜索框，空间放得下时显示完整菜单。
- ``sm`` 保留菜单项，隐藏搜索框。
- ``xs`` 隐藏搜索框。此时或菜单过宽时，将操作折叠至「菜单」按钮。

**API 驱动，无内置假数据**：品牌名、菜单项、搜索提示、头像文本与
内容卡片均由调用方传入；内容区为空时显示优雅的空占位
（「在此放置内容」）。颜色经全局 QSS 动态属性表达，自绘色块在
paintEvent 中实时取 ``T()`` 令牌色，亮 / 暗主题自动跟随。

示例::

    from InstructionX_UIKit.layouts.top_nav_bar import create_top_nav_bar
    win = create_top_nav_bar(
        brand="控制台",
        menu_items=["首页", "产品", "文档"],
        search_placeholder="搜索文档、组件...",
        cards=[("功能模块一", "模块说明。", "color.primary.subtle")],
    )
    win.show()
"""

from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ..components import Button, LineEdit
from ..theme import T
from ..tokens import Breakpoint
from ._navigation import CompactMenu, compact_width
from .helpers import apply_token_font, content_card, empty_placeholder

__all__ = ["TopNavBar", "create_top_nav_bar"]


class TopNavBar(QWidget):
    """顶部导航栏窗口级布局。

    参数:
        brand: 品牌名。可通过 set_brand_widget() 在其前面放入图标。
        menu_items: 顶栏菜单项文本列表；按钮保存在 ``menu_buttons``
            属性中供连接信号。
        search_placeholder: 搜索框占位文本；留空则不创建搜索框。
        user_text: 圆形头像按钮文本（留空则不创建）；按钮保存在
            ``user_button`` 属性中。
        title: 内容区主标题（留空隐藏）。
        subtitle: 内容区副标题（留空隐藏）。
        cards: 内容区卡片列表，每项为 ``(标题, 描述, 色块令牌键)`` 或
            ``QWidget``；空时内容区显示空占位。
        parent: 父控件。

    ``resizeEvent`` 中按 ``Breakpoint.from_width`` 切换顶栏的菜单 /
    搜索可见性与内容卡片区列数。
    """

    def __init__(self, brand="", menu_items=(), search_placeholder="",
                 user_text="", title="", subtitle="", cards=None, parent=None):
        super().__init__(parent)
        self._bp = ""
        self.user_button = None
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        # 顶层窗口须能先收窄再触发断点，不能受上一档菜单最小宽度限制。
        root.setSizeConstraints(QLayout.SetNoConstraint, QLayout.SetDefaultConstraint)
        self._bar = self._build_bar(brand, menu_items, search_placeholder, user_text)
        root.addWidget(self._bar)
        self._body = self._build_body(title, subtitle, cards)
        root.addWidget(self._body, 1)
        self._sync()

    @property
    def search_field(self) -> LineEdit | None:
        """返回顶栏输入框，未提供 search_placeholder 时返回 None。

        连接 textChanged 处理筛选。折叠搜索框会保留输入内容。
        """
        return self._search

    def set_brand_widget(self, widget: QWidget | None) -> QWidget | None:
        """在品牌名前放入自定义控件，传入 None 可移除。

        旧控件会隐藏并脱离布局，返回给调用方复用或调用 deleteLater()。
        """
        previous = self._mark
        if previous is widget:
            return None
        if previous is not None:
            self._bar.layout().removeWidget(previous)
            previous.hide()
            previous.setParent(None)
        self._mark = widget
        if widget is not None:
            self._bar.layout().insertWidget(0, widget)
            widget.show()
        self._sync()
        return previous

    def _build_bar(self, brand, menu_items, search_placeholder, user_text):
        bar = QFrame(self)
        bar.setProperty("role", "topbar")
        lay = QHBoxLayout(bar)
        pad = T("layout.page.pad")
        lay.setContentsMargins(pad, T("space.3"), pad, T("space.3"))
        lay.setSpacing(T("layout.inline.gap"))
        self._mark = None
        self._brand = QLabel(brand, bar)
        apply_token_font(self._brand, "title.sm", "semibold")
        self._brand.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._brand.setVisible(bool(brand))
        lay.addWidget(self._brand)
        lay.addSpacing(T("layout.gutter"))
        self.menu_buttons = [Button(name, variant="text", parent=bar) for name in menu_items]
        for button in self.menu_buttons:
            lay.addWidget(button)
        self._menu_more = CompactMenu(self.menu_buttons, bar)
        lay.addWidget(self._menu_more)
        lay.addStretch(1)
        self._search = None
        if search_placeholder:
            self._search = LineEdit(placeholder=search_placeholder, clearable=True, parent=bar)
            self._search.setMinimumWidth(T("space.16") * 2)
            self._search.setMaximumWidth(T("layout.sidebar.w"))
            lay.addWidget(self._search, 1)
        if user_text:
            self.user_button = Button(user_text, variant="primary", shape="circle", parent=bar)
            lay.addWidget(self.user_button)
        return bar

    def _build_body(self, title, subtitle, cards):
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget(scroll)
        body.setProperty("role", "canvas")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(*(T("layout.page.pad"),) * 4)
        layout.setSpacing(T("layout.gutter"))
        layout.setSizeConstraint(QLayout.SetMinimumSize)
        if title:
            title_label = QLabel(title, body)
            title_label.setWordWrap(True)
            apply_token_font(title_label, "font.display", "font.weight.semibold")
            layout.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle, body)
            subtitle_label.setWordWrap(True)
            subtitle_label.setProperty("role", "secondary")
            layout.addWidget(subtitle_label)

        self._grid = QGridLayout()
        self._grid.setSpacing(T("layout.gutter"))
        cards = list(cards or [])
        if cards:
            self._cards = [
                item if isinstance(item, QWidget) else content_card(
                    *item, chip_min_height=T("space.16") + T("space.2"),
                    chip_expand=True, add_stretch=False)
                for item in cards
            ]
        else:
            self._cards = [empty_placeholder()]
        layout.addLayout(self._grid, 1)
        scroll.setWidget(body)
        return scroll

    def minimumSizeHint(self):
        """宿主最小宽度按菜单折叠、搜索框收起时的顶栏计算。"""
        size = super().minimumSizeHint()
        bar = compact_width(self._bar, self._mark, self._brand if self._brand.text() else None,
                            self._menu_more if self.menu_buttons else None, self.user_button)
        body = self._body.minimumSizeHint().width()
        size.setWidth(max(body, bar + T("layout.gutter")))
        return size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync()

    def _sync(self):
        bp = Breakpoint.from_width(self.width())
        show_search = self._search is not None and bp not in ("xs", "sm")
        if self._search is not None:
            self._search.setVisible(show_search)
        parts = [*self.menu_buttons, self._mark, self.user_button]
        if self._brand.text():
            parts.append(self._brand)
        widths = [max(item.minimumWidth(), item.sizeHint().width())
                  for item in parts if item is not None]
        if show_search:
            widths.append(self._search.minimumWidth())
        needed = (sum(widths) + T("layout.inline.gap") * len(widths)
                  + 2 * T("layout.page.pad") + T("layout.gutter"))
        show_menu = bp != "xs" and self.width() >= needed
        for button in self.menu_buttons:
            button.setVisible(show_menu)
        self._menu_more.setVisible(not show_menu and bool(self.menu_buttons))
        if bp == self._bp:
            return
        self._bp = bp
        cols = 1 if bp == "xs" or len(self._cards) == 1 else 2
        while self._grid.count():
            self._grid.takeAt(0)
        for i, card in enumerate(self._cards):
            self._grid.addWidget(card, i // cols, i % cols)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1 if cols == 2 else 0)


def create_top_nav_bar(brand="", menu_items=(), search_placeholder="",
                       user_text="", title="", subtitle="", cards=None,
                       parent=None) -> QWidget:
    """创建带折叠菜单和可滚动内容区的顶部导航布局。"""
    return TopNavBar(brand=brand, menu_items=menu_items,
                     search_placeholder=search_placeholder,
                     user_text=user_text, title=title, subtitle=subtitle,
                     cards=cards, parent=parent)
