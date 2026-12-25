# -*- coding: utf-8 -*-
"""多窗口工作区布局模型和 Qt 屏幕恢复测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import (
    WindowPlacement,
    WorkspaceWindowLayout,
    WorkspaceWindowManager,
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

    def layout_round_trip() -> None:
        layout = WorkspaceWindowLayout("main")
        layout.add_window(
            WindowPlacement(
                "inspector",
                workspace_id="main",
                screen_name="screen-1",
                geometry=(10, 20, 500, 400),
                visible=False,
                state_reference="property-state",
            )
        )
        payload = layout.to_dict()
        restored = WorkspaceWindowLayout.from_dict(payload)
        assert restored.workspace_id == "main"
        assert restored.window_ids == ("inspector",)
        assert restored.window("inspector").geometry == (10, 20, 500, 400)
        assert restored.window("inspector").visible is False
        assert restored.window("inspector").state_reference == "property-state"

    def manager_saves_and_restores_top_level_windows() -> None:
        window = QDialog()
        window.setGeometry(20, 30, 320, 240)
        manager = WorkspaceWindowManager("main")
        added: list[str] = []
        changed: list[str] = []
        manager.window_added.connect(added.append)
        manager.window_layout_changed.connect(changed.append)
        assert manager.register_window("inspector", window)
        assert added == ["inspector"]
        snapshot = manager.save_layout()
        assert snapshot.window("inspector") is not None
        payload = snapshot.to_dict()
        payload["windows"][0]["geometry"] = [-10000, -10000, 100000, 100000]
        payload["windows"][0]["visible"] = True
        restored = WorkspaceWindowLayout.from_dict(payload)
        assert manager.restore_layout(restored) == ()
        available = app.primaryScreen().availableGeometry()
        rect = window.geometry()
        assert rect.width() <= available.width()
        assert rect.height() <= available.height()
        assert rect.left() >= available.left()
        assert rect.top() >= available.top()
        assert changed == ["inspector"]
        assert manager.set_window_visible("inspector", False)
        assert not window.isVisible()
        assert manager.remove_window("inspector") is window
        assert manager.remove_window("inspector") is None
        window.close()

    def frame_geometry_round_trip() -> None:
        available = app.primaryScreen().availableGeometry()
        window = QDialog()
        manager = WorkspaceWindowManager("main")
        manager.register_window("test", window)
        try:
            for offset in (0, 86):
                rect = (available.left() + offset, available.top() + offset, 420, 315)
                snapshot = WorkspaceWindowLayout("main")
                snapshot.add_window(WindowPlacement("test", geometry=rect))
                for _ in range(4):
                    assert manager.restore_layout(snapshot) == ()
                    app.processEvents()
                    assert window.frameGeometry().getRect() == rect
                    snapshot = WorkspaceWindowLayout.from_dict(manager.save_layout().to_dict())
                    assert snapshot.window("test").geometry == rect
            window.close()
            manager.remove_window("test")
            window.deleteLater()
            window = QDialog()
            manager.register_window("test", window)
            assert manager.restore_layout(snapshot) == ()
            app.processEvents()
            assert window.frameGeometry().getRect() == rect
        finally:
            window.close()
            window.deleteLater()

    def hidden_host_can_override_pending_restore() -> None:
        window = QDialog()
        manager = WorkspaceWindowManager()
        manager.register_window("test", window)
        snapshot = WorkspaceWindowLayout()
        snapshot.add_window(WindowPlacement("test", geometry=(80, 80, 320, 240), visible=False))
        assert manager.restore_layout(snapshot) == ()
        assert window.windowHandle() is None
        window.setGeometry(110, 90, 360, 260)
        window.show()
        app.processEvents()
        assert window.geometry().getRect() == (110, 90, 360, 260)
        window.close()
        window.deleteLater()

    def reject_non_window_and_report_missing() -> None:
        manager = WorkspaceWindowManager()
        parent = QWidget()
        child = QLabel("child", parent)
        try:
            manager.register_window("child", child)
        except ValueError:
            pass
        else:
            raise AssertionError("子 QWidget 未被拒绝")
        layout = WorkspaceWindowLayout()
        layout.add_window(WindowPlacement("missing"))
        assert manager.restore_layout(layout) == ("窗口不存在: missing",)
        assert not manager.set_window_visible("missing", True)
        parent.close()

    def invalid_layout_entries_are_diagnosed() -> None:
        restored = WorkspaceWindowLayout.from_dict(
            {
                "workspace_id": "main",
                "windows": [
                    {"window_id": "ok", "geometry": [0, 0, 100, 100]},
                    {"window_id": "", "geometry": [0, 0, 100, 100]},
                    {"window_id": "bad", "geometry": [0, 0, 0, 100]},
                ],
            }
        )
        assert restored.window_ids == ("ok",)
        assert len(restored.diagnostics) == 2

    check("多窗口布局快照往返", layout_round_trip)
    check("顶层窗口保存、恢复和屏幕边界修正", manager_saves_and_restores_top_level_windows)
    check("外框几何往返四次及重建窗口后均不累计标题栏", frame_geometry_round_trip)
    check("首次显示前宿主调整优先于隐藏窗口的待恢复几何", hidden_host_can_override_pending_restore)
    check("拒绝子控件并诊断缺失窗口", reject_non_window_and_report_missing)
    check("损坏窗口条目保留诊断", invalid_layout_entries_are_diagnosed)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
