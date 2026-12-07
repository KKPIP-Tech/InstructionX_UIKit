# -*- coding: utf-8 -*-
"""DockManager 面板拆分与标签分组测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DockManager, DockPanelSpec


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

    def split_panels() -> None:
        window = QMainWindow()
        manager = _manager(window)
        assert manager.split_panel("two", "one", "vertical")
        assert manager.split_panel("three", "one", Qt.Horizontal)
        assert manager.panel("two") is not None
        assert manager.panel("three") is not None
        assert manager.split_panel("missing", "one") is False
        assert manager.split_panel("one", "one") is False
        try:
            manager.split_panel("one", "two", "diagonal")
        except ValueError:
            pass
        else:
            raise AssertionError("非法拆分方向未被拒绝")
        window.close()

    def tabify_panels_and_diagnostics() -> None:
        window = QMainWindow()
        manager = _manager(window)
        assert manager.tabify_panels(["one", "two", "missing", "two"]) == (
            "missing",
        )
        one = manager.panel("one")
        two = manager.panel("two")
        assert one is not None and two is not None
        assert two in window.tabifiedDockWidgets(one)
        assert manager.tabify_panels([]) == ()
        try:
            manager.tabify_panels("one")
        except TypeError:
            pass
        else:
            raise AssertionError("字符串面板列表未被拒绝")
        window.close()

    def floating_panel_is_diagnosed() -> None:
        window = QMainWindow()
        manager = _manager(window)
        floating = manager.panel("two")
        assert floating is not None
        floating.setFloating(True)
        QApplication.processEvents()
        assert manager.split_panel("two", "one") is False
        assert manager.tabify_panels(["one", "two"]) == ("two",)
        window.close()

    check("Dock 面板水平和垂直拆分", split_panels)
    check("Dock 面板标签分组与缺失诊断", tabify_panels_and_diagnostics)
    check("浮动面板拆分和分组诊断", floating_panel_is_diagnosed)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
