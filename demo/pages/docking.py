# -*- coding: utf-8 -*-
"""停靠工作区演示。面板内容、初始布局与临时快照由 Demo 创建。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QWidget

from InstructionX_UIKit.components import Button, ListWidget, TextArea
from InstructionX_UIKit.desktop import DockManager, DockPanelSpec, WorkspaceLayout
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page


class _DockExample(Card):
    """只在本页中嵌入 QMainWindow，用户显式浮动时才出现独立窗口。"""

    def __init__(self, title: str, workspace_id: str, parent=None):
        super().__init__(title, parent=parent)
        self.host = QMainWindow(self, Qt.Widget)
        self.host.setWindowFlags(Qt.Widget)
        self.host.setDockNestingEnabled(True)
        self.host.setMinimumHeight(T("layout.control.h.md") * 12)
        self.document = TextArea(placeholder="输入笔记", parent=self.host)
        self.document.setAccessibleName("中央编辑区")
        self.host.setCentralWidget(self.document)
        self.docks = DockManager(self.host, workspace_id)
        self.status = QLabel(self)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        set_property(self.status, "role", "secondary")
        set_font(self.status, "sm")

    def _list(self, name, items):
        listing = ListWidget(parent=self.host)
        listing.setAccessibleName(name)
        listing.add_items(items)
        return listing

    def _build(self, *buttons):
        self.layout().addWidget(flow_row(*buttons))
        self.layout().addWidget(self.host)
        self.layout().addWidget(self.status)

    def hideEvent(self, event):
        # 浮动的 QDockWidget 是工具窗口，必须随示例页一同消失。
        for key in self.docks.panel_ids:
            dock = self.docks.panel(key)
            if dock.isFloating() and not dock.isHidden():
                dock.hide()
        super().hideEvent(event)


class DockExample(_DockExample):
    """停靠、浮动、合并和拆分均通过可复用 DockManager 完成。"""

    def __init__(self, parent=None):
        super().__init__("停靠布局", "demo.docks", parent=parent)
        self.document.setPlainText("这里是中央编辑区。\n拖动两侧标题栏，或用上方按钮切换布局。")
        self.outline = self.docks.add_panel(
            DockPanelSpec("outline", "文档目录"),
            self._list("文档目录", ["项目概览", "界面说明", "键盘操作"]),
        )
        self.tools = self.docks.add_panel(
            DockPanelSpec("tools", "工具", area="right"),
            self._list("工具列表", ["文本格式", "段落间距", "页面边距"]),
        )
        self.group_button = Button("合并标签", variant="primary", parent=self)
        self.split_button = Button("上下拆分", parent=self)
        self.float_button = Button("浮动工具", parent=self)
        self.reset_button = Button("左右停靠", parent=self)
        self.save_button = Button("保存布局", parent=self)
        self.restore_button = Button("恢复布局", parent=self)
        self.restore_button.setEnabled(False)
        self.group_button.clicked.connect(self._group)
        self.split_button.clicked.connect(self._split)
        self.float_button.clicked.connect(self._float)
        self.reset_button.clicked.connect(self._reset)
        self.save_button.clicked.connect(self._save)
        self.restore_button.clicked.connect(self._restore)
        self._saved = None
        self._build(
            self.group_button, self.split_button, self.float_button,
            self.reset_button, self.save_button, self.restore_button,
        )
        self.status.setText("初始为左右停靠。保存的布局只保留在当前页面。")

    def _prepare(self):
        for key in self.docks.panel_ids:
            dock = self.docks.panel(key)
            if dock.isFloating():
                self.docks.set_panel_area(key, self.docks.spec(key).area)
            dock.show()

    def _group(self):
        self._prepare()
        self.docks.tabify_panels(("outline", "tools"))
        self.tools.raise_()
        self.status.setText("目录和工具已合并为标签，可点击「上下拆分」分开。")

    def _split(self):
        self._prepare()
        if self.docks.split_panel("tools", "outline", "vertical"):
            self.status.setText("工具位于目录下方。拖动分隔条调整高度。")
        else:
            self.status.setText("无法拆分，请先点击「左右停靠」。")

    def _float(self):
        self.tools.show()
        self.tools.setFloating(True)
        self.tools.raise_()
        self.status.setText("工具已浮动。可以拖回停靠区域，或点击「左右停靠」。")

    def _reset(self):
        for key in self.docks.panel_ids:
            self.docks.set_panel_area(key, self.docks.spec(key).area)
            self.docks.set_panel_visible(key, True)
        self.status.setText("已恢复左右停靠，各面板内容保持不变。")

    def _save(self):
        self._saved = self.docks.save_layout().to_dict()
        self.restore_button.setEnabled(True)
        self.status.setText("已记住当前布局。可以改变停靠位置、尺寸或关闭面板后再恢复。")

    def _restore(self):
        if self._saved is not None:
            problems = self.docks.restore_layout(WorkspaceLayout.from_dict(self._saved))
            self.status.setText("、".join(problems) or "已恢复保存的布局。")


def create_dock_page() -> QWidget:
    """停靠管理器独立入口。"""
    return make_page(
        "DockManager 停靠管理",
        "拖动标题栏可以改变面板位置。先合并标签，再上下拆分，调整分隔条并保存布局。"
        "关闭面板或切换到左右停靠后，可以恢复布局。",
        [DockExample()],
    )
