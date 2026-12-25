# -*- coding: utf-8 -*-
"""DataInspector 标题、属性快照和信号转发测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components.data_inspector import DataInspector
from InstructionX_UIKit.components.property_grid import PropertyEntry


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

    def snapshot_and_forwarding() -> None:
        inspector = DataInspector(
            [PropertyEntry("name", "名称", "文档")],
            title="检查",
        )
        assert inspector.title() == "检查"
        assert inspector.entries()[0].property_id == "name"
        assert inspector.property_grid().value("name") == "文档"
        changes = []
        inspector.property_changed.connect(lambda key, value: changes.append((key, value)))
        assert inspector.property_grid().set_value("name", "新文档")
        assert changes == [("name", "新文档")]
        inspector.deleteLater()

    def title_and_clear() -> None:
        inspector = DataInspector({"enabled": True}, title="属性")
        assert inspector.entries()[0].property_id == "enabled"
        inspector.set_title("")
        assert inspector.title() == ""
        inspector.clear()
        assert inspector.entries() == ()
        inspector.set_entries([PropertyEntry("count", "数量", 3)])
        assert inspector.entries()[0].value == 3
        inspector.deleteLater()

    def export_and_copy() -> None:
        inspector = DataInspector([
            PropertyEntry("name", "名称", "一,二"),
            PropertyEntry("flag", "启用", True),
            PropertyEntry("settings", "配置", {"x": 1}),
        ])
        inspector.show()
        app.processEvents()
        assert inspector.export_entries(",") == (
            '属性,值\n名称,"一,二"\n启用,是\n配置,"{""x"":1}"'
        )
        grid = inspector.property_grid()
        grid.selectRow(1)
        assert inspector.copy_selection() == "启用\t是"
        assert inspector.export_entries(selected_only=True) == "属性\t值\n启用\t是"
        grid.hideRow(1)
        assert "启用" not in inspector.export_entries()
        assert inspector.copy_selection() == "" and app.clipboard().text() == "启用\t是"
        grid.hideColumn(1)
        assert inspector.export_entries() == "属性\n名称\n配置"
        inspector.clear()
        assert inspector.export_entries() == ""
        try:
            inspector.export_entries("||")
        except ValueError:
            pass
        else:
            raise AssertionError("非法分隔符未被拒绝")
        inspector.close()

    check("属性快照和信号转发", snapshot_and_forwarding)
    check("标题和清空", title_and_clear)
    check("可见属性分隔文本、选区及空选区剪贴板保护", export_and_copy)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
