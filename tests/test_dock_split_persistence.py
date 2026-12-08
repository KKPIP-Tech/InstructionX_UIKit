# -*- coding: utf-8 -*-
"""DockManager 拆分关系保存与恢复测试。"""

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


_FAILURES: list[str] = []


def check(name: str, callback) -> None:
    try:
        callback()
    except Exception as exc:
        _FAILURES.append(name)
        print(f"[失败] {name}: {exc}")
    else:
        print(f"[通过] {name}")


def _manager(window: QMainWindow) -> DockManager:
    manager = DockManager(window)
    for panel_id in ("one", "two", "three"):
        manager.add_panel(
            DockPanelSpec(panel_id, panel_id.title(), area="left"),
            QLabel(panel_id),
        )
    window.show()
    QApplication.processEvents()
    return manager


def main() -> int:
    app = QApplication.instance() or QApplication([])

    def save_and_restore_split_operations() -> None:
        source_window = QMainWindow()
        source = _manager(source_window)
        assert source.split_panel("two", "one", "vertical")
        assert source.split_panel("three", "one", "horizontal")
        snapshot = source.save_layout()
        assert snapshot.split_tree == {
            "version": 1,
            "operations": [
                {
                    "panel_id": "two",
                    "target_id": "one",
                    "orientation": "vertical",
                },
                {
                    "panel_id": "three",
                    "target_id": "one",
                    "orientation": "horizontal",
                },
            ],
        }

        restored_window = QMainWindow()
        restored = _manager(restored_window)
        assert restored.restore_layout(snapshot) == ()
        assert restored.save_layout().split_tree == snapshot.split_tree
        source_window.close()
        restored_window.close()

    def invalid_operations_are_diagnosed() -> None:
        window = QMainWindow()
        manager = _manager(window)
        layout = WorkspaceLayout()
        layout.set_split_tree(
            {
                "operations": [
                    {"panel_id": "missing", "target_id": "one"},
                    "invalid",
                ]
            }
        )
        assert manager.restore_layout(layout) == (
            "布局拆分面板不存在或不可拆分: missing/one",
            "布局拆分 1 不是对象",
        )
        window.close()

    def removing_panel_drops_stale_operations() -> None:
        window = QMainWindow()
        manager = _manager(window)
        assert manager.split_panel("two", "one")
        assert manager.remove_panel("two")
        assert manager.save_layout().split_tree is None
        window.close()

    check("Dock 拆分关系保存与恢复", save_and_restore_split_operations)
    check("无效拆分关系返回诊断", invalid_operations_are_diagnosed)
    check("移除面板清理过期拆分关系", removing_panel_drops_stale_operations)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
