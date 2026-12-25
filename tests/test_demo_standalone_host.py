# -*- coding: utf-8 -*-
"""独立 PySide6 宿主示例的公开 Contribution API 回归测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demo.standalone_host import StandaloneHostWindow, create_standalone_host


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

    def mounts_public_contribution_hosts() -> None:
        window = create_standalone_host()
        assert isinstance(window, StandaloneHostWindow)
        assert window._page_host.mounted_page_ids == ("standalone.welcome",)
        assert window._panel_host.mounted_panel_ids == ("standalone.inspector",)
        assert window._command_host.mounted_command_ids == ("standalone.ping",)
        assert window._menu_host.mounted_menu_ids == ("standalone.file",)
        assert window._context_menu_host.bindings == (
            ("standalone.status", window._status),
        )
        assert window._toolbar_host.mounted_toolbar_ids == ("standalone.main",)
        assert window._workspace.tab_workspace.current_tab_id == "standalone.welcome"
        window.close()
        app.processEvents()

    def command_stays_in_host_context() -> None:
        window = StandaloneHostWindow()
        assert window._status.text() == "独立宿主已创建"
        assert window._commands.execute("standalone.ping")
        assert window._status.text() == "独立宿主命令已执行"
        assert window._command_registry.contribution("standalone.ping").owner == (
            "standalone-example"
        )
        window.close()
        app.processEvents()

    check("独立宿主挂载公开贡献", mounts_public_contribution_hosts)
    check("独立宿主命令只更新宿主状态", command_stays_in_host_context)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
