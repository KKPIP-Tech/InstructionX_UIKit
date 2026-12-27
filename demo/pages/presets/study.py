# -*- coding: utf-8 -*-
"""侧栏学习清单，目录、勾选进度与手册跳转均由示例维护。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QBoxLayout, QWidget

from InstructionX_UIKit.components import Button, CheckBox, ProgressBar, Switch
from InstructionX_UIKit.layouts import SidebarLayout
from InstructionX_UIKit.theme import T

from ...brand import BrandMark
from ...manual.primitives import Rule, column, label
from ..layout_samples import SIDEBAR_NAV_ITEMS
from .common import Symbol, row

_TRACKS = (
    ("快速入门", "home", "primary", (
        ("认识设计令牌", "tokens"), ("试试按钮", "button"), ("查看图标库", "icon_library"),
    )),
    ("组件交互", "component", "success", (
        ("按住确认", "hold_to_button"), ("多步流程", "dot_flow"),
        ("调用链瀑布图", "trace_waterfall"), ("附件编辑", "attachment_composer"),
    )),
    ("数据展示", "stats-report", "warning", (
        ("柱状图", "charts#example/bar"), ("折线图", "charts#example/line"),
        ("散点图", "charts#example/scatter"),
    )),
    ("页面组织", "view-grid", "primary", (
        ("卡片目录", "card_grid"), ("三栏阅读器", "split_panel"), ("仪表盘", "dashboard_grid"),
    )),
    ("动画练习", "play", "danger", (
        ("淡入效果", "anim_property#example/fade_in"), ("弹性弹出", "anim_property#example/spring_pop"),
        ("绘制对勾", "anim_painted#example/CheckDraw"),
    )),
)


class Study(SidebarLayout):
    navigate_requested = Signal(str)

    def __init__(self):
        self.page = QWidget()
        super().__init__(brand="学习清单", nav_items=SIDEBAR_NAV_ITEMS, content=self.page)
        self.set_brand_widget(BrandMark())
        self._index = 0
        self._done = {"tokens"}
        for i, button in enumerate(self.nav_buttons):
            button.clicked.connect(lambda checked, x=i: self._select(x))
        body = column(self.page, "space.4")
        body.setContentsMargins(*(T("layout.page.pad"),) * 4)
        head = row("space.3")
        self.symbol = Symbol(self.page, "home")
        head.addWidget(self.symbol)
        self.title = label(self.page, "", "title.lg", "bold", wrap=True)
        head.addWidget(self.title, 1)
        body.addLayout(head)
        self.count = label(self.page, "", "md", role="secondary", wrap=True)
        body.addWidget(self.count)
        self.progress = ProgressBar(parent=self.page)
        self.progress.setAccessibleName("本组完成进度")
        body.addWidget(self.progress)
        self.lines = []
        self._buttons = []
        for i in range(max(len(group[-1]) for group in _TRACKS)):
            line = QWidget(self.page)
            entry = column(line, "space.3")
            entry.addWidget(Rule(line))
            tools = row()
            box = CheckBox(parent=line)
            box.clicked.connect(lambda checked, index=i: self._set_done(index, checked))
            tools.addWidget(box)
            tools.addStretch(1)
            link = Button("学习", variant="link", parent=line)
            link.clicked.connect(lambda checked, index=i: self._learn(index))
            tools.addWidget(link)
            entry.addLayout(tools)
            self.lines.append((line, box, link))
            self._buttons.append((tools, link))
            body.addWidget(line)
        self.all_done = label(self.page, "已完成这组练习。", "lg", role="secondary", wrap=True)
        body.addWidget(self.all_done)

        self.options = QWidget(self.page)
        settings = column(self.options, "space.4")
        tools = row()
        tools.addWidget(label(self.options, "只看未完成", "lg"))
        tools.addStretch(1)
        self.only_open = Switch(parent=self.options)
        self.only_open.setAccessibleName("只看未完成")
        tools.addWidget(self.only_open)
        settings.addLayout(tools)
        self.clear = Button("清空学习进度", parent=self.options)
        self.clear.clicked.connect(self._clear)
        settings.addWidget(self.clear, 0, Qt.AlignLeft)
        body.addWidget(self.options)
        body.addStretch(1)
        self._select(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._align_links()

    def toggle_sidebar(self):
        super().toggle_sidebar()
        self._align_links()

    def _align_links(self):
        cramped = self.width() - self._sidebar.width() < T("layout.sidebar.w")
        for buttons, link in self._buttons:
            buttons.setDirection(QBoxLayout.TopToBottom if cramped else QBoxLayout.LeftToRight)
            buttons.setAlignment(link, Qt.AlignLeft if cramped else Qt.AlignRight)

    def _select(self, index):
        self._index = index
        settings = index == len(_TRACKS)
        if settings:
            title, symbol, tone, items = "学习偏好", "settings", "primary", ()
        else:
            title, symbol, tone, items = _TRACKS[index]
        self.title.setText(title)
        self.symbol.name, self.symbol.tone = symbol, tone
        self.symbol.update()
        self.options.setVisible(settings)
        self.progress.setVisible(not settings)
        visible = 0
        for i, (line, box, link) in enumerate(self.lines):
            if i >= len(items):
                line.hide()
                continue
            name, key = items[i]
            checked = key in self._done
            box.setText(name)
            box.setChecked(checked)
            link.setAccessibleName("学习" + name)
            show = not checked or not self.only_open.isChecked()
            line.setVisible(show)
            visible += int(show)
        self.all_done.setVisible(not settings and not visible)
        if settings:
            self.clear.setEnabled(bool(self._done))
            self.count.setText(f"本次预览已完成 {len(self._done)} 条练习。")
        else:
            done = sum(key in self._done for _, key in items)
            self.count.setText(f"已完成 {done} / {len(items)}   ·   点「学习」打开教程。")
            self.progress.setValue(round(100 * done / len(items)))

    def _set_done(self, index, done):
        key = _TRACKS[self._index][-1][index][1]
        if done:
            self._done.add(key)
        else:
            self._done.discard(key)
        self._select(self._index)

    def _learn(self, index):
        self.navigate_requested.emit(_TRACKS[self._index][-1][index][1])

    def _clear(self):
        self._done.clear()
        self._select(self._index)
