# -*- coding: utf-8 -*-
"""桌面宿主、停靠、页面扩展和组合示例。"""


def workspace_view():
    """把主编辑区、标签页和底部输出组合成一个工作区。

    在两份文档间切换，拖动水平分隔条调整输出区高度。

    标签使用稳定的文档 ID。离开时可读取 splitter_sizes()，在下次构建相同结构后用 restore_splitter_sizes() 恢复。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit import WorkspaceView
    from InstructionX_UIKit.components import TextArea

    workspace = WorkspaceView()
    for key, title in [("notes", "记录"), ("todo", "计划")]:
        workspace.tab_workspace.add_tab(key, TextArea(placeholder=title), title, closable=False)
    workspace.set_bottom_panel(QLabel("已打开两份文档"), "输出")
    workspace.resize(620, 420)
    return workspace


def dock_manager():
    """让主窗口中的工具面板支持停靠、浮动和布局恢复。

    把目录面板拖到右侧，点击恢复布局，观察两个面板回到初始区域。

    DockManager 需要 QMainWindow。先注册各面板，再应用同一工作区的快照。持久化由宿主决定。
    """
    from PySide6.QtWidgets import QLabel, QMainWindow
    from InstructionX_UIKit import DockManager, DockPanelSpec
    from InstructionX_UIKit.components import Button

    window = QMainWindow()
    docks = DockManager(window)
    docks.add_panel(DockPanelSpec("outline", "目录"), QLabel("章节一"))
    docks.add_panel(DockPanelSpec("info", "属性", area="right"), QLabel("作者"))
    reset = Button("恢复布局")
    window.setCentralWidget(reset)
    window.resize(720, 420)
    initial = docks.save_layout()
    reset.clicked.connect(lambda: docks.restore_layout(initial))
    return window


def auto_hide_dock():
    """为偶尔使用的工具面板保留可唤回的边缘入口。

    将鼠标移到收起的输出面板，观察展开和移开后的状态。

    先把面板挂到 QMainWindow，再启用自动隐藏。需要一直可见时传入 set_auto_hide_enabled(False)。
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel, QMainWindow
    from InstructionX_UIKit import AutoHideDockWidget

    window = QMainWindow()
    window.setCentralWidget(QLabel("文档编辑区"))
    panel = AutoHideDockWidget("输出", parent=window)
    panel.setWidget(QLabel("检查完成"))
    window.addDockWidget(Qt.BottomDockWidgetArea, panel)
    panel.set_auto_hide_enabled(True)
    panel.collapse_auto_hide()
    window.resize(640, 360)
    return window


def missing_dock():
    """在恢复布局时保留暂未提供的扩展面板位置。

    查看右侧缺失面板的标识，再点击载入工具，用真实内容替换占位。

    恢复时传入 show_missing=True。扩展就绪后用相同 panel_id 注册面板，不需要删除其他停靠项。
    """
    from PySide6.QtWidgets import QLabel, QMainWindow
    from InstructionX_UIKit import (
        DockManager, DockPanelSpec, MissingDockPanel, PanelPlacement, WorkspaceLayout,
    )
    from InstructionX_UIKit.components import Button

    window = QMainWindow()
    docks = DockManager(window)
    previous = WorkspaceLayout()
    previous.add_panel(PanelPlacement("history", area="right"))
    docks.restore_layout(previous, show_missing=True)
    load = Button("载入工具")

    def mount():
        dock = docks.panel("history")
        if dock is not None and isinstance(dock.widget(), MissingDockPanel):
            docks.add_panel(DockPanelSpec("history", "历史", area="right"), QLabel("已载入"))
            load.setEnabled(False)

    load.clicked.connect(mount)
    window.setCentralWidget(load)
    window.resize(680, 360)
    return window


