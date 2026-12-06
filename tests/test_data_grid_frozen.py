# -*- coding: utf-8 -*-
"""DataGrid 冻结列的显隐、诊断和生命周期测试。"""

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

    def freeze_and_restore() -> None:
        model = DataModel(
            [DataColumn("a", "A"), DataColumn("b", "B"), DataColumn("c", "C")],
            [["1", "2", "3"]],
        )
        grid = DataGrid(model)
        grid.resize(600, 240)
        grid.show()
        app.processEvents()
        diagnostics = grid.set_frozen_columns([0, 1, 1, 99])
        app.processEvents()
        assert diagnostics == ("固定列 3 超出当前列范围",)
        assert grid.frozen_columns() == (0, 1)
        assert grid.horizontalHeader().isSectionHidden(0)
        assert grid.horizontalHeader().isSectionHidden(1)
        assert not grid.horizontalHeader().isSectionHidden(2)
        assert grid._frozen_view.isVisible()
        assert grid._frozen_view.width() > 0
        assert grid.set_frozen_columns(None) == ()
        assert grid.frozen_columns() == ()
        assert not grid.horizontalHeader().isSectionHidden(0)
        assert not grid.horizontalHeader().isSectionHidden(2)
        grid.close()

    def preserve_existing_hidden_state() -> None:
        grid = DataGrid(DataModel(["a", "b"], [[1, 2]]))
        grid.resize(400, 180)
        grid.show()
        app.processEvents()
        grid.horizontalHeader().setSectionHidden(0, True)
        assert grid.set_frozen_columns([0]) == ()
        assert grid.set_frozen_columns(None) == ()
        assert grid.horizontalHeader().isSectionHidden(0)
        assert grid.set_frozen_columns("bad") == ("固定列必须是数组",)
        assert grid.set_frozen_columns(0) == ("固定列必须是数组",)
        grid.close()

    check("冻结列显示和恢复", freeze_and_restore)
    check("保留原有列显隐状态", preserve_existing_hidden_state)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
