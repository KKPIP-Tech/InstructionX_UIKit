# -*- coding: utf-8 -*-
"""DataGrid 选区复制测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataModel
from InstructionX_UIKit.components import DataGrid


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

    def copy_rectangular_selection() -> None:
        grid = DataGrid(
            model=DataModel(
                ["name", "value"],
                [["第一行", 10], ["第二行", 20]],
            )
        )
        grid.resize(360, 180)
        grid.show()
        app.processEvents()
        grid.selectAll()
        assert grid.copy_selection() == "第一行\t10\n第二行\t20"
        assert grid.export_selection(",", include_headers=True) == "name,value\n第一行,10\n第二行,20"
        assert app.clipboard().text() == "第一行\t10\n第二行\t20"
        grid.close()

    def copy_shortcut_and_empty_selection() -> None:
        grid = DataGrid(model=DataModel(["name"], [["内容"]]))
        grid.show()
        app.processEvents()
        grid.selectAll()
        event = QKeyEvent(QEvent.KeyPress, Qt.Key_C, Qt.ControlModifier)
        grid.keyPressEvent(event)
        assert event.isAccepted()
        assert app.clipboard().text() == "内容"
        grid.clearSelection()
        assert grid.copy_selection() == ""
        grid.close()

    def copy_without_model() -> None:
        grid = DataGrid()
        assert grid.copy_selection() == ""
        grid.close()

    def export_validation() -> None:
        grid = DataGrid(model=DataModel(["name"], [["内容"]]))
        grid.selectAll()
        for delimiter in ("", "||", None):
            try:
                grid.export_selection(delimiter)
            except ValueError:
                pass
            else:
                raise AssertionError("非法分隔符未被拒绝")
        grid.close()

    check("复制完整选区为制表符文本", copy_rectangular_selection)
    check("Ctrl+C 快捷键和空选区", copy_shortcut_and_empty_selection)
    check("无模型时复制返回空文本", copy_without_model)
    check("导出文本和分隔符校验", export_validation)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
