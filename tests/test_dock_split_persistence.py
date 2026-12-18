# -*- coding: utf-8 -*-
"""DockManager 拆分关系保存与恢复测试。"""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDockWidget, QLabel, QMainWindow, QToolBar

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DockManager, DockPanelSpec, LayoutPersistence, WorkspaceLayout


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

    def window_with_docks(toolbar=False):
        window = QMainWindow()
        window.setCentralWidget(QLabel("中央区域"))
        window.setDockNestingEnabled(True)
        window.resize(1040, 660)
        manager = DockManager(window)
        for key in ("a", "b", "c", "d"):
            manager.add_panel(DockPanelSpec(key, key), QLabel(key))
        if toolbar:
            bar = QToolBar("操作栏", window)
            bar.setObjectName("tools")
            bar.addAction("操作")
            window.addToolBar(bar)
        assert all(p.visible for p in manager.save_layout().panels)
        window.show()
        app.processEvents()
        return window, manager

    def exact_geometry_and_tabs():
        for toolbar in (False, True):
            window, manager = window_with_docks(toolbar)
            a, b, c, d = (manager.panel(k) for k in "abcd")
            # 绕过管理器直接操作窗口，对应用户调整且没有程序化拆分记录。
            window.splitDockWidget(a, b, Qt.Horizontal)
            window.splitDockWidget(a, c, Qt.Vertical)
            window.tabifyDockWidget(c, d)
            window.resizeDocks([a, b], [194, 263], Qt.Horizontal)
            window.resizeDocks([a, c], [205, 400], Qt.Vertical)
            d.raise_()
            app.processEvents()
            assert a.x() < b.x() and a.width() != b.width() and d.y() > a.y()
            before = [p.geometry() for p in (a, b, d)]
            if toolbar:
                assert "dock_state" not in manager.save_layout().to_dict()
            layout = manager.save_layout(include_toolbars=toolbar)
            assert layout.split_tree is None
            assert layout.to_dict()["dock_state"]
            with TemporaryDirectory(dir=ROOT / "temp") as directory:
                path = LayoutPersistence.save(Path(directory) / "布局.json", layout)
                restored, diagnostics = LayoutPersistence.load(path)
                assert not diagnostics
            other, target = window_with_docks(toolbar)
            assert target.restore_layout(restored, include_toolbars=toolbar) == ()
            app.processEvents()
            assert before == [target.panel(k).geometry() for k in "abd"]
            assert target.panel("d") in other.tabifiedDockWidgets(target.panel("c"))
            assert target.panel("d").visibleRegion().isEmpty() is False
            window.close()
            other.close()

    def structured_snapshot_wins():
        window, manager = window_with_docks()
        manager.split_panel("b", "a", "horizontal")
        app.processEvents()
        snapshot = manager.save_layout()
        payload = snapshot.to_dict()
        assert "dock_state" in payload
        snapshot.replace_panel(replace(snapshot.panel("b"), area="right"))
        snapshot.set_split_tree(None)
        assert "dock_state" not in snapshot.to_dict()
        assert manager.restore_layout(snapshot) == ()
        assert manager.panel_area("b") == "right"
        payload["panels"][0]["visible"] = False
        assert manager.restore_layout(WorkspaceLayout.from_dict(payload)) == ()
        assert manager.panel("a").isHidden()
        payload["dock_state"] = "x" * 64 + ".%%%"
        assert manager.restore_layout(WorkspaceLayout.from_dict(payload)) == ()
        assert manager.panel("a").isHidden()
        payload["dock_state"] = "x" * 1_048_577
        fallback = WorkspaceLayout.from_dict(payload)
        assert len(fallback.diagnostics) == 1 and "dock_state" not in fallback.to_dict()
        assert manager.restore_layout(fallback) == ()
        window.close()

    def respect_foreign_widgets():
        window, manager = window_with_docks(True)
        bar = window.findChild(QToolBar, "tools")
        full = manager.save_layout(include_toolbars=True)
        window.addToolBar(Qt.BottomToolBarArea, bar)
        assert manager.restore_layout(full) == ()
        assert window.toolBarArea(bar) == Qt.BottomToolBarArea
        assert manager.restore_layout(full, include_toolbars=True) == ()
        assert window.toolBarArea(bar) == Qt.TopToolBarArea
        bar.setObjectName("")
        assert "dock_state" not in manager.save_layout(include_toolbars=True).to_dict()
        bar.setObjectName("tools")
        foreign = QDockWidget("非托管面板", window)
        foreign.setObjectName("independent")
        window.addDockWidget(Qt.RightDockWidgetArea, foreign)
        assert "dock_state" not in manager.save_layout(include_toolbars=True).to_dict()
        assert manager.restore_layout(full, include_toolbars=True) == ()
        assert window.dockWidgetArea(foreign) == Qt.RightDockWidgetArea
        window.close()

    def stale_split_after_area_change():
        window, manager = window_with_docks()
        assert manager.split_panel("b", "a")
        assert manager.set_panel_area("b", "right")
        layout = manager.save_layout()
        assert layout.split_tree is None
        assert manager.restore_layout(layout) == ()
        assert manager.panel_area("b") == "right"
        window.close()

    (ROOT / "temp").mkdir(exist_ok=True)
    check("Dock 拆分关系保存与恢复", save_and_restore_split_operations)
    check("手动嵌套拆分、尺寸和活动标签跨窗口与 JSON 还原", exact_geometry_and_tabs)
    check("位置编辑、损坏或过大状态回退到结构化布局", structured_snapshot_wins)
    check("未授权工具栏和外部 Dock 不参与精确重放", respect_foreign_widgets)
    check("切换区域后清理过期拆分记录", stale_split_after_area_change)
    check("无效拆分关系返回诊断", invalid_operations_are_diagnosed)
    check("移除面板清理过期拆分关系", removing_panel_drops_stale_operations)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