def tab_workspace():
    """按文档标识管理可以排序、切换和关闭的标签。

    拖动第二个标签调整位置，再点击关闭。首页会一直保留。

    tab_close_requested 提供稳定的 tab_id。宿主先检查改动，再调用 remove_tab()，并处理返回的内容控件。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit import TabWorkspace

    tabs = TabWorkspace()
    tabs.add_tab("start", QLabel("选择一份文档"), "首页", closable=False)
    tabs.add_tab("notes", QLabel("这是可以关闭的页面"), "记录")

    def close_tab(key):
        page = tabs.remove_tab(key)
        if page is not None:
            page.deleteLater()

    tabs.tab_close_requested.connect(close_tab)
    tabs.set_current_tab("notes")
    tabs.resize(480, 240)
    return tabs


def bottom_panel():
    """把输出、问题或调试信息放在可收起的底部区域。

    点击面板的关闭入口，再用显示输出重新打开它。

    用 set_panel_visible() 管理可见性。调用 set_content() 替换正文后，旧控件由宿主决定复用或释放。
    """
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    from InstructionX_UIKit import BottomPanel
    from InstructionX_UIKit.components import Button

    view = QWidget()
    column = QVBoxLayout(view)
    show = Button("显示输出")
    panel = BottomPanel("输出", QLabel("已载入 3 个条目"))
    show.clicked.connect(lambda: panel.set_panel_visible(True))
    column.addWidget(show)
    column.addStretch()
    column.addWidget(panel)
    view.resize(400, 240)
    return view


def floating_panel():
    """把辅助信息显示在独立的非模态窗口中。

    打开工具窗口，移动和调整它，再切回主窗口继续操作。

    保留面板引用以便复用。geometry_state() 返回位置与大小，恢复时可用 restore_geometry()。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit import FloatingPanel
    from InstructionX_UIKit.components import Button

    show = Button("查看工具")
    panel = FloatingPanel("工具", QLabel("此面板可以移到另一块屏幕"), parent=show)
    show.clicked.connect(panel.show_panel)
    return show


def command_palette():
    """让多条命令共享搜索、选择和执行入口。

    打开命令面板，输入“保存”，按回车查看执行反馈。重新打开后按 Esc 退出。

    在 CommandRegistry 中用稳定 ID 注册回调。命令的可用性、上下文和实际操作都交给宿主。
    """
    from InstructionX_UIKit import CommandPalette, CommandRegistry, CommandSpec
    from InstructionX_UIKit.components import Button

    trigger = Button("查找命令")
    commands = CommandRegistry(trigger)
    commands.register(CommandSpec("save", "保存草稿"), lambda: trigger.setText("草稿已保存"))
    commands.register(CommandSpec("reset", "还原"), lambda: trigger.setText("查找命令"))
    palette = CommandPalette(commands, parent=trigger)
    trigger.clicked.connect(palette.open_palette)
    return trigger


def desktop_contributions():
    """注册由宿主按需创建的扩展页面。

    查看扩展页的上下文文字，修改 mount() 传入的项目名并重新运行。

    工厂接收上下文和父控件。用 PageContributionHost 挂载页面，卸载扩展时按 owner 清理关联内容。
    """
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit import (
        PageContribution, PageContributionHost, PageContributionRegistry, TabWorkspace,
    )

    tabs = TabWorkspace(closable=False)
    registry = PageContributionRegistry(tabs)
    registry.register(PageContribution(
        "overview", "项目概览", owner="docs",
        factory=lambda context, parent: QLabel(context["project"], parent),
    ))
    host = PageContributionHost(tabs, registry, parent=tabs)
    host.mount("overview", {"project": "排版指南"}, select=True)
    tabs.resize(440, 240)
    return tabs


def showcase_workbench():
    """把工作区、代码编辑器、日志和停靠面板组合成一扇窗口。

    在中心区编辑文本，调整输出高度，再将目录面板拖出，比较各层的职责。

    应用窗口负责屏幕适配和工作区生命周期。每块区域都接收宿主提供的内容，可以独立替换、测试和恢复。
    """
    from PySide6.QtWidgets import QMainWindow
    from InstructionX_UIKit import DockManager, DockPanelSpec, WorkspaceView, set_screen_adaptation
    from InstructionX_UIKit.code_editor import CodeEditor
    from InstructionX_UIKit.components import ListWidget, LogViewer

    window = QMainWindow()
    set_screen_adaptation(window)
    workspace = WorkspaceView()
    window.setCentralWidget(workspace)
    editor = CodeEditor()
    editor.set_text("print('欢迎使用 UIKit')")
    workspace.tab_workspace.add_tab("main", editor, "main.py", closable=False)
    log = LogViewer()
    log.append_line("工作区已就绪")
    workspace.set_bottom_panel(log, "输出")
    files = ListWidget()
    files.add_item("main.py")
    docks = DockManager(window)
    docks.add_panel(DockPanelSpec("files", "文件"), files)
    window.resize(900, 580)
    return window
