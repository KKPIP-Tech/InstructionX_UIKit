# -*- coding: utf-8 -*-
"""DockManager 面板拆分与标签分组测试。"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QSignalSpy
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
        traceback.print_exc()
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

    def split_group_again():
        for direction in (Qt.Horizontal, Qt.Vertical):
            for count in (2, 3, 4):
                window = QMainWindow()
                window.setCentralWidget(QLabel("中心"))
                window.setDockNestingEnabled(True)
                window.resize(960, 520)
                manager = DockManager(window)
                panels = [manager.add_panel(DockPanelSpec(key, key), QLabel(key))
                          for key in "abcd"[:count]]
                a, b = panels[:2]
                window.show()
                app.processEvents()
                assert manager.tabify_panels(manager.panel_ids) == ()
                app.processEvents()
                assert b in window.tabifiedDockWidgets(a)
                if count > 2:
                    panels[2].hide()
                    app.processEvents()
                    changed = QSignalSpy(panels[2].visibilityChanged)
                if count == 4:
                    panels[3].raise_()
                    app.processEvents()
                assert manager.split_panel("b", "a", direction)
                app.processEvents()
                if count > 2:
                    assert panels[2].isHidden() and not any(
                        changed.at(i)[0] for i in range(changed.count())
                    )
                    if count == 4:
                        assert not panels[3].visibleRegion().isEmpty()
                    panels[2].show()
                    app.processEvents()
                assert set(window.tabifiedDockWidgets(a)) == set(panels[2:])
                assert window.tabifiedDockWidgets(b) == []
                assert manager.save_layout().split_tree["operations"][0]["panel_id"] == "b"
                snapshot = manager.save_layout().to_dict()
                for native in (True, False):
                    if not native:
                        snapshot.pop("dock_state", None)
                    manager.tabify_panels(manager.panel_ids)
                    app.processEvents()
                    assert b in window.tabifiedDockWidgets(a)
                    assert manager.restore_layout(WorkspaceLayout.from_dict(snapshot)) == ()
                    a.raise_()
                    app.processEvents()
                    assert set(window.tabifiedDockWidgets(a)) == set(panels[2:])
                    assert not a.visibleRegion().isEmpty() and not b.visibleRegion().isEmpty()
                    if direction == Qt.Horizontal:
                        assert a.geometry().right() < b.x()
                    else:
                        assert a.geometry().bottom() < b.y()
                app.sendPostedEvents(None, QEvent.DeferredDelete)
                assert not manager.findChildren(QMainWindow)
                window.close()
                window.deleteLater()

    def split_into_group():
        window = QMainWindow()
        window.resize(1000, 600)
        window.setCentralWidget(QLabel("中心"))
        manager = _manager(window)
        manager.set_panel_area("three", "right")
        manager.tabify_panels(["one", "two"])
        app.processEvents()
        assert manager.split_panel("three", "one", "vertical")
        app.processEvents()
        assert manager.panel_area("three") == "left"
        assert window.tabifiedDockWidgets(manager.panel("one")) == [manager.panel("two")]
        assert not manager.panel("three").visibleRegion().isEmpty()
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
    check("合并后按两种方向拆分，保留隐藏与其余标签，窗口状态和结构化快照均可还原", split_group_again)
    check("从其他区域拆入已有标签组时保留目标组", split_into_group)
    check("浮动面板拆分和分组诊断", floating_panel_is_diagnosed)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
