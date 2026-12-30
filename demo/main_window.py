# -*- coding: utf-8 -*-
"""InstructionX UIKit 开发手册。按需创建原生示例，保留页面状态与导航历史。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut, QSurface
from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMainWindow, QSizePolicy, QVBoxLayout, QWidget

from InstructionX_UIKit import __version__, set_screen_adaptation
from InstructionX_UIKit._theme_refresh import DeferredStyle
from InstructionX_UIKit.components.segmented import SegmentedControl
from InstructionX_UIKit.theme import T, ThemeManager, set_property

from .brand import BrandMark, window_icon
from .manual.article import attach
from .manual.catalog import GROUP_ALIASES, groups, topics
from .manual.overview import Overview, TopicIndex
from .manual.outline import Outline
from .manual.primitives import Link, label
from .manual.sidebar import Sidebar
from .manual.start import GettingStarted
from .pages import NAV


class _Path(QFrame):
    """上层目录始终可见，当前位置只显示文字。"""

    navigate_requested = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(T("space.1"))
        self.home = Link("开发手册", "home", self, scale="md", tone="text.secondary")
        self.group = Link("", "", self, scale="md", tone="text.secondary")
        self.home.requested.connect(self.navigate_requested)
        self.group.requested.connect(self.navigate_requested)
        self._first = label(self, "/", "lg", role="tertiary")
        self._last = label(self, "/", "lg", role="tertiary")
        self.title = label(self, "", "md", "semibold")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row.addWidget(self.home)
        row.addWidget(self._first)
        row.addWidget(self.group)
        row.addWidget(self._last)
        row.addWidget(self.title, 1)

    def show_path(self, key):
        topic = topics().get(key)
        self.home.setVisible(key != "home")
        self._first.setVisible(key != "home")
        self.group.setVisible(topic is not None)
        self._last.setVisible(topic is not None)
        if topic:
            group = groups()[topic.group]
            self.group.target = group.route
            self.group.setText(group.title)
            self.group.setAccessibleName(group.title)
            title = topic.name or topic.title
        elif key.startswith("group/"):
            title = groups()[key.split("/", 1)[1]].title
        else:
            title = {"home": "开发手册", "start": "快速开始"}.get(key, key)
        self.title.setText(title)
        self.title.setToolTip(title)
        return title


def _prepare_rhi_surface(window):
    app = QGuiApplication.instance()
    if app is None or app.platformName() in ("offscreen", "minimal", "minimalegl"):
        return
    # Qt 6.11/macOS 把 QWidget 顶层强制设为 MetalSurface 后，QRhiWidget 与
    # WebEngine 离屏帧会在 beginOffscreenFrame 崩溃；Cocoa 顶层交给 Qt 自管理。
    # Wayland 上提前创建原生句柄后再替换表面，首次挂载 QRhiWidget 时可能阻塞。
    # 由 Qt 按平台和实际子视口初始化，避免在组合器接管前改变表面类型。
    if app.platformName() == "cocoa" or app.platformName().startswith("wayland"):
        return
    api = QQuickWindow.graphicsApi()
    surface = {
        QSGRendererInterface.GraphicsApi.Direct3D11: QSurface.Direct3DSurface,
        QSGRendererInterface.GraphicsApi.Vulkan: QSurface.VulkanSurface,
        QSGRendererInterface.GraphicsApi.Metal: QSurface.MetalSurface,
        QSGRendererInterface.GraphicsApi.OpenGL: QSurface.OpenGLSurface,
    }.get(api)
    if surface is None:
        return
    window.winId()
    handle = window.windowHandle()
    if handle is not None and handle.surfaceType() != surface:
        # 首次嵌入 RHI 子控件时再切换会销毁重建可见顶层窗口。
        handle.setSurfaceType(surface)


class MainWindow(QMainWindow):
    """Demo 主窗口（1440x900）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        _prepare_rhi_surface(self)
        self.setWindowIcon(window_icon())
        self.resize(1440, 900)
        self.setMinimumSize(1080, 680)
        set_screen_adaptation(self)
        self._page_cache = {}   # page_key -> QWidget
        self._syncing = False   # 主题切换控件同步防抖
        self._current = None    # 当前 page_key
        self._location = ""

        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_topbar())

        body = QWidget(central)
        set_property(body, "role", "plain")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)
        self._sidebar = Sidebar(body)
        self._sidebar.navigate_requested.connect(self.navigate)
        self._sidebar.location_requested.connect(self.locate)
        body_lay.addWidget(self._sidebar)

        self._stack_host = QWidget(body)
        set_property(self._stack_host, "role", "canvas")
        stack_lay = QVBoxLayout(self._stack_host)
        stack_lay.setContentsMargins(0, 0, 0, 0)
        stack_lay.setSpacing(0)
        self._stack = _Stacked(self._stack_host)
        stack_lay.addWidget(self._stack)
        body_lay.addWidget(self._stack_host, 1)
        self._outline = Outline(body, self._contents)
        body_lay.addWidget(self._outline)
        root.addWidget(body, 1)

        self._history = []
        self._index = -1
        self._factories = {key: factory for _, _, pages in NAV for key, _, factory in pages}
        self._factories.update(home=Overview, start=GettingStarted)
        for group in groups().values():
            self._factories[group.route] = lambda section=group: TopicIndex(section)
        for keys, slot in (("Ctrl+K", self._search), ("Alt+Left", self.back),
                           ("Alt+Right", self.forward), ("Alt+Home", self._home)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(slot)
        self.navigate("home")
        self.setFocus(Qt.OtherFocusReason)

    def _home(self):
        self.navigate("home")

    def _search(self):
        self._sidebar.show()
        self._adapt_outline()
        search = self._sidebar._search
        search.setFocus(Qt.ShortcutFocusReason)
        search.selectAll()

    def _toggle_sidebar(self):
        self._sidebar.setVisible(self._sidebar.isHidden())
        self._adapt_outline()

    def _adapt_outline(self):
        width = self.centralWidget().width()
        if not self._sidebar.isHidden():
            width -= self._sidebar.width()
        self._outline.adapt(width)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_outline"):
            self._adapt_outline()

    def _build_topbar(self) -> QWidget:
        """在同一行显示品牌、阅读路径与主题按钮。"""
        bar = QFrame(self)
        set_property(bar, "role", "topbar")
        bar.setFixedHeight(T("layout.topbar.h"))
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, T("layout.page.pad"), 0)
        row.setSpacing(T("space.1"))
        brand = QWidget(bar)
        brand.setFixedWidth(T("layout.sidebar.w"))
        left = QHBoxLayout(brand)
        left.setContentsMargins(T("layout.page.pad"), 0, T("layout.gutter"), 0)
        left.setSpacing(T("layout.gutter"))
        left.addWidget(BrandMark(brand))
        name = Link("InstructionX UIKit", "home", brand, tone="text.primary", scale="title.sm",
                    weight="semibold", pad="space.1", height="space.8")
        name.requested.connect(self.navigate)
        left.addWidget(name)
        left.addStretch()
        row.addWidget(brand)
        self._nav_toggle = self._tool(bar, "layout-left", "显示或隐藏导航", self._toggle_sidebar)
        self._back = self._tool(bar, "nav-arrow-left", "后退（Alt + ←）", self.back)
        self._forward = self._tool(bar, "nav-arrow-right", "前进（Alt + →）", self.forward)
        for tool in (self._nav_toggle, self._back, self._forward):
            row.addWidget(tool)
        row.addSpacing(T("space.2"))
        self._path = _Path(bar)
        self._path.navigate_requested.connect(self.navigate)
        row.addWidget(self._path, 1)
        self._contents = Link("本页内容", parent=bar, after="nav-arrow-down",
                              scale="md", pad="space.2")
        row.addWidget(self._contents)

        tm = ThemeManager.instance()
        version = label(bar, __version__.replace("-v", " v", 1), "sm", "medium", "tertiary")
        row.addWidget(version)
        row.addSpacing(T("space.3"))
        self._theme_seg = SegmentedControl(
            ["亮色", "暗色"], current=int(tm.effective_mode == "dark"), parent=bar)
        self._theme_seg.setAccessibleName("手册主题")
        self._theme_seg.currentChanged.connect(self._on_seg)
        tm.theme_changed.connect(self._on_theme_changed)
        row.addWidget(self._theme_seg)
        return bar

    @staticmethod
    def _tool(parent, symbol, name, callback):
        button = Link("", parent=parent, symbol=symbol, pad="space.2", tone="text.secondary")
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.clicked.connect(callback)
        return button

    def _on_seg(self, index: int):
        """分段控件 -> 切换主题。"""
        if self._syncing:
            return
        ThemeManager.instance().set_mode("light" if index == 0 else "dark")

    def _on_theme_changed(self, mode: str):
        """主题 -> 同步分段控件（含程序内其它入口切换时）。"""
        target = 0 if mode == "light" else 1
        if self._theme_seg.current() != target:
            self._syncing = True
            self._theme_seg.set_current(target, animate=False)
            self._syncing = False

    # -- 页面切换 -----------------------------------------------------------
    def _prewarm_page(self, page_key: str) -> bool:
        """预创建指定页面，不改变选中项或阅读历史。"""
        factory = self._factories.get(page_key)
        if factory is None:
            return False
        self._load_page(page_key, factory)
        return True

    def navigate(self, page_key: str) -> None:
        """分类页、入门页与原有演示页共用同一个跳转入口。"""
        key, _, location = page_key.partition("#")
        self.locate(key, location)

    def locate(self, key, location=""):
        """让目录、检索和阅读历史共享同一套页内定位。"""
        if key in GROUP_ALIASES:
            location = location or GROUP_ALIASES[key]
            key = "group/advanced"
        factory = self._factories.get(key)
        if factory is not None:
            self.show_page(key, factory, location=location)

    def back(self):
        if self._index > 0:
            self._index -= 1
            self.navigate(self._history[self._index])

    def forward(self):
        if self._index + 1 < len(self._history):
            self._index += 1
            self.navigate(self._history[self._index])

    def _remember(self, key):
        if self._index < 0 or self._history[self._index] != key:
            del self._history[self._index + 1:]
            self._history.append(key)
            self._history = self._history[-128:]
            self._index = len(self._history) - 1
        self._back.setEnabled(self._index > 0)
        self._forward.setEnabled(self._index + 1 < len(self._history))

    def closeEvent(self, event):
        runner = getattr(self, "_example_runner", None)
        if runner is not None:
            runner.close()
        super().closeEvent(event)

    def show_page(self, page_key: str, factory, *, location=""):
        """懒加载并切换到指定演示页（公开，供测试遍历调用）。"""
        page = self._load_page(page_key, factory)
        previous = self._stack._current
        if previous is not page:
            deactivate = getattr(previous, "on_ui_deactivated", None)
            if callable(deactivate):
                deactivate()
        self._stack.setCurrentWidget(page)
        self._current = page_key
        self._location = location
        # 图表页首次即有预览。记住实际图名，后退到首项时才能还原那张图。
        anchor = location
        if page_key == "charts" and not anchor and hasattr(page, "gallery"):
            anchor = page.gallery.directory.route
        self._remember(page_key + ("#" + anchor if anchor else ""))
        title = self._path.show_path(page_key)
        self.setWindowTitle(f"{title} · InstructionX UIKit")
        self._sidebar.set_active(page_key)
        if previous is not page:
            activate = getattr(page, "on_ui_activated", None)
            if callable(activate):
                activate()
        if hasattr(page, "article"):
            page.article.locate(location)
            chooser = page.article.chooser
            if chooser and chooser._current:
                caption = chooser._current.label
                self._path.title.setText(caption)
                self._path.title.setToolTip(caption)
                self.setWindowTitle(f"{caption} · InstructionX UIKit")
        self._outline.bind(page)
        self._adapt_outline()
        if isinstance(page, TopicIndex):
            page.locate(location, self._outline)

    def _load_page(self, page_key: str, factory) -> QWidget:
        """首次访问时创建并缓存页面。"""
        if page_key not in self._page_cache:
            page = attach(factory(), page_key)
            if hasattr(page, "article"):
                page.article.navigate_requested.connect(self.navigate)
            if hasattr(page, "navigate_requested"):
                page.navigate_requested.connect(self.navigate)
            self._page_cache[page_key] = page
            self._stack.addWidget(page)
        return self._page_cache[page_key]

    # -- 供测试使用的导航访问 ----------------------------------------------
    def nav_leaves(self):
        """返回 [(page_key, page_title, item)]，覆盖导航全部叶子页。"""
        leaves = []
        for _cat_key, _cat_title, pages in NAV:
            for key, title, _factory in pages:
                item = self._sidebar._items.get(key)
                if item is not None:
                    leaves.append((key, title, item))
        return leaves

    def select_leaf(self, item):
        """选中指定导航项（测试遍历用，兼容旧版 tree_item 入参）。"""
        self.navigate(item._page_key)


class _Stacked(QWidget):
    """保留访问过的页面，只让当前页面参与尺寸计算。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._styles = {}
        self._current = None

    def addWidget(self, widget):  # noqa: N802 - 兼容 QStackedWidget 接口
        widget.setParent(self)
        widget.hide()
        self._styles[widget] = DeferredStyle(widget)
        self._styles[widget].suspend()
        return widget

    def setCurrentWidget(self, widget):  # noqa: N802
        if self._current is widget:
            return
        if self._current is not None:
            self._current.hide()
            # 抓取窗口时 Qt 会临时重新计算隐藏子树的布局。旧页保留父对象，
            # 但不再占用布局槽位，避免工作台等隐藏页挤掉当前页的一半。
            self._lay.removeWidget(self._current)
            self._styles[self._current].suspend()
        self._current = widget
        self._lay.addWidget(widget)
        self._styles[widget].resume()
        widget.show()
