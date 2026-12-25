# -*- coding: utf-8 -*-
"""页面 UI 贡献注册、工厂和 owner 生命周期测试。"""

from __future__ import annotations

import gc
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QToolBar,
    QWidget,
)
from shiboken6 import isValid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (
    DENSITY_PROFILES,
    PageContribution,
    PageContributionHost,
    PageContributionRegistry,
    CommandContribution,
    CommandContributionHost,
    CommandContributionRegistry,
    CommandRegistry,
    NavigationContribution,
    NavigationContributionHost,
    NavigationContributionRegistry,
    MenuContribution,
    MenuContributionHost,
    MenuContributionRegistry,
    ToolbarContribution,
    ToolbarContributionHost,
    ToolbarContributionRegistry,
    PanelContribution,
    PanelContributionHost,
    PanelContributionRegistry,
    DockManager,
    TabWorkspace,
)
from InstructionX_UIKit.components import NavMenu
from tests.perf.qt_window_check import checked_callbacks


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def metadata_and_registration() -> None:
        events: list[tuple[str, str]] = []
        registry = PageContributionRegistry()
        registry.registered.connect(lambda page_id: events.append(("add", page_id)))
        registry.unregistered.connect(
            lambda page_id: events.append(("remove", page_id))
        )
        first = PageContribution(
            page_id="editor",
            title="编辑器",
            owner="plugin_a",
            version="2.1",
            icon="code",
            factory=lambda context, parent: QLabel(
                str(context["text"]), parent
            ),
            closable=False,
        )
        second = PageContribution(
            page_id="settings",
            title="设置",
            owner="plugin_b",
            factory=lambda _context, parent: QWidget(parent),
        )
        assert registry.register(first) is first
        assert registry.register(second) is second
        assert registry.page_ids == ("editor", "settings")
        assert registry.contribution("editor") is first
        assert registry.owner_page_ids("plugin_a") == ("editor",)
        assert registry.owner_page_ids("missing") == ()
        assert first.version == "2.1"
        assert first.icon == "code"
        assert not first.closable
        assert events == [("add", "editor"), ("add", "settings")]
        assert registry.unregister("settings")
        assert not registry.unregister("settings")
        assert events[-1] == ("remove", "settings")

    def visibility_creation_and_destroy() -> None:
        destroyed: list[QWidget] = []
        registry = PageContributionRegistry()
        contribution = PageContribution(
            page_id="conditional",
            title="条件页面",
            owner="plugin_a",
            factory=lambda context, parent: QLabel(context["title"], parent),
            destroy=destroyed.append,
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        )
        registry.register(contribution)
        hidden = {"visible": False, "enabled": True, "title": "隐藏"}
        assert not registry.is_visible("conditional", hidden)
        assert registry.is_enabled("conditional", hidden)
        assert registry.create("conditional", hidden) is None

        context = {"visible": True, "enabled": False, "title": "内容"}
        assert registry.is_visible("conditional", context)
        assert not registry.is_enabled("conditional", context)
        parent = QWidget()
        widget = registry.create("conditional", context, parent)
        assert isinstance(widget, QLabel)
        assert widget.parent() is parent
        assert widget.text() == "内容"
        assert registry.destroy("conditional", widget)
        assert destroyed == [widget]
        assert not registry.destroy("missing", widget)

    def conflicts_and_invalid_factories() -> None:
        registry = PageContributionRegistry()
        try:
            registry.register(
                PageContribution("duplicate", "一", factory=lambda _c, _p: QWidget())
            )
            registry.register(
                PageContribution("duplicate", "二", factory=lambda _c, _p: QWidget())
            )
        except ValueError as exc:
            assert "已存在" in str(exc)
        else:
            raise AssertionError("重复页面 ID 未被拒绝")

        try:
            registry.register(PageContribution("no-factory", "缺失"))
        except ValueError as exc:
            assert "factory" in str(exc)
        else:
            raise AssertionError("缺失工厂未被拒绝")

        invalid = PageContribution(
            "invalid-result", "错误返回", factory=lambda _c, _p: object()  # type: ignore
        )
        registry.register(invalid)
        try:
            registry.create("invalid-result")
        except TypeError as exc:
            assert "QWidget" in str(exc)
        else:
            raise AssertionError("非 QWidget 工厂返回未被拒绝")

        try:
            registry.create("missing")
        except KeyError as exc:
            assert "未注册" in str(exc)
        else:
            raise AssertionError("未注册页面未抛出 KeyError")

    def owner_cleanup_is_idempotent() -> None:
        registry = PageContributionRegistry()
        for page_id, owner in (("a", "plugin_a"), ("b", "plugin_b"), ("c", "plugin_a")):
            registry.register(
                PageContribution(
                    page_id,
                    page_id,
                    owner=owner,
                    factory=lambda _context, parent: QWidget(parent),
                )
            )
        assert registry.clear_owner("plugin_a") == ("a", "c")
        assert registry.page_ids == ("b",)
        assert registry.clear_owner("plugin_a") == ()
        assert registry.clear_owner("plugin_b") == ("b",)
        assert registry.page_ids == ()
        try:
            registry.clear_owner(None)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError("None owner 未被拒绝")

    def invalid_metadata() -> None:
        for field in ("page_id", "title", "owner", "version"):
            values = {
                "page_id": "ok",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
            }
            values[field] = " "
            try:
                PageContribution(**values, factory=lambda _c, _p: QWidget())
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")

    def host_mount_refresh_and_unmount() -> None:
        registry = PageContributionRegistry()
        destroyed: list[QWidget] = []
        registry.register(PageContribution(
            "hosted",
            "宿主页",
            owner="plugin_a",
            factory=lambda context, parent: QLabel(context["text"], parent),
            destroy=destroyed.append,
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        ))
        workspace = TabWorkspace()
        host = PageContributionHost(workspace, registry)
        mounted: list[str] = []
        unmounted: list[str] = []
        host.mounted.connect(mounted.append)
        host.unmounted.connect(unmounted.append)

        context = {"visible": True, "enabled": False, "text": "页面"}
        assert host.mount("hosted", context, select=True) == 0
        assert host.mounted_page_ids == ("hosted",)
        assert host.widget("hosted") is workspace.widget(0)
        assert workspace.current_tab_id == "hosted"
        assert not host.widget("hosted").isEnabled()
        assert mounted == ["hosted"]

        assert host.refresh("hosted", {"visible": True, "enabled": True, "text": "新"})
        assert host.widget("hosted").isEnabled()
        assert host.widget("hosted").text() == "页面"

        assert not host.refresh("hosted", {"visible": False, "enabled": True})
        assert host.mounted_page_ids == ()
        assert unmounted == ["hosted"]
        assert destroyed and destroyed[0].text() == "页面"
        assert not host.unmount("hosted")

    def host_external_removal_and_owner_cleanup() -> None:
        registry = PageContributionRegistry()
        destroyed: list[str] = []
        for page_id, owner in (("a", "one"), ("b", "two"), ("c", "one")):
            registry.register(PageContribution(
                page_id,
                page_id,
                owner=owner,
                factory=lambda _context, parent, page_id=page_id: QLabel(page_id, parent),
                destroy=lambda widget, page_id=page_id: destroyed.append(page_id),
            ))
        workspace = TabWorkspace()
        host = PageContributionHost(workspace, registry)
        assert host.mount("a") == 0
        assert host.mount("b") == 1
        assert host.mount("c") == 2
        assert host.clear_owner("one") == ("a", "c")
        assert host.mounted_page_ids == ("b",)
        assert destroyed == ["a", "c"]
        assert host.clear_owner("one") == ()

        # 直接移除工作区标签时，宿主仍然释放自己创建的 QWidget。
        assert workspace.remove_tab("b") is not None
        assert host.mounted_page_ids == ()
        assert destroyed == ["a", "c", "b"]

    def host_invalid_mounts_and_full_clear() -> None:
        registry = PageContributionRegistry()
        registry.register(PageContribution(
            "hidden",
            "隐藏",
            factory=lambda _context, parent: QWidget(parent),
            visible_when=lambda _context: False,
        ))
        registry.register(PageContribution(
            "page",
            "页面",
            owner="owner",
            factory=lambda _context, parent: QWidget(parent),
        ))
        workspace = TabWorkspace()
        host = PageContributionHost(workspace, registry)
        assert host.mount("hidden") is None
        assert host.mount("page") == 0
        try:
            host.mount("page")
        except ValueError:
            pass
        else:
            raise AssertionError("重复挂载未被拒绝")
        assert host.clear() == ("page",)
        assert host.clear() == ()
        try:
            host.mount("missing")
        except KeyError:
            pass
        else:
            raise AssertionError("未注册页面未抛出 KeyError")

    def workspace_teardown() -> None:
        registry = PageContributionRegistry()
        registry.register(PageContribution(
            "page", "页", factory=lambda _, parent: QLabel("标题", parent),
        ))
        for turn in range(12):
            workspace = TabWorkspace()
            host = PageContributionHost(workspace, registry)
            assert host.mount("page") == 0
            widget = host.widget("page")
            bar = workspace.tabBar()
            _, close = bar._close_button(0)
            original = close.minimumSize(), close.maximumSize()
            for name in ("touch", "standard", "touch", None):
                bar.setProperty("density", name)
                assert bar.property("density") == name
                if name == "touch":
                    assert min(close.minimumSize().toTuple()) >= DENSITY_PROFILES["touch"].hit_target
                else:
                    assert (close.minimumSize(), close.maximumSize()) == original
            if turn % 2:
                assert host.unmount("page")
                assert host.mount("page") == 0
            workspace.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            assert not any(isValid(obj) for obj in (bar, close, widget, host, workspace))
        gc.collect()
        assert registry.unregister("page")
        app.processEvents()

    def panel_registry_and_host_lifecycle() -> None:
        registry = PanelContributionRegistry()
        destroyed: list[str] = []
        registry.register(PanelContribution(
            "inspector",
            "属性",
            owner="plugin_a",
            version="2.0",
            icon="settings",
            area="right",
            panel_type="inspector",
            factory=lambda context, parent: QLabel(context["text"], parent),
            destroy=lambda widget: destroyed.append(widget.text()),
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
            closable=False,
            movable=False,
            floatable=False,
        ))
        registry.register(PanelContribution(
            "output",
            "输出",
            owner="plugin_b",
            factory=lambda _context, parent: QWidget(parent),
        ))
        assert registry.panel_ids == ("inspector", "output")
        assert registry.owner_panel_ids("plugin_a") == ("inspector",)
        assert registry.is_visible("inspector", {"visible": False}) is False
        assert registry.is_enabled("inspector", {"enabled": False}) is False
        try:
            registry.register(PanelContribution(
                "inspector",
                "重复",
                factory=lambda _context, _parent: QWidget(),
            ))
        except ValueError:
            pass
        else:
            raise AssertionError("重复面板 ID 未被拒绝")

        window = QMainWindow()
        manager = DockManager(window, "panel-host")
        host = PanelContributionHost(manager, registry)
        context = {"visible": True, "enabled": False, "text": "属性内容"}
        assert host.mount("inspector", context)
        assert host.mounted_panel_ids == ("inspector",)
        assert manager.panel_ids == ("inspector",)
        assert manager.spec("inspector").area == "right"
        assert not host.widget("inspector").isEnabled()

        assert host.refresh("inspector", {"visible": True, "enabled": True})
        assert host.widget("inspector").isEnabled()
        assert not host.refresh("inspector", {"visible": False, "enabled": True})
        assert host.mounted_panel_ids == ()
        assert destroyed == ["属性内容"]

        assert host.mount("inspector", {"visible": True, "enabled": True, "text": "再次"})
        assert host.mount("output")
        assert host.clear_owner("plugin_a") == ("inspector",)
        assert host.mounted_panel_ids == ("output",)
        assert destroyed == ["属性内容", "再次"]
        assert manager.remove_panel("output")
        assert host.mounted_panel_ids == ()
        app.processEvents()
        window.close()

    def panel_invalid_specs_and_cleanup() -> None:
        for field, value in (("panel_id", " "), ("title", " "), ("owner", " "), ("version", " "), ("panel_type", " ")):
            values = {
                "panel_id": "panel",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
                "panel_type": "panel",
            }
            values[field] = value
            try:
                PanelContribution(**values, factory=lambda _context, _parent: QWidget())
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")
        try:
            PanelContribution("panel", "标题", area="center")
        except ValueError:
            pass
        else:
            raise AssertionError("非法 Dock 区域未被拒绝")

        registry = PanelContributionRegistry()
        registry.register(PanelContribution(
            "a", "A", owner="one", factory=lambda _context, parent: QWidget(parent)
        ))
        registry.register(PanelContribution(
            "b", "B", owner="two", factory=lambda _context, parent: QWidget(parent)
        ))
        assert registry.clear_owner("one") == ("a",)
        assert registry.clear_owner("one") == ()
        assert registry.clear_owner("two") == ("b",)
        assert registry.panel_ids == ()

    def command_registry_and_host_lifecycle() -> None:
        registry = CommandContributionRegistry()
        executed: list[object] = []
        registry.register(CommandContribution(
            "refresh",
            "刷新",
            owner="plugin_a",
            version="1.2",
            category="视图",
            shortcut="Ctrl+R",
            icon="refresh",
            execute=executed.append,
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        ))
        registry.register(CommandContribution(
            "help",
            "帮助",
            owner="plugin_b",
        ))
        assert registry.command_ids == ("refresh", "help")
        assert registry.owner_command_ids("plugin_a") == ("refresh",)
        assert not registry.is_visible("refresh", {"visible": False})
        assert not registry.is_enabled("refresh", {"enabled": False})
        try:
            registry.register(CommandContribution("refresh", "重复"))
        except ValueError:
            pass
        else:
            raise AssertionError("重复命令 ID 未被拒绝")

        commands = CommandRegistry()
        host = CommandContributionHost(commands, registry)
        context = {"visible": True, "enabled": False, "name": "第一次"}
        assert host.mount("refresh", context)
        spec = commands.command("refresh")
        assert spec is not None
        assert spec.category == "视图"
        assert spec.shortcut == "Ctrl+R"
        assert spec.owner == "plugin_a"
        assert not spec.enabled
        assert not commands.execute("refresh")
        assert executed == []

        assert host.refresh("refresh", {"visible": True, "enabled": True, "name": "第二次"})
        assert commands.execute("refresh")
        assert executed == [{"visible": True, "enabled": True, "name": "第二次"}]
        assert not host.refresh("refresh", {"visible": False, "enabled": True})
        assert host.mounted_command_ids == ()
        assert not commands.execute("refresh")

        assert host.mount("refresh", {"visible": True, "enabled": True, "name": "第三次"})
        assert host.mount("help")
        assert host.clear_owner("plugin_a") == ("refresh",)
        assert host.mounted_command_ids == ("help",)
        assert commands.unregister("help")
        assert host.mounted_command_ids == ()
        assert host.clear_owner("plugin_a") == ()

    def command_invalid_specs_and_cleanup() -> None:
        for field in ("command_id", "title", "owner", "version"):
            values = {
                "command_id": "command",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
            }
            values[field] = " "
            try:
                CommandContribution(**values)
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")
        registry = CommandContributionRegistry()
        registry.register(CommandContribution("a", "A", owner="one"))
        registry.register(CommandContribution("b", "B", owner="two"))
        assert registry.clear_owner("one") == ("a",)
        assert registry.clear_owner("one") == ()
        assert registry.clear_owner("two") == ("b",)
        assert registry.command_ids == ()

    def navigation_registry_and_host_lifecycle() -> None:
        registry = NavigationContributionRegistry()
        activated: list[object] = []
        registry.register(NavigationContribution(
            "overview",
            "概览",
            owner="plugin_a",
            version="1.1",
            group="工作区",
            icon=QIcon(),
            activate=activated.append,
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        ))
        registry.register(NavigationContribution("help", "帮助", owner="plugin_b"))
        assert registry.navigation_ids == ("overview", "help")
        assert registry.owner_navigation_ids("plugin_a") == ("overview",)
        assert not registry.is_visible("overview", {"visible": False})
        assert not registry.is_enabled("overview", {"enabled": False})
        try:
            registry.register(NavigationContribution("overview", "重复"))
        except ValueError:
            pass
        else:
            raise AssertionError("重复导航 ID 未被拒绝")

        menu = NavMenu()
        host = NavigationContributionHost(menu, registry)
        context = {"visible": True, "enabled": False, "value": "第一次"}
        assert host.mount("overview", context)
        assert host.mounted_navigation_ids == ("overview",)
        assert menu.item_ids == ("overview",)
        assert not menu.item_enabled("overview")
        menu.set_current("overview")
        assert activated == [] and menu.current() is None

        assert host.refresh("overview", {"visible": True, "enabled": True, "value": "第二次"})
        assert menu.item_enabled("overview")
        menu._items["overview"].click()
        assert activated == [{"visible": True, "enabled": True, "value": "第二次"}]
        assert host.mount("help")
        menu.set_current("help")
        menu.set_current("overview")
        assert activated[-1] == {"visible": True, "enabled": True, "value": "第二次"}
        assert not host.refresh("overview", {"visible": False, "enabled": True})
        assert host.mounted_navigation_ids == ("help",)
        assert menu.item_ids == ("help",)
        assert host.clear_owner("plugin_b") == ("help",)
        assert host.mounted_navigation_ids == ()

        assert host.mount("overview", {"visible": True, "enabled": True, "value": "第三次"})
        assert host.clear_owner("plugin_a") == ("overview",)
        assert host.mounted_navigation_ids == ()
        assert host.mount("help")
        assert menu.remove_item("help")
        assert host.mounted_navigation_ids == ()

    def navigation_invalid_specs_and_cleanup() -> None:
        for field in ("navigation_id", "title", "owner", "version"):
            values = {
                "navigation_id": "item",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
            }
            values[field] = " "
            try:
                NavigationContribution(**values)
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")
        try:
            NavigationContribution("item", "标题", icon=object())  # type: ignore
        except TypeError:
            pass
        else:
            raise AssertionError("非法导航图标未被拒绝")
        registry = NavigationContributionRegistry()
        registry.register(NavigationContribution("a", "A", owner="one"))
        registry.register(NavigationContribution("b", "B", owner="two"))
        assert registry.clear_owner("one") == ("a",)
        assert registry.clear_owner("one") == ()
        assert registry.clear_owner("two") == ("b",)
        assert registry.navigation_ids == ()

    def menu_registry_and_host_lifecycle() -> None:
        registry = MenuContributionRegistry()
        destroyed: list[str] = []

        def build_menu(context, parent):
            menu = QMenu(parent)
            menu.addAction(context["action"])
            return menu

        registry.register(MenuContribution(
            "file",
            "文件",
            owner="plugin_a",
            version="1.3",
            factory=build_menu,
            destroy=lambda menu: destroyed.append(menu.title()),
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        ))
        registry.register(MenuContribution(
            "help",
            "帮助",
            owner="plugin_b",
            factory=lambda _context, parent: QMenu(parent),
        ))
        assert registry.menu_ids == ("file", "help")
        assert registry.owner_menu_ids("plugin_a") == ("file",)
        assert not registry.is_visible("file", {"visible": False})
        assert not registry.is_enabled("file", {"enabled": False})
        try:
            registry.register(MenuContribution(
                "file", "重复", factory=lambda _context, parent: QMenu(parent)
            ))
        except ValueError:
            pass
        else:
            raise AssertionError("重复菜单 ID 未被拒绝")

        menu_bar = QMenuBar()
        host = MenuContributionHost(menu_bar, registry)
        context = {"visible": True, "enabled": False, "action": "打开"}
        assert host.mount("file", context)
        assert host.mounted_menu_ids == ("file",)
        assert host.menu("file").title() == "文件"
        assert not host.menu("file").isEnabled()
        assert len(menu_bar.actions()) == 1
        assert host.refresh("file", {"visible": True, "enabled": True, "action": "保存"})
        assert host.menu("file").isEnabled()
        assert not host.refresh("file", {"visible": False, "enabled": True, "action": "关闭"})
        assert host.mounted_menu_ids == ()
        assert destroyed == ["文件"]

        assert host.mount("file", {"visible": True, "enabled": True, "action": "再次"})
        assert host.mount("help")
        assert host.clear_owner("plugin_a") == ("file",)
        assert host.mounted_menu_ids == ("help",)
        assert host.clear() == ("help",)
        assert host.mounted_menu_ids == ()

    def menu_invalid_specs_and_cleanup() -> None:
        for field in ("menu_id", "title", "owner", "version"):
            values = {
                "menu_id": "menu",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
            }
            values[field] = " "
            try:
                MenuContribution(**values, factory=lambda _context, parent: QMenu(parent))
            except ValueError:
                continue
            raise AssertionError(f"{field} 空值未被拒绝")
        registry = MenuContributionRegistry()
        try:
            registry.register(MenuContribution("missing", "缺失"))
        except ValueError:
            pass
        else:
            raise AssertionError("缺失菜单工厂未被拒绝")
        registry.register(MenuContribution(
            "a", "A", owner="one", factory=lambda _context, parent: QMenu(parent)
        ))
        registry.register(MenuContribution(
            "b", "B", owner="two", factory=lambda _context, parent: QMenu(parent)
        ))
        assert registry.clear_owner("one") == ("a",)
        assert registry.clear_owner("one") == ()
        assert registry.clear_owner("two") == ("b",)
        assert registry.menu_ids == ()

    def toolbar_registry_and_host_lifecycle() -> None:
        registry = ToolbarContributionRegistry()
        destroyed: list[str] = []

        def build_toolbar(context, parent):
            toolbar = QToolBar(parent)
            toolbar.addAction(context["action"])
            return toolbar

        registry.register(ToolbarContribution(
            "main",
            "主工具栏",
            owner="plugin_a",
            version="1.4",
            area="bottom",
            factory=build_toolbar,
            destroy=lambda toolbar: destroyed.append(toolbar.windowTitle()),
            visible_when=lambda context: bool(context.get("visible")),
            enabled_when=lambda context: bool(context.get("enabled")),
        ))
        registry.register(ToolbarContribution(
            "secondary",
            "辅助工具栏",
            owner="plugin_b",
            factory=lambda _context, parent: QToolBar(parent),
        ))
        assert registry.toolbar_ids == ("main", "secondary")
        assert registry.owner_toolbar_ids("plugin_a") == ("main",)
        assert not registry.is_visible("main", {"visible": False})
        assert not registry.is_enabled("main", {"enabled": False})
        try:
            registry.register(ToolbarContribution(
                "main", "重复", factory=lambda _context, parent: QToolBar(parent)
            ))
        except ValueError:
            pass
        else:
            raise AssertionError("重复工具栏 ID 未被拒绝")

        window = QMainWindow()
        host = ToolbarContributionHost(window, registry)
        context = {"visible": True, "enabled": False, "action": "撤销"}
        assert host.mount("main", context)
        assert host.mounted_toolbar_ids == ("main",)
        assert host.toolbar("main").objectName() == "main"
        assert not host.toolbar("main").isEnabled()
        assert host.refresh("main", {"visible": True, "enabled": True, "action": "重做"})
        assert host.toolbar("main").isEnabled()
        assert not host.refresh("main", {"visible": False, "enabled": True, "action": "关闭"})
        assert host.mounted_toolbar_ids == ()
        assert destroyed == ["主工具栏"]

        assert host.mount("main", {"visible": True, "enabled": True, "action": "再次"})
        assert host.mount("secondary")
        assert host.clear_owner("plugin_a") == ("main",)
        assert host.mounted_toolbar_ids == ("secondary",)
        assert host.clear() == ("secondary",)
        assert host.mounted_toolbar_ids == ()
        window.close()

    def toolbar_invalid_specs_and_cleanup() -> None:
        for field in ("toolbar_id", "title", "owner", "version", "area"):
            values = {
                "toolbar_id": "toolbar",
                "title": "标题",
                "owner": "owner",
                "version": "1.0",
                "area": "top",
            }
            values[field] = " " if field != "area" else "center"
            try:
                ToolbarContribution(**values, factory=lambda _context, parent: QToolBar(parent))
            except ValueError:
                continue
            raise AssertionError(f"{field} 非法值未被拒绝")
        registry = ToolbarContributionRegistry()
        try:
            registry.register(ToolbarContribution("missing", "缺失"))
        except ValueError:
            pass
        else:
            raise AssertionError("缺失工具栏工厂未被拒绝")
        registry.register(ToolbarContribution(
            "a", "A", owner="one", factory=lambda _context, parent: QToolBar(parent)
        ))
        registry.register(ToolbarContribution(
            "b", "B", owner="two", factory=lambda _context, parent: QToolBar(parent)
        ))
        assert registry.clear_owner("one") == ("a",)
        assert registry.clear_owner("one") == ()
        assert registry.clear_owner("two") == ("b",)
        assert registry.toolbar_ids == ()

    def registry_unregister_unmounts_hosts() -> None:
        page_destroyed: list[str] = []
        pages = PageContributionRegistry()
        pages.register(PageContribution(
            "page", "页面", factory=lambda _context, parent: QLabel("页面", parent),
            destroy=lambda widget: page_destroyed.append(widget.text()),
        ))
        workspace = TabWorkspace()
        page_host = PageContributionHost(workspace, pages)
        assert page_host.mount("page") == 0
        assert pages.unregister("page")
        assert page_host.mounted_page_ids == ()
        assert page_destroyed == ["页面"]

        panel_destroyed: list[str] = []
        panels = PanelContributionRegistry()
        panels.register(PanelContribution(
            "panel", "面板", area="right",
            factory=lambda _context, parent: QLabel("面板", parent),
            destroy=lambda widget: panel_destroyed.append(widget.text()),
        ))
        window = QMainWindow()
        manager = DockManager(window, "registry-unregister")
        panel_host = PanelContributionHost(manager, panels)
        assert panel_host.mount("panel")
        assert panels.unregister("panel")
        assert panel_host.mounted_panel_ids == ()
        assert panel_destroyed == ["面板"]

        commands = CommandRegistry()
        command_contributions = CommandContributionRegistry()
        command_contributions.register(CommandContribution("command", "命令"))
        command_host = CommandContributionHost(commands, command_contributions)
        assert command_host.mount("command")
        assert command_contributions.unregister("command")
        assert command_host.mounted_command_ids == ()
        assert commands.command("command") is None

        nav_menu = NavMenu()
        navigation = NavigationContributionRegistry()
        navigation.register(NavigationContribution("navigation", "导航"))
        navigation_host = NavigationContributionHost(nav_menu, navigation)
        assert navigation_host.mount("navigation")
        assert navigation.unregister("navigation")
        assert navigation_host.mounted_navigation_ids == ()
        assert nav_menu.item_ids == ()

        menu_destroyed: list[str] = []
        menus = MenuContributionRegistry()
        menus.register(MenuContribution(
            "menu", "菜单", factory=lambda _context, parent: QMenu(parent),
            destroy=lambda menu: menu_destroyed.append(menu.title()),
        ))
        menu_bar = QMenuBar()
        menu_host = MenuContributionHost(menu_bar, menus)
        assert menu_host.mount("menu")
        assert menus.unregister("menu")
        assert menu_host.mounted_menu_ids == ()
        assert menu_destroyed == ["菜单"]

        toolbar_destroyed: list[str] = []
        toolbars = ToolbarContributionRegistry()
        toolbars.register(ToolbarContribution(
            "toolbar", "工具栏", factory=lambda _context, parent: QToolBar(parent),
            destroy=lambda toolbar: toolbar_destroyed.append(toolbar.windowTitle()),
        ))
        toolbar_host = ToolbarContributionHost(window, toolbars)
        assert toolbar_host.mount("toolbar")
        assert toolbars.unregister("toolbar")
        assert toolbar_host.mounted_toolbar_ids == ()
        assert toolbar_destroyed == ["工具栏"]
        app.processEvents()
        window.close()
        workspace.close()
        menu_bar.deleteLater()

    check("元数据、注册顺序和 owner 查询", metadata_and_registration)
    check("可见性、工厂创建和显式销毁", visibility_creation_and_destroy)
    check("重复 ID、缺失工厂和返回类型诊断", conflicts_and_invalid_factories)
    check("owner 清理幂等", owner_cleanup_is_idempotent)
    check("元数据空值校验", invalid_metadata)
    check("宿主挂载、刷新和卸载", host_mount_refresh_and_unmount)
    check("外部移除与 owner 清理", host_external_removal_and_owner_cleanup)
    check("宿主异常挂载与全部清理", host_invalid_mounts_and_full_clear)
    check("切换密度及重复卸载后标签栏和页面跟随宿主销毁", workspace_teardown)
    check("面板贡献注册与 Dock 宿主生命周期", panel_registry_and_host_lifecycle)
    check("面板贡献规格校验与 owner 清理", panel_invalid_specs_and_cleanup)
    check("命令贡献注册与命令宿主生命周期", command_registry_and_host_lifecycle)
    check("命令贡献规格校验与 owner 清理", command_invalid_specs_and_cleanup)
    check("导航贡献注册与导航宿主生命周期", navigation_registry_and_host_lifecycle)
    check("导航贡献规格校验与 owner 清理", navigation_invalid_specs_and_cleanup)
    check("菜单贡献注册与菜单宿主生命周期", menu_registry_and_host_lifecycle)
    check("菜单贡献规格校验与 owner 清理", menu_invalid_specs_and_cleanup)
    check("工具栏贡献注册与工具栏宿主生命周期", toolbar_registry_and_host_lifecycle)
    check("工具栏贡献规格校验与 owner 清理", toolbar_invalid_specs_and_cleanup)
    check("注册表注销同步清理所有宿主", registry_unregister_unmounts_hosts)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
