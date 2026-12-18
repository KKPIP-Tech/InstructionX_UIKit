# -*- coding: utf-8 -*-
"""桌面扩展 Demo 页面闭环测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QScrollArea

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demo.pages.desktop_contributions import _ContributionPreview, create_page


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

    def contribution_hosts_are_mounted() -> None:
        page = create_page()
        assert isinstance(page, QScrollArea)
        preview = page.findChild(_ContributionPreview)
        assert preview is not None
        assert preview._page_host.mounted_page_ids == ("overview", "details")
        assert preview._navigation_host.mounted_navigation_ids == (
            "overview",
            "details",
        )
        assert preview._command_host.mounted_command_ids == ("demo.save",)
        assert preview._menu_host.mounted_menu_ids == ("file",)
        assert preview._context_menu_host.bindings == (
            ("status", preview._status),
        )
        assert preview._toolbar_host.mounted_toolbar_ids == ("main",)
        assert preview._panel_host.mounted_panel_ids == ("inspector",)
        assert preview._property_editor_host.mounted_property_editor_ids == (
            "demo.property-editor",
        )
        assert preview._editor_host.mounted_editor_ids == ("demo.editor",)
        assert preview._workspace.tab_workspace.current_tab_id == "overview"
        assert preview._nav_menu.current() == "overview"

    def demo_command_owns_its_state() -> None:
        page = create_page()
        preview = page.findChild(_ContributionPreview)
        assert preview is not None
        assert preview._status.text() == "等待 Demo 操作"
        assert preview._commands.execute("demo.save")
        assert preview._status.text() == "Demo 命令已执行"
        assert preview._commands.command("demo.save").owner == "demo"
        assert preview._menu_host.menu("file").title() == "文件"
        assert preview._toolbar_host.toolbar("main").objectName() == "main"
        assert preview._property_editor_host.widget(
            "demo.property-editor"
        ).text() == "属性编辑器内容由 Demo 工厂提供"
        editor = preview._editor_host.widget("demo.editor")
        assert editor.text() == "编辑器内容由 Demo 工厂提供"
        assert editor.property("uiklanguage") == "demo"

    check("九类贡献宿主均已挂载", contribution_hosts_are_mounted)
    check("Demo 命令只更新 Demo 状态", demo_command_owns_its_state)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
