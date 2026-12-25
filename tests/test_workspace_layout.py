# -*- coding: utf-8 -*-
"""WorkspaceLayout 布局 Schema、恢复和诊断测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import PanelPlacement, WorkspaceLayout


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
    def round_trip() -> None:
        layout = WorkspaceLayout("main")
        layout.add_panel(PanelPlacement("explorer", "sidebar", "left"))
        layout.add_panel(
            PanelPlacement(
                "output",
                area="float",
                tab_group="lower",
                floating_geometry=(10, 20, 800, 400),
            )
        )
        layout.set_active_panel("explorer")
        layout.set_split_tree({"type": "tabs", "panels": ["explorer"]})
        restored = WorkspaceLayout.from_dict(layout.to_dict())
        assert restored.workspace_id == "main"
        assert restored.panel_ids == ("explorer", "output")
        assert restored.active_panel == "explorer"
        assert restored.panel("output").floating_geometry == (10, 20, 800, 400)
        assert restored.split_tree == {"type": "tabs", "panels": ["explorer"]}

    def panel_lifecycle() -> None:
        layout = WorkspaceLayout()
        panel = PanelPlacement("panel")
        layout.add_panel(panel)
        try:
            layout.add_panel(panel)
        except ValueError:
            pass
        else:
            raise AssertionError("重复面板未被拒绝")
        layout.set_active_panel("panel")
        assert layout.remove_panel("panel") == panel
        assert layout.active_panel is None
        assert layout.remove_panel("missing") is None

    def recovery_diagnostics() -> None:
        payload = {
            "workspace_id": "main",
            "layout_version": 1,
            "panels": [
                {"panel_id": "valid", "area": "center"},
                {"panel_id": "", "area": "center"},
                {"panel_id": "bad-float", "area": "float"},
                {"panel_id": "valid", "area": "right"},
            ],
            "active_panel": "missing",
            "split_tree": [],
        }
        restored = WorkspaceLayout.from_dict(payload)
        assert restored.panel_ids == ("valid",)
        assert len(restored.diagnostics) == 5
        assert restored.active_panel is None

    def invalid_schema() -> None:
        try:
            PanelPlacement("floating", area="float")
        except ValueError:
            pass
        else:
            raise AssertionError("浮动面板缺少几何时未被拒绝")
        try:
            WorkspaceLayout.from_dict({"layout_version": 2})
        except ValueError:
            pass
        else:
            raise AssertionError("未知布局版本未被拒绝")

    check("布局序列化与恢复", round_trip)
    check("面板注册、活动状态与移除", panel_lifecycle)
    check("损坏面板与缺失引用诊断", recovery_diagnostics)
    check("浮动面板和未知版本校验", invalid_schema)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
