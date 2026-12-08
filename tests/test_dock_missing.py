# -*- coding: utf-8 -*-
"""DockManager 缺失面板占位与替换测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (
    DockManager,
    DockPanelSpec,
    MissingDockPanel,
    PanelPlacement,
    WorkspaceLayout,
)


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

    def placeholder_does_not_abort_restore() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        manager.add_panel(DockPanelSpec("real", "真实面板", area="right"), QLabel("真实"))
        layout = WorkspaceLayout("main")
        layout.add_panel(PanelPlacement("missing", panel_type="tool", area="center"))
        layout.add_panel(PanelPlacement("real", area="right"))
        diagnostics = manager.restore_layout(layout, show_missing=True)
        assert diagnostics == ("面板不存在: missing",)
        missing = manager.panel("missing")
        assert missing is not None
        assert isinstance(missing.widget(), MissingDockPanel)
        assert missing.widget().panel_id == "missing"
        assert manager.spec("missing").owner == "missing"
        assert manager.panel("real") is not None
        window.close()

    def real_panel_replaces_placeholder() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        layout = WorkspaceLayout()
        layout.add_panel(PanelPlacement("plugin", area="left"))
        manager.restore_layout(layout, show_missing=True)
        assert isinstance(manager.panel("plugin").widget(), MissingDockPanel)
        manager.add_panel(
            DockPanelSpec("plugin", "插件面板", owner="plugin", area="left"),
            QLabel("插件内容"),
        )
        assert not isinstance(manager.panel("plugin").widget(), MissingDockPanel)
        assert manager.spec("plugin").owner == "plugin"
        window.close()

    def opt_in_keeps_existing_behavior() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        layout = WorkspaceLayout()
        layout.add_panel(PanelPlacement("missing", area="left"))
        assert manager.restore_layout(layout) == ("面板不存在: missing",)
        assert manager.panel("missing") is None
        window.close()

    check("缺失面板占位不阻断其余布局恢复", placeholder_does_not_abort_restore)
    check("真实面板注册时替换缺失占位", real_panel_replaces_placeholder)
    check("默认恢复行为保持缺失诊断", opt_in_keeps_existing_behavior)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
