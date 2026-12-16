# -*- coding: utf-8 -*-
"""DockManager 注册、owner 清理和布局恢复测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DockManager, DockPanelSpec, PanelPlacement, WorkspaceLayout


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

    def registration_and_cleanup() -> None:
        window = QMainWindow()
        window.resize(800, 600)
        window.show()
        manager = DockManager(window, "main")
        added: list[str] = []
        removed: list[str] = []
        manager.panel_added.connect(added.append)
        manager.panel_removed.connect(removed.append)
        manager.add_panel(
            DockPanelSpec("explorer", "资源管理器", owner="workspace", area="left"),
            QLabel("资源"),
        )
        manager.add_panel(
            DockPanelSpec("output", "输出", owner="workspace", area="bottom"),
            QLabel("输出"),
        )
        app.processEvents()
        assert manager.panel_ids == ("explorer", "output")
        assert added == ["explorer", "output"]
        assert manager.owner_panel_ids("workspace") == ("explorer", "output")
        assert manager.set_panel_visible("output", False)
        assert not manager.panel("output").isVisible()
        assert not manager.set_panel_visible("missing", True)
        assert manager.clear_owner("workspace") == ("explorer", "output")
        assert manager.clear_owner("workspace") == ()
        assert removed == ["explorer", "output"]
        window.close()

    def layout_round_trip_and_missing_panel() -> None:
        window = QMainWindow()
        window.show()
        manager = DockManager(window)
        manager.add_panel(
            DockPanelSpec("one", "一", area="left"), QLabel("一")
        )
        manager.add_panel(
            DockPanelSpec("two", "二", area="right"), QLabel("二")
        )
        assert manager.set_active_panel("one")
        assert manager.active_panel == "one"
        assert not manager.set_active_panel("missing")
        app.processEvents()
        snapshot = manager.save_layout()
        assert snapshot.panel_ids == ("one", "two")
        assert snapshot.active_panel == "one"
        assert manager.restore_layout(snapshot) == ()
        assert manager.active_panel == "one"
        manager.remove_panel("two")
        diagnostics = manager.restore_layout(snapshot)
        assert diagnostics == ("面板不存在: two",)
        assert manager.active_panel == "one"
        assert manager.set_active_panel(None)
        assert manager.active_panel is None
        window.close()

    def floating_layout_is_bounded_to_screen() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        manager.add_panel(
            DockPanelSpec("floating", "浮动", area="left"), QLabel("浮动")
        )
        layout = WorkspaceLayout()
        layout.add_panel(
            PanelPlacement(
                "floating",
                area="float",
                floating_geometry=(-10000, -10000, 100000, 100000),
            )
        )
        assert manager.restore_layout(layout) == ()
        dock = manager.panel("floating")
        assert dock is not None and dock.isFloating()
        available = app.primaryScreen().availableGeometry()
        rect = dock.geometry()
        assert rect.width() <= available.width()
        assert rect.height() <= available.height()
        assert rect.left() >= available.left()
        assert rect.top() >= available.top()
        assert rect.right() <= available.right()
        assert rect.bottom() <= available.bottom()
        window.close()

    def active_panel_change_signal_is_stable() -> None:
        window = QMainWindow()
        manager = DockManager(window)
        manager.add_panel(DockPanelSpec("one", "一"), QLabel("一"))
        manager.add_panel(DockPanelSpec("two", "二"), QLabel("二"))
        changes: list[object] = []
        manager.active_panel_changed.connect(changes.append)

        assert manager.set_active_panel("one")
        assert manager.set_active_panel("one")
        assert manager.set_active_panel(None)
        assert manager.set_active_panel("two")
        assert manager.remove_panel("two")
        assert changes == ["one", None, "two", None]

        window.close()

    def invalid_inputs() -> None:
        try:
            DockPanelSpec("", "标题")
        except ValueError:
            pass
        else:
            raise AssertionError("空面板 ID 未被拒绝")
        try:
            DockPanelSpec("panel", "标题", area="center")
        except ValueError:
            pass
        else:
            raise AssertionError("不支持的 Dock 区域未被拒绝")
        try:
            DockManager(QWidget())
        except TypeError:
            pass
        else:
            raise AssertionError("非 QMainWindow host 未被拒绝")
        layout = WorkspaceLayout()
        layout.add_panel(PanelPlacement("center", area="center"))
        window = QMainWindow()
        manager = DockManager(window)
        manager.add_panel(DockPanelSpec("center", "中心"), QLabel("中心"))
        assert manager.restore_layout(layout) == ("Dock 不支持布局区域: center/center",)
        window.close()

    check("面板注册、可见性和 owner 清理", registration_and_cleanup)
    check("布局快照恢复与缺失面板诊断", layout_round_trip_and_missing_panel)
    check("浮动布局恢复限制到可用屏幕", floating_layout_is_bounded_to_screen)
    check("活动面板状态变化通知", active_panel_change_signal_is_stable)
    check("非法 host、规格和布局区域", invalid_inputs)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
