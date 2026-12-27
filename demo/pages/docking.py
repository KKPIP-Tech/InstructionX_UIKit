# -*- coding: utf-8 -*-
"""停靠工作区演示。面板内容、初始布局与临时快照由 Demo 创建。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QWidget

from InstructionX_UIKit.components import Button, ListWidget, TextArea
from InstructionX_UIKit.desktop import DockManager, DockPanelSpec, PanelPlacement, WorkspaceLayout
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


class AutoHideExample(_DockExample):
    """悬停展开与按钮展开共用同一个底部 Dock。"""

    def __init__(self, parent=None):
        super().__init__("自动隐藏与固定", "demo.auto_hide", parent=parent)
        self.document.setPlainText("将指针移到底部「参考资料」的标题上，展开后可以选择一行。")
        self.content = self._list("参考资料", ["排版规范", "主题与字号", "交互与快捷键"])
        self.dock = self.docks.add_panel(
            DockPanelSpec("reference", "参考资料", area="bottom", auto_hide=True,
                          closable=False, movable=False, floatable=False),
            self.content,
        )
        self.expand_button = Button("展开", variant="primary", parent=self)
        self.collapse_button = Button("收起", parent=self)
        self.pin_button = Button("固定面板", parent=self)
        self._build(self.expand_button, self.collapse_button, self.pin_button)
        self.expand_button.clicked.connect(self.dock.reveal_auto_hide)
        self.collapse_button.clicked.connect(self.dock.collapse_auto_hide)
        self.pin_button.clicked.connect(self._toggle)
        self.dock.auto_hide_changed.connect(self._refresh)
        self.dock.auto_hide_visibility_changed.connect(self._refresh)
        self._refresh()

    def _toggle(self):
        self.docks.set_panel_auto_hide("reference", not self.dock.auto_hide_enabled)

    def _refresh(self):
        enabled = self.dock.auto_hide_enabled
        visible = self.dock.auto_hide_revealed
        self.pin_button.setText("固定面板" if enabled else "启用自动隐藏")
        self.expand_button.setEnabled(enabled and not visible)
        self.collapse_button.setEnabled(enabled and visible)
        label = "已展开" if visible else "已收起"
        self.status.setText(f"自动隐藏已开启，内容{label}。" if enabled else "面板已固定。")


def create_auto_hide_page() -> QWidget:
    """自动隐藏面板独立入口。"""
    return make_page(
        "AutoHideDockWidget 自动隐藏面板",
        "移开指针后面板会收起，悬停在标题上可重新展开。也可使用上方按钮操作，或点击「固定」。",
        [AutoHideExample()],
    )


class MissingExample(_DockExample):
    """模拟可选面板在布局恢复后才注册的过程。"""

    def __init__(self, parent=None):
        super().__init__("缺失面板与延迟注册", "demo.missing", parent=parent)
        self.document.setPlainText("即使可选面板缺失，中央文档仍可编辑。")
        self.layout_model = WorkspaceLayout("demo.missing")
        self.layout_model.add_panel(PanelPlacement("review", area="right"))
        self.load_button = Button("加载批注面板", variant="primary", parent=self)
        self.remove_button = Button("模拟面板缺失", parent=self)
        self._build(self.load_button, self.remove_button)
        self.load_button.clicked.connect(self._load)
        self.remove_button.clicked.connect(self._remove)
        self._remove()

    def _remove(self):
        self.docks.remove_panel("review")
        diagnostics = self.docks.restore_layout(self.layout_model, show_missing=True)
        self.status.setText("、".join(diagnostics))
        self.load_button.setEnabled(True)
        self.remove_button.setEnabled(False)

    def _load(self):
        panel = self.docks.add_panel(
            DockPanelSpec("review", "批注", area="right", movable=False,
                          floatable=False, closable=False),
            self._list("批注列表", ["第 1 行    检查用词", "第 3 行    补充示例"]),
        )
        panel.show()
        self.status.setText("已用相同标识的批注面板替换占位，中央文档保持不变。")
        self.load_button.setEnabled(False)
        self.remove_button.setEnabled(True)


def create_missing_page() -> QWidget:
    """缺失面板独立入口。"""
    return make_page(
        "MissingDockPanel 缺失面板",
        "先修改中央文档，再加载批注面板。重复模拟缺失和重新加载，观察正文与停靠位置。",
        [MissingExample()],
    )
