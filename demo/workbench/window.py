# -*- coding: utf-8 -*-
"""从组合工作台专题或独立入口打开的组件预览窗口。"""

from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QActionGroup, QColor, QGuiApplication, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QMainWindow, QMenu, QToolButton, QWidget

from InstructionX_UIKit import set_language, set_screen_adaptation
from InstructionX_UIKit.desktop import (
    CommandPalette, CommandRegistry, CommandSpec, DockManager, DockPanelSpec,
    PageContribution, PageContributionHost, PageContributionRegistry,
    ShortcutManager, WorkspaceLayout, WorkspaceView,
)
from InstructionX_UIKit.icons import get_icon
from InstructionX_UIKit.theme import T, ThemeManager

from .chrome import ComponentList, WorkbenchBar
from .code import UsageView
from .progress import ProgressInspector
from .samples import PreviewStack
from .views import ChartsPage, GraphPage


@dataclass(frozen=True)
class Arrangement:
    """只记录工作区布局。调整过的参数、节点位置和代码草稿独立于布局。"""

    docks: WorkspaceLayout
    sizes: tuple[int, ...]
    bottom: bool
    order: tuple[str, ...]
    tab: str
    item: str


class WorkbenchPalette(CommandPalette):
    """无边框命令面板在透明顶层窗口中自绘圆角底板。"""

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setBrush(QColor(T("color.bg.canvas")))
            painter.setPen(QColor(T("color.border.strong")))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5),
                                    T("radius.lg"), T("radius.lg"))


