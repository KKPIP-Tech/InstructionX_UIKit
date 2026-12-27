# -*- coding: utf-8 -*-
"""分栏面板布局预设（SPEC §6）。

三栏 ``QSplitter``（导航 / 列表 / 内容），栏宽可拖拽调整，并「记忆比例」：
用户拖动分栏后，窗口尺寸再变化时仍按用户调整后的比例分配宽度。

**API 驱动，无内置假数据**：导航项、列表条目与内容区均由调用方传入；
列表为空时不预填任何示例行，内容区未设置时显示优雅的空占位
（「在此放置内容」）。

响应式（resizeEvent 中按 SPEC §2.6 断点处理）：

- ``md`` 及以上：三栏并排；
- ``sm``：隐藏导航栏，保留列表 + 内容两栏；
- ``xs`` 仅保留内容栏。隐藏的导航和列表仍可通过紧凑菜单和选择框操作。

示例::

    from InstructionX_UIKit.layouts.split_panel import create_split_panel
    win = create_split_panel(
        nav_items=["工作台", "项目", "设置"],
        list_items=["季度总结", "里程碑计划"],
        content=my_widget,
    )
    win.show()
"""

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLayout,
    QListWidget,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..i18n import bind_text
from ..components import ComboBox
from ..theme import T
from ..tokens import Breakpoint
from ._navigation import CompactMenu, NavigationPane, compact_width
from .helpers import empty_placeholder

__all__ = ["SplitPanel", "create_split_panel"]


