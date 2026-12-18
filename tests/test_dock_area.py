# -*- coding: utf-8 -*-
"""DockManager 面板区域和浮动控制测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

from InstructionX_UIKit import DockManager, DockPanelSpec


def check_default_floating_position():
    """嵌入窗口的默认浮动位置使用桌面坐标，隐藏的标签沿用同伴位置。"""
    window = QMainWindow()
    window.resize(540, 370)
    window.move(QApplication.primaryScreen().availableGeometry().topLeft() + QPoint(68, 80))
    window.setCentralWidget(QLabel("中央区域", window))
    manager = DockManager(window)
    first = manager.add_panel(DockPanelSpec("first", "第一个"), QLabel("面板一", window))
    second = manager.add_panel(DockPanelSpec("second", "第二个"), QLabel("面板二", window))
    window.show()
    try:
        QApplication.processEvents()
        position = second.mapToGlobal(QPoint())
        assert manager.set_panel_area("second", "float")
        QApplication.processEvents()
        assert (second.geometry().topLeft() - position).manhattanLength() <= 2
        assert manager.set_panel_area("second", "left")
        assert manager.tabify_panels(["first", "second"]) == ()
        first.raise_()
        QApplication.processEvents()
        position = first.mapToGlobal(QPoint())
        assert second.visibleRegion().isEmpty()
        for _ in range(2):
            assert manager.set_panel_area("second", "float")
            QApplication.processEvents()
            assert (second.geometry().topLeft() - position).manhattanLength() <= 2
    finally:
        window.close()
        window.deleteLater()
    print("[通过] 普通面板和非活动标签均从原有桌面位置浮出")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    window = QMainWindow()
    manager = DockManager(window)
    manager.add_panel(DockPanelSpec("panel", "面板", area="left"), QLabel("内容"))
    assert manager.panel_area("panel") == "left"
    assert manager.set_panel_area("panel", "right")
    assert manager.panel_area("panel") == "right"
    assert manager.set_panel_area("panel", "float", floating_geometry=(-100, -100, 200, 160))
    assert manager.panel_area("panel") == "float"
    assert manager.set_panel_area("panel", "bottom")
    assert manager.panel_area("panel") == "bottom"
    assert manager.set_panel_area("missing", "left") is False
    assert manager.set_panel_area("panel", "diagonal") is False
    try:
        manager.set_panel_area("panel", "float", floating_geometry=(1, 2, 3))
    except ValueError:
        pass
    else:
        raise AssertionError("非法浮动几何未被拒绝")
    for geometry in ("1,2,3,4", (1, 2, "bad", 4), (1, 2, 0, 4)):
        try:
            manager.set_panel_area("panel", "float", floating_geometry=geometry)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法浮动几何未被拒绝: {geometry!r}")
    window.close()
    print("[通过] Dock 面板区域、浮动和几何控制")
    check_default_floating_position()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