class ComponentWorkbench(QMainWindow):
    """宣传片中的组件预览工作区。"""

    def __init__(self, parent=None, *, english=False):
        super().__init__(parent, Qt.Window)
        self.setObjectName("componentWorkbench")
        self.setProperty("reusePreview", True)
        self.en = english
        set_language("en_US" if english else "zh_CN", root=self)
        self.setWindowTitle("InstructionX UIKit · " + ("Components" if english else "组件预览"))
        self.setMinimumSize(860, 540)
        self.setDockNestingEnabled(True)
        set_screen_adaptation(self)
        self._default = self._saved = None
        self._open_docks = ()
        self._bottom_height = 198
        self.workspace = WorkspaceView(parent=self)
        self.setCentralWidget(self.workspace)
        self.bar = WorkbenchBar(self, english)
        self.setMenuWidget(self.bar)
        self.dock_manager = DockManager(self, "component-workbench", self)
        self.catalog = ComponentList(self, english)
        self.inspector = ProgressInspector(self, english)
        self.left = self.dock_manager.add_panel(
            DockPanelSpec("components", "Components" if english else "组件列表"), self.catalog)
        self.right = self.dock_manager.add_panel(
            DockPanelSpec("inspector", "Properties" if english else "属性面板", area="right"),
            self.inspector)
        self.tabs = self.workspace.tab_workspace
        self.tabs.setTabsClosable(False)
        self.preview = PreviewStack(self.tabs, self.inspector)
        self.tabs.add_tab("preview", self.preview, "Preview" if english else "预览")
        registry = PageContributionRegistry(self.tabs)
        registry.register(PageContribution(
            "charts", "Charts" if english else "图表", owner="demo",
            factory=lambda context, host: ChartsPage(host, en=context["english"]), closable=False))
        self.contributions = PageContributionHost(self.tabs, registry, parent=self.tabs)
        self.contributions.mount("charts", {"english": english})
        self.graph_page = GraphPage(self.tabs, english)
        self.tabs.add_tab("blueprint", self.graph_page, "Blueprint" if english else "蓝图")

        self.code = UsageView(self.workspace, english)
        self.workspace.set_bottom_panel(self.code, "Python example" if english else "Python 用法")
        self._build_commands()
        self.catalog.chosen.connect(self.select)
        self.preview.navigate.connect(self.select)
        self.inspector.changed.connect(self._show_code)
        self.workspace.current_tab_changed.connect(self._tab_selected)
        self.workspace.bottom_panel_visibility_changed.connect(self._panel_visibility)
        self.left.visibilityChanged.connect(self._panel_visibility)
        self.right.visibilityChanged.connect(self._panel_visibility)
        self.bar.command.clicked.connect(self.open_commands)
        self.bar.tools["settings"].clicked.connect(self._settings)
        self.bar.tools["theme"].clicked.connect(ThemeManager.instance().toggle)
        for key in ("components", "inspector", "code"):
            self.bar.tools[key].clicked.connect(partial(self.commands.execute, key))
        ThemeManager.instance().theme_changed.connect(self._colors)
        self._colors()
        self._show_code()
        self._layout_ready = QTimer(self, singleShot=True)
        self._layout_ready.timeout.connect(self._initial_layout)
        self.place_on_screen(QGuiApplication.primaryScreen())

    def place_on_screen(self, screen):
        """首显前先确定屏幕再设置逻辑尺寸，避免跨屏鼠标位置改变首帧倍率。"""
        size = QSize(1240, 659)
        if screen is not None and QGuiApplication.platformName() not in ("offscreen", "minimal"):
            self.setScreen(screen)
            area = screen.availableGeometry()
            self.move(area.left() + max(0, (area.width() - size.width()) // 2),
                      area.top() + max(0, (area.height() - size.height()) // 2))
        self.resize(size)

    def _colors(self):
        for key, symbol in (("preview", "view-grid"), ("charts", "graph-up"),
                            ("blueprint", "network")):
            self.tabs.setTabIcon(self.tabs.index_of(key),
                                 get_icon(symbol, T("space.4"), T("color.text.secondary")))
        for dock in (self.left, self.right):
            for tool in dock.findChildren(QToolButton):
                symbol = {"qt_dockwidget_closebutton": "xmark",
                          "qt_dockwidget_floatbutton": "maximize"}.get(tool.objectName().lower())
                if symbol:
                    tool.setIcon(get_icon(symbol, T("space.3"), T("color.text.secondary")))
                    tool.setIconSize(QSize(T("space.3"), T("space.3")))
        self.shade.setStyleSheet(f"background-color: {T('color.overlay')};")
        self.palette_window.update()

    def _build_commands(self):
        self.commands = CommandRegistry(self)
        for key, title, name, keys, handler in (
            ("restore.default", "恢复默认布局", "Restore default layout", "Ctrl+1", self.restore_default),
            ("restore.preview", "恢复预览布局", "Restore preview layout", "Ctrl+2", self.restore_preview),
            ("save", "保存当前布局", "Save current layout", "Ctrl+S", self.save_preview),
            ("components", "切换组件列表", "Toggle components", "Ctrl+M", self._toggle_components),
            ("inspector", "切换属性面板", "Toggle inspector", "Ctrl+I", self._toggle_inspector),
            ("code", "切换代码面板", "Toggle code", "Ctrl+J", self._toggle_code),
            ("float", "浮动或停靠属性面板", "Float or dock inspector", None, self._float_inspector),
            ("fit", "适应蓝图视图", "Fit blueprint", None, self._fit_graph),
        ):
            self.commands.register(CommandSpec(key, name if self.en else title,
                                               category="Workspace" if self.en else "工作区",
                                               shortcut=keys), handler)
        self.shortcuts = ShortcutManager(self, self.commands)
        self.search_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.search_shortcut.activated.connect(self.open_commands)
        self.palette_window = WorkbenchPalette(self.commands, parent=self)
        self.palette_window.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
        self.palette_window.setAttribute(Qt.WA_TranslucentBackground)
        self.palette_window.setAttribute(Qt.WA_NoSystemBackground)
        self.palette_window.resize(484, 264)
        self.shade = QWidget(self)
        self.shade.hide()
        self.shade.installEventFilter(self)
        self.palette_window.finished.connect(self.shade.hide)
        self.menu = QMenu(self)
        for spec in self.commands.commands:
            if spec.command_id == "components":
                self.menu.addSeparator()
            title = spec.title + ("\t" + spec.shortcut if spec.shortcut else "")
            action = self.menu.addAction(title)
            action.triggered.connect(partial(self.commands.execute, spec.command_id))
        self.menu.addSeparator()
        modes = self.menu.addMenu("Appearance" if self.en else "主题")
        self.theme_group = QActionGroup(modes)
        for key, title, name in (("light", "亮色", "Light"), ("dark", "暗色", "Dark"),
                                 ("system", "跟随系统", "System")):
            item = modes.addAction(name if self.en else title)
            item.setCheckable(True)
            item.setData(key)
            self.theme_group.addAction(item)
        self.theme_group.triggered.connect(self._choose_theme)

    def _choose_theme(self, action):
        ThemeManager.instance().set_mode(action.data())

    def _settings(self):
        for item in self.theme_group.actions():
            item.setChecked(item.data() == ThemeManager.instance().mode)
        anchor = self.bar.tools["settings"]
        point = QPoint(anchor.width() - self.menu.sizeHint().width(), anchor.height())
        self.menu.popup(anchor.mapToGlobal(point))

    def _position_palette(self):
        self.shade.setGeometry(self.rect())
        position = self.rect().center() - self.palette_window.rect().center()
        self.palette_window.move(self.mapToGlobal(position))

    def open_commands(self):
        self._position_palette()
        self.shade.show()
        self.shade.raise_()
        self.palette_window.open_palette()

    def eventFilter(self, watched, event):
        if watched is getattr(self, "shade", None) and event.type() == QEvent.MouseButtonPress:
            self.palette_window.reject()
            return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "shade", None) and self.shade.isVisible():
            self._position_palette()

    def moveEvent(self, event):
        super().moveEvent(event)
        if getattr(self, "shade", None) and self.shade.isVisible():
            self._position_palette()

    def showEvent(self, event):
        super().showEvent(event)
        for dock in self._open_docks:
            dock.show()
        self._open_docks = ()
        if self._default is None:
            self._layout_ready.start(0)

    def _initial_layout(self):
        if self._default is not None:
            return
        self.resizeDocks([self.left, self.right], [186, 216], Qt.Horizontal)
        self._size_bottom()
        self._default = self._capture()
        self.setFocus(Qt.OtherFocusReason)

    def _capture(self):
        return Arrangement(self.dock_manager.save_layout(), self.workspace.splitter_sizes(),
                           self.workspace.is_bottom_panel_visible(), self.tabs.tab_ids,
                           self.tabs.current_tab_id, self.preview.current)

    def save_preview(self):
        self._saved = self._capture()
        self.bar.command.announce("Layout saved · Ctrl+2" if self.en else "已保存布局 · Ctrl+2")

    def _apply(self, arrangement):
        self.dock_manager.restore_layout(arrangement.docks)
        self.workspace.set_bottom_panel_visible(arrangement.bottom)
        self.workspace.restore_splitter_sizes(arrangement.sizes)
        for index, key in enumerate(arrangement.order):
            current = self.tabs.index_of(key)
            if current != index:
                self.tabs.tabBar().moveTab(current, index)
        self.preview.select(arrangement.item)
        self.tabs.set_current_tab(arrangement.tab)
        self._tab_selected(arrangement.tab)
        self._panel_visibility()

    def restore_default(self):
        self._initial_layout()
        self._apply(self._default)
        self.inspector.preview.setChecked(True)
        for group in self.catalog.groups:
            group.setChecked(True)
        self.catalog.verticalScrollBar().setValue(0)
        self.inspector.verticalScrollBar().setValue(0)

    def restore_preview(self):
        if self._saved is not None:
            self._apply(self._saved)
        else:
            self.restore_default()
            self._float_inspector()

    def _toggle_components(self):
        self.dock_manager.set_panel_visible("components", self.left.isHidden())

    def _toggle_inspector(self):
        self.dock_manager.set_panel_visible("inspector", self.right.isHidden())

    def _toggle_code(self):
        if self.workspace.is_bottom_panel_visible():
            self._bottom_height = self.workspace.splitter_sizes()[1]
        self.workspace.set_bottom_panel_visible(not self.workspace.is_bottom_panel_visible())
        if self.workspace.is_bottom_panel_visible():
            self._size_bottom()

    def _size_bottom(self):
        height = self.workspace.height() - self.workspace.splitter.handleWidth()
        bottom = min(self._bottom_height, height // 3 if not self._default else height)
        self.workspace.restore_splitter_sizes((height - bottom, bottom))

    def _panel_visibility(self):
        self.bar.visible_panels = {key for key, panel in (
            ("components", self.left), ("inspector", self.right)) if not panel.isHidden()}
        if self.workspace.is_bottom_panel_visible():
            self.bar.visible_panels.add("code")
        self.bar.refresh_icons()

    def _float_inspector(self):
        self.right.show()
        if self.right.isFloating():
            self.dock_manager.set_panel_area("inspector", "right")
            return
        anchor = self.mapToGlobal(QPoint(self.width() + T("space.6"), self.bar.height()))
        rect = (anchor.x(), anchor.y(), self.right.width(), self.right.height())
        self.dock_manager.set_panel_area("inspector", "float", floating_geometry=rect)

    def _fit_graph(self):
        self.select("blueprint")
        self.graph_page.canvas.fit_view()

    def _tab_selected(self, tab):
        if tab:
            key = self.preview.current if tab == "preview" else tab
            self.catalog.items[key].setChecked(True)
            self._show_code()

    def select(self, key):
        if key in ("charts", "blueprint"):
            self.tabs.set_current_tab(key)
        else:
            self.preview.select(key)
            self.tabs.set_current_tab("preview")
        self._tab_selected(self.tabs.current_tab_id)

    def _show_code(self):
        tab = self.tabs.current_tab_id
        key = self.preview.current if tab == "preview" else tab
        self.code.display(self.preview.source(key))

    def closeEvent(self, event):
        self._layout_ready.stop()
        self.menu.close()
        self.palette_window.reject()
        # 浮动 Dock 是独立顶层窗口。显式收起，避免宿主关闭后仍会接收输入。
        self._open_docks = tuple(d for d in (self.left, self.right)
                                 if d.isFloating() and not d.isHidden())
        for dock in self._open_docks:
            dock.hide()
        super().closeEvent(event)