class SplitPanel(QWidget):
    """分栏面板：QSplitter 三栏，拖拽调宽并记忆比例。

    参数:
        nav_items: 左栏导航项文本列表（可选项组，首项默认选中）；
            按钮保存在 ``nav_buttons`` 属性中供连接信号。
        list_items: 中栏列表条目文本列表（空列表则不预填任何行）。
        content: 右栏内容区控件；``None`` 时显示空占位。
        parent: 父控件。

    ``splitterMoved`` 时记录各栏比例；``resizeEvent`` 中断点变化立即
    按记忆比例重排，同断点内的窗口缩放则防抖（QTimer 单次触发）到
    拖拽结束后再统一分配，避免拖拽期间高频 ``setSizes``。运行期可用
    :meth:`set_content` 更换内容区。
    """

    def __init__(self, nav_items=(), list_items=(), content=None, parent=None):
        super().__init__(parent)
        self._bp = ""
        self._ratios = [0.2, 0.3, 0.5]  # 初始栏宽比例（用户拖拽后更新）
        self._split_ratios = {}
        root = QVBoxLayout(self)
        root.setSizeConstraints(QLayout.SetNoConstraint, QLayout.SetDefaultConstraint)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._splitter = QSplitter(Qt.Horizontal, self)
        self._panes = [
            NavigationPane(nav_items),
            self._build_list(list_items),
            self._build_content(),
        ]
        for pane in self._panes:
            self._splitter.addWidget(pane)
        self.nav_buttons = self._panes[0].buttons
        self._splitter.setChildrenCollapsible(False)
        root.addWidget(self._build_compact())
        self._splitter.splitterMoved.connect(self._remember)
        root.addWidget(self._splitter, 1)
        # 同断点内缩放防抖：resize 结束后统一按记忆比例分配一次
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(80)
        self._resize_timer.timeout.connect(self._apply_sizes)
        self.set_content(content)
        # 目标可见性（自行跟踪：窗口未 show 时 isVisible() 恒为 False，不可依赖）
        self._visible = [True, True, True]
        # 初始按宽屏断点构建，首次 resize 时再按实际宽度修正
        self._sync("lg")

    # -- 三栏 ------------------------------------------------------------
    def _build_compact(self):
        self._toolbar = QFrame(self)
        self._toolbar.setProperty("role", "topbar")
        line = QHBoxLayout(self._toolbar)
        line.setContentsMargins(*(T("layout.inline.gap"),) * 4)
        line.setSpacing(T("layout.inline.gap"))
        self._menu = CompactMenu(self.nav_buttons, self._toolbar)
        line.addWidget(self._menu)
        self._selector = ComboBox(parent=self._toolbar)
        bind_text(self._selector, "layout.select", "accessibleName")
        # 共享模型。列表增删、重命名或更换图标会在窄屏入口同步显示。
        model = self.list_widget.model()
        self._selector.setModel(model)
        self._selector.activated.connect(self.list_widget.setCurrentRow)
        self.list_widget.currentRowChanged.connect(self._selector.setCurrentIndex)
        model.rowsInserted.connect(self._update_compact)
        model.rowsRemoved.connect(self._update_compact)
        model.modelReset.connect(self._update_compact)
        line.addWidget(self._selector, 1)
        line.addStretch()
        return self._toolbar

    def _update_compact(self):
        menu = not self._visible[0] and bool(self.nav_buttons)
        selector = not self._visible[1] and self.list_widget.count() > 0
        self._menu.setVisible(menu)
        self._selector.setVisible(selector)
        self._toolbar.setVisible(menu or selector)
        self._selector.setCurrentIndex(self.list_widget.currentRow())

    def _build_list(self, list_items):
        pane = QWidget(self)
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(*(T("layout.inline.gap"),) * 4)
        self.list_widget = QListWidget(pane)
        bind_text(self.list_widget, "layout.list", "accessibleName")
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.setTextElideMode(Qt.ElideRight)
        if list_items:
            self.list_widget.addItems(list_items)
            self.list_widget.setCurrentRow(0)
        lay.addWidget(self.list_widget, 1)
        return pane

    def _build_content(self):
        pane = QWidget(self)
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(*(T("layout.page.pad"),) * 4)
        lay.setSpacing(T("space.3"))
        return pane

    def set_content(self, widget):
        """设置右栏内容区控件；``None`` 时显示空占位。"""
        lay = self._panes[2].layout()
        while lay.count():
            item = lay.takeAt(0)
            old = item.widget()
            if old is not None:
                old.hide()
                old.setParent(None)
        if widget is None:
            widget = empty_placeholder()
        lay.addWidget(widget, 1)
        widget.show()

    # -- 比例记忆 --------------------------------------------------------
    def _remember(self, *_args):
        """拖拽手柄后记录当前各栏宽度比例。"""
        sizes = self._splitter.sizes()
        total = sum(sizes)
        if total > 0 and all(bool(size) == vis for size, vis in zip(sizes, self._visible)):
            self._split_ratios[tuple(self._visible)] = [size / total for size in sizes]

    def _apply_sizes(self):
        """按记忆比例把当前分栏宽度分配给可见栏。"""
        visible = [i for i, vis in enumerate(self._visible) if vis]
        width = max(self._splitter.width(), T("space.16") * 4)
        # 可见栏按原比例归一化后分配
        ratios = self._split_ratios.get(tuple(self._visible), self._ratios)
        weight = sum(ratios[i] for i in visible) or 1.0
        sizes = []
        for i in range(len(self._panes)):
            if i in visible:
                sizes.append(round(width * ratios[i] / weight))
            else:
                sizes.append(0)
        self._splitter.setSizes(sizes)

    # -- 响应式 ----------------------------------------------------------
    def minimumSizeHint(self):
        """单栏时导航与列表在工具栏内，保留正文所需的宽度。"""
        size = super().minimumSizeHint()
        menu = self._menu if self.nav_buttons else None
        selector = self._selector if self.list_widget.count() else None
        top = compact_width(self._toolbar, menu, selector)
        size.setWidth(max(top, self._panes[2].minimumSizeHint().width()))
        return size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        bp = Breakpoint.from_width(self.width())
        if bp != self._bp:
            self._sync(bp)  # 断点变化：立即重排并按记忆比例分配
        else:
            # 同断点内窗口缩放：防抖到拖拽结束后统一按记忆比例分配
            # （避免拖拽期间每个 resize 事件都全量 setSizes）
            self._resize_timer.start()

    def _sync(self, bp):
        """按断点设置栏数：md 及以上三栏，sm 两栏，xs 单栏。"""
        if bp == self._bp:
            return
        self._bp = bp
        self._visible = [bp in ("md", "lg", "xl"), bp in ("sm", "md", "lg", "xl"), True]
        self._update_compact()
        for pane, vis in zip(self._panes, self._visible):
            pane.setVisible(vis)
        self._apply_sizes()


def create_split_panel(nav_items=(), list_items=(), content=None, parent=None) -> QWidget:
    """创建分栏面板布局部件。

    参数:
        nav_items: 左栏导航项文本列表。
        list_items: 中栏列表条目文本列表。
        content: 右栏内容区控件；不传时显示空占位。
        parent: 父控件，默认 ``None``（作为独立窗口使用）。
    """
    return SplitPanel(nav_items=nav_items, list_items=list_items,
                      content=content, parent=parent)
