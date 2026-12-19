# -*- coding: utf-8 -*-
"""桌面工作区组件演示。内容、标签恢复和保存策略由 Demo 提供。"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.components import Button, CheckBox, LogViewer, SegmentedControl, TextArea
from InstructionX_UIKit.desktop import (
    BottomPanel, CommandPalette, CommandRegistry, CommandSpec, FloatingPanel,
    TabWorkspace, WorkspaceView,
)
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page


def _status(parent):
    label = QLabel(parent)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    set_font(label, "sm")
    set_property(label, "role", "secondary")
    return label


def _note(parent, title: str, text: str) -> TextArea:
    note = TextArea(placeholder="输入笔记", min_rows=4, parent=parent)
    note.setAccessibleName(title)
    note.setPlainText(text)
    return note


class TabExample(Card):
    """固定首页，最多八个标签，保留最近一次关闭的笔记。"""

    def __init__(self, parent=None):
        super().__init__("临时笔记", parent=parent)
        self.tabs = TabWorkspace(parent=self)
        self.tabs.setMinimumHeight(T("layout.control.h.md") * 8)
        self.add_button = Button("新建笔记", variant="primary", parent=self)
        self.close_button = Button("关闭当前标签", parent=self)
        self.reopen_button = Button("恢复上次关闭", parent=self)
        self.status = _status(self)
        self.layout().addWidget(flow_row(self.add_button, self.close_button, self.reopen_button))
        self.layout().addWidget(self.tabs)
        self.layout().addWidget(self.status)
        self._last = None
        self._serial = 0
        home = _note(self, "使用说明", "首页常驻。其余标签可以编辑、拖动排序和关闭。")
        home.setReadOnly(True)
        self.tabs.add_tab("home", home, "首页", closable=False)
        self.tabs.setTabToolTip(0, "首页固定，不能关闭")
        self.tabs.tab_close_requested.connect(self._close)
        self.tabs.currentChanged.connect(self._refresh)
        self.tabs.tabBar().tabMoved.connect(self._refresh)
        self.add_button.clicked.connect(self._add)
        self.close_button.clicked.connect(self._close_current)
        self.reopen_button.clicked.connect(self._reopen)
        self._add()
        self._add()
        self.tabs.set_current_tab("note-1")

    def _add(self):
        self._serial += 1
        key = f"note-{self._serial}"
        title = f"笔记 {self._serial}"
        self._add_note(key, title, f"{title}\n可以改写这里的内容。")

    def _add_note(self, key, title, text):
        index = self.tabs.add_tab(key, _note(self, title, text), title)
        self.tabs.setTabToolTip(index, "聚焦标签标题后按 Delete 请求关闭")
        self.tabs.set_current_tab(key)
        self._refresh()

    def _close_current(self):
        self._close(self.tabs.current_tab_id)

    def _close(self, key: str):
        if not key or key == "home":
            return
        title = self.tabs.tabText(self.tabs.index_of(key))
        note = self.tabs.remove_tab(key)
        if note is None:
            return
        self._last = (key, title, note.toPlainText())
        note.deleteLater()
        self._refresh()

    def _reopen(self):
        if self._last is None:
            return
        key, title, text = self._last
        self._last = None
        self._add_note(key, title, text)

    def _refresh(self, *_args):
        room = self.tabs.count() < 8
        self.add_button.setEnabled(room)
        self.close_button.setEnabled(self.tabs.current_tab_id != "home")
        self.reopen_button.setEnabled(room and self._last is not None)
        order = "  /  ".join(self.tabs.tab_ids)
        self.status.setText(f"当前标识 {self.tabs.current_tab_id}    标签顺序 {order}")


def create_tabs_page() -> QWidget:
    """标签工作区的独立入口。"""
    return make_page(
        "TabWorkspace 标签工作区",
        "拖动标签可调整顺序，标签标识始终保持不变。修改一条笔记并关闭，再恢复上次关闭的记录。"
        "聚焦标签标题后，用方向键切换，按 Delete 关闭当前笔记。首页固定，此页最多打开 8 个标签。",
        [TabExample()],
    )


class BottomExample(Card):
    """替换内容后交回页面保管，切回来继续编辑。"""

    def __init__(self, parent=None):
        super().__init__("输出与备忘", parent=parent)
        self.choice = SegmentedControl(["输出", "备忘"], parent=self)
        self.choice.setAccessibleName("底部内容")
        self.allow_close = CheckBox("允许隐藏", parent=self)
        self.allow_close.setChecked(True)
        self.show_button = Button("重新显示", parent=self)
        self.output = LogViewer(max_lines=30, parent=self)
        self.output.set_lines(["已载入本地记录", "准备编辑备忘", "切换内容后仍保留本次修改"])
        self.note = _note(self, "底部备忘", "在这里写下检查结果。")
        self.note.hide()
        self.panel = BottomPanel("输出", self.output, parent=self)
        self.panel.setMinimumHeight(T("layout.control.h.md") * 7)
        self.status = _status(self)
        self.layout().addWidget(flow_row(self.choice, self.allow_close, self.show_button))
        self.layout().addWidget(self.panel)
        self.layout().addWidget(self.status)
        self.choice.currentChanged.connect(self._swap)
        self.allow_close.toggled.connect(self.panel.set_closable)
        self.show_button.clicked.connect(self._show)
        self.panel.visibility_changed.connect(self._refresh)
        self._refresh()

    def _swap(self, index):
        content = self.note if index else self.output
        old = self.panel.set_content(content)
        if old is not None:
            old.setParent(self)
            old.hide()
        content.show()
        self.panel.set_title("备忘" if index else "输出")
        self._show()

    def _show(self):
        self.panel.set_panel_visible(True)
        self._refresh()

    def _refresh(self):
        visible = self.panel.is_panel_visible()
        self.show_button.setEnabled(not visible)
        state = "显示中" if visible else "已隐藏"
        self.status.setText(f"当前面板为「{self.panel.title()}」，{state}。")


def create_bottom_page() -> QWidget:
    """底部面板的独立入口。"""
    return make_page(
        "BottomPanel 底部面板",
        "在「备忘」中编辑内容，切到「输出」再返回。点击标题栏的「隐藏」收起面板，再重新显示。",
        [BottomExample()],
    )


class WorkspaceExample(Card):
    """组合中心编辑区和输出面板，示范由宿主保存与还原分隔条位置。"""

    def __init__(self, parent=None):
        super().__init__("文档工作区", parent=parent)
        self.workspace = WorkspaceView(parent=self)
        self.workspace.setMinimumHeight(T("layout.control.h.md") * 14)
        tabs = self.workspace.tab_workspace
        self.output = LogViewer(max_lines=30, parent=self)
        for key, title, body in (
            ("draft", "草稿", "修改此处内容，切换标签观察下方记录。"),
            ("check", "检查清单", "一、调整分隔条高度\n二、记住比例\n三、重新调整后恢复"),
        ):
            tabs.add_tab(key, _note(self, title, body), title, closable=False)
        self.workspace.set_bottom_panel(self.output, "操作记录")
        self.save_button = Button("记住比例", variant="primary", parent=self)
        self.restore_button = Button("恢复比例", parent=self)
        self.restore_button.setEnabled(False)
        self.toggle_button = Button("隐藏底栏", parent=self)
        self.status = _status(self)
        self._saved = None
        self.layout().addWidget(flow_row(self.save_button, self.restore_button, self.toggle_button))
        self.layout().addWidget(self.workspace)
        self.layout().addWidget(self.status)
        self.save_button.clicked.connect(self._save)
        self.restore_button.clicked.connect(self._restore)
        self.toggle_button.clicked.connect(self._toggle)
        self.workspace.current_tab_changed.connect(self._record)
        self.workspace.bottom_panel_visibility_changed.connect(self._visibility)
        self._record()
        self.status.setText("拖动上下两区之间的分隔条，再记住当前比例。")

    def _record(self):
        tabs = self.workspace.tab_workspace
        self.output.append_line(f"当前文档    {tabs.tabText(tabs.currentIndex())}")

    def _save(self):
        self._saved = self.workspace.splitter_sizes()
        self.restore_button.setEnabled(True)
        self.status.setText(f"已记住编辑区与底栏的高度    {self._saved[0]} / {self._saved[1]}")

    def _restore(self):
        self.workspace.set_bottom_panel_visible(True)
        if self._saved and self.workspace.restore_splitter_sizes(self._saved):
            self.status.setText("已按记住的比例恢复分隔条。")

    def _toggle(self):
        self.workspace.set_bottom_panel_visible(not self.workspace.is_bottom_panel_visible())

    def _visibility(self, visible):
        self.save_button.setEnabled(visible)
        self.toggle_button.setText("隐藏底栏" if visible else "显示底栏")


def create_workspace_page() -> QWidget:
    """组合工作区独立入口。"""
    return make_page(
        "WorkspaceView 工作区",
        "上方是可编辑的文档标签，下方是操作记录。可以拖动分隔条，隐藏底栏，再恢复保存的比例。",
        [WorkspaceExample()],
    )


class FloatingExample(Card):
    """以宿主页面保管浮动窗口及最近一次几何快照。"""

    def __init__(self, parent=None):
        super().__init__("浮动备忘", parent=parent)
        self.open_button = Button("打开浮窗", variant="primary", parent=self)
        self.save_button = Button("记住位置和尺寸", parent=self)
        self.save_button.setEnabled(False)
        self.restore_button = Button("恢复浮窗", parent=self)
        self.restore_button.setEnabled(False)
        self.close_button = Button("关闭浮窗", parent=self)
        self.close_button.setEnabled(False)
        self.status = _status(self)
        self.status.setText("尚未打开浮窗。关闭再打开可以继续编辑。")
        self.note = _note(self, "浮动备忘", "在浮窗中编辑这段文字。")
        self.note.setMinimumHeight(T("layout.control.h.md") * 5)
        self.panel = FloatingPanel("浮动备忘", self.note, parent=self)
        self.panel.resize(T("layout.sidebar.w") * 2, T("layout.control.h.md") * 9)
        self._saved = None
        self.layout().addWidget(flow_row(
            self.open_button, self.save_button, self.restore_button, self.close_button,
        ))
        self.layout().addWidget(self.status)
        self.open_button.clicked.connect(self._open)
        self.save_button.clicked.connect(self._save)
        self.restore_button.clicked.connect(self._restore)
        self.close_button.clicked.connect(self.panel.close)
        self.panel.finished.connect(self._closed)

    def _open(self):
        self.panel.show_panel()
        self.save_button.setEnabled(True)
        self.close_button.setEnabled(True)
        self.status.setText("浮窗已打开。拖动标题栏或调整窗口大小后可记住当前布局。")

    def _save(self):
        self._saved = self.panel.geometry_state()
        x, y, width, height = self._saved
        self.restore_button.setEnabled(True)
        self.status.setText(f"已记住位置 ({x}, {y})，尺寸 {width} × {height}。")

    def _restore(self):
        if self._saved and self.panel.restore_geometry(self._saved):
            self._open()
            self.status.setText("已在可用屏幕范围内恢复位置和尺寸。")

    def _closed(self):
        self.save_button.setEnabled(False)
        self.close_button.setEnabled(False)
        self.status.setText("浮窗已关闭，备忘仍保留在当前页面。")

    def hideEvent(self, event):
        if self.panel.isVisible():
            self.panel.close()
        super().hideEvent(event)


def create_floating_page() -> QWidget:
    """浮动面板独立入口。"""
    return make_page(
        "FloatingPanel 浮动面板",
        "打开一个可移动的非模态浮窗。在主页面记住它的位置和尺寸，移动或关闭后再恢复。"
        "切换页面时浮窗会关闭。",
        [FloatingExample()],
    )


class CommandExample(Card):
    """所有命令只修改当前页的笔记。"""

    def __init__(self, parent=None):
        super().__init__("编辑命令", parent=parent)
        self.note = _note(self, "命令面板示例笔记", "一条本地笔记")
        self.note.setMinimumHeight(T("layout.control.h.md") * 5)
        self.commands = CommandRegistry(self)
        self.commands.register(CommandSpec("note.add", "追加一行", "笔记"), self._append)
        self.commands.register(CommandSpec("note.clear", "清空笔记", "笔记"), self.note.clear)
        self.commands.register(CommandSpec("note.reset", "恢复示例", "笔记"), self._reset)
        self.commands.register(CommandSpec("note.select", "选择全部", "选区"), self.note.selectAll)
        self.note.textChanged.connect(self._refresh)
        self._palette = None
        self.open_button = Button("打开命令面板", variant="primary", parent=self)
        self.open_button.clicked.connect(self._open)
        self.status = _status(self)
        self.status.setText("可执行追加、清空、恢复和全选。清空后，依赖笔记内容的命令会禁用。")
        self.layout().addWidget(flow_row(self.open_button))
        self.layout().addWidget(self.note)
        self.layout().addWidget(self.status)

    def _open(self):
        if self._palette is None:
            self._palette = CommandPalette(self.commands, parent=self)
            self._palette.command_selected.connect(self._selected)
        self._palette.open_palette()

    def _append(self):
        self.note.append("由命令面板追加的记录")

    def _reset(self):
        self.note.setPlainText("一条本地笔记")

    def _refresh(self):
        enabled = bool(self.note.toPlainText())
        self.commands.set_enabled("note.clear", enabled)
        self.commands.set_enabled("note.select", enabled)

    def _selected(self, key):
        command = self.commands.command(key)
        self.status.setText(f"已执行「{command.title}」    命令标识 {key}")

    def hideEvent(self, event):
        if self._palette is not None and self._palette.isVisible():
            self._palette.close()
        super().hideEvent(event)


def create_command_page() -> QWidget:
    """命令面板独立入口。"""
    return make_page(
        "CommandPalette 命令面板",
        "打开面板，输入「笔记」或命令标识的一部分。按上下方向键选择，按 Enter 执行，按 Esc 取消。"
        "所有命令只影响本页。",
        [CommandExample()],
    )
