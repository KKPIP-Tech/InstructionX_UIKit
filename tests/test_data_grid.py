# -*- coding: utf-8 -*-
"""DataGrid 视图、空态和模型生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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

    def view_configuration() -> None:
        model = DataModel([DataColumn("name", "姓名")], [{"name": "张三"}])
        grid = DataGrid(model=model)
        grid.resize(360, 180)
        grid.show()
        app.processEvents()
        assert grid.model() is model
        assert not grid._empty_label.isVisible()
        assert grid.row_height() == 28
        grid.set_compact(True)
        assert grid.row_height() == 22
        grid.set_sorting_enabled(True)
        assert grid.isSortingEnabled()
        grid.set_empty_text("没有匹配记录")
        assert grid.empty_text() == "没有匹配记录"
        grid.close()

    def empty_state_tracks_model() -> None:
        populated = DataModel(["name"], [["张三"]])
        empty = DataModel(["name"])
        grid = DataGrid(model=populated)
        grid.resize(360, 180)
        grid.show()
        app.processEvents()
        grid.set_model(empty)
        app.processEvents()
        assert grid._empty_label.isVisible()
        populated.append_rows([["李四"]])
        app.processEvents()
        assert grid._empty_label.isVisible()
        empty.append_rows([["王芳"]])
        app.processEvents()
        assert not grid._empty_label.isVisible()
        grid.setModel(None)
        app.processEvents()
        assert grid._empty_label.isVisible()
        grid.close()

    def column_state_round_trip() -> None:
        grid = DataGrid(model=DataModel(["a", "b", "c"], [["1", "2", "3"]]))
        grid.resize(500, 200)
        grid.show()
        app.processEvents()
        header = grid.horizontalHeader()
        header.resizeSection(0, 140)
        header.setSectionHidden(1, True)
        header.moveSection(0, 2)
        saved = grid.column_state()
        assert len(saved) == 3
        assert any(item["hidden"] for item in saved)
        header.moveSection(header.visualIndex(2), 0)
        header.setSectionHidden(1, False)
        assert grid.restore_column_state(saved) == ()
        assert grid.column_state() == saved
        diagnostics = grid.restore_column_state(
            [{"logical": 99, "visual": 0, "width": 10}]
        )
        assert diagnostics
        grid.close()

    check("视图配置、行高和空态文案", view_configuration)
    check("模型替换与旧模型监听清理", empty_state_tracks_model)
    check("列顺序、宽度和显隐状态", column_state_round_trip)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
