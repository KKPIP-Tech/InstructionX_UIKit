# -*- coding: utf-8 -*-
"""Dock 自动隐藏展开、收起和布局快照测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DockManager, DockPanelSpec, WorkspaceLayout
from InstructionX_UIKit.desktop import AutoHideDockWidget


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

    def dock_can_reveal_and_collapse() -> None:
        window = QMainWindow()
        window.resize(800, 600)
        manager = DockManager(window)
        dock = manager.add_panel(
            DockPanelSpec("inspector", "属性", area="right", auto_hide=True),
            QLabel("属性内容"),
        )
        assert isinstance(dock, AutoHideDockWidget)
        window.show()
        app.processEvents()
        assert manager.panel_auto_hide("inspector")
        assert dock.auto_hide_revealed
        changes: list[tuple[str, bool]] = []
        manager.auto_hide_visibility_changed.connect(
            lambda panel_id, visible: changes.append((panel_id, visible))
        )
        dock.collapse_auto_hide()
        app.processEvents()
        assert not dock.auto_hide_revealed
        assert dock.widget().isHidden()
        dock.reveal_auto_hide()
        app.processEvents()
        assert dock.auto_hide_revealed
        assert not dock.widget().isHidden()
        assert changes == [("inspector", False), ("inspector", True)]
        assert manager.set_panel_auto_hide("inspector", False)
        assert not manager.panel_auto_hide("inspector")
        window.close()

    def layout_preserves_auto_hide_state() -> None:
        window = QMainWindow()
        manager = DockManager(window, "workspace")
        manager.add_panel(
            DockPanelSpec("logs", "日志", area="bottom", auto_hide=True),
            QLabel("日志内容"),
        )
        snapshot = manager.save_layout()
        placement = snapshot.panel("logs")
        assert placement is not None and placement.auto_hide
        payload = snapshot.to_dict()
        assert payload["panels"][0]["auto_hide"] is True
        restored = WorkspaceLayout.from_dict(payload)
        assert manager.restore_layout(restored) == ()
        assert manager.panel_auto_hide("logs")
        window.close()

    def invalid_panel_is_safe() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        assert not manager.set_panel_auto_hide("missing", True)
        assert not manager.panel_auto_hide("missing")
        window.close()

    check("Dock 自动隐藏面板可展开和收起", dock_can_reveal_and_collapse)
    check("布局快照保留自动隐藏状态", layout_preserves_auto_hide_state)
    check("未知面板自动隐藏操作安全返回", invalid_panel_is_safe)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
