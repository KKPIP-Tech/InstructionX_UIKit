# -*- coding: utf-8 -*-
"""DataGrid 剪贴板粘贴测试。"""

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

from InstructionX_UIKit import DataColumn, DataModel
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

    def paste_into_editable_cells() -> None:
        model = DataModel(
            [DataColumn("name", editable=True), DataColumn("score", editable=True)],
            [["张三", "90"], ["李四", "86"]],
        )
        grid = DataGrid(model=model)
        grid.show()
        app.processEvents()
        grid.setCurrentIndex(model.index(0, 0))
        app.clipboard().setText("王芳\t92\n赵六\t88")
        assert grid.paste_clipboard()
        assert model.value(0, 0) == "王芳"
        assert model.value(1, 1) == "88"
        grid.close()

    def shortcut_and_read_only_cells() -> None:
        model = DataModel(
            [DataColumn("name"), DataColumn("score", editable=True)],
            [["原值", "1"]],
        )
        grid = DataGrid(model=model)
        grid.show()
        app.processEvents()
        grid.setCurrentIndex(model.index(0, 0))
        app.clipboard().setText("新值\t2")
        event = QKeyEvent(QEvent.KeyPress, Qt.Key_V, Qt.ControlModifier)
        grid.keyPressEvent(event)
        assert event.isAccepted()
        assert model.value(0, 0) == "原值"
        assert model.value(0, 1) == "2"
        grid.close()

    def paste_without_target() -> None:
        grid = DataGrid(model=DataModel([DataColumn("name", editable=True)]))
        app.clipboard().setText("内容")
        assert not grid.paste_clipboard()
        grid.close()

    check("粘贴多行多列到可编辑单元格", paste_into_editable_cells)
    check("Ctrl+V 跳过只读单元格", shortcut_and_read_only_cells)
    check("没有目标单元格时粘贴失败", paste_without_target)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
