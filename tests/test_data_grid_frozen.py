# -*- coding: utf-8 -*-
"""DataGrid 冻结列的显隐、诊断和生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel, QPersistentModelIndex, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataColumn, DataFilterProxyModel, DataModel, ThemeManager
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
    ThemeManager.instance().apply(app)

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

    def geometry_and_interaction() -> None:
        grid = DataGrid(DataModel(
            [f"列{i}" for i in range(8)],
            [[f"行{row}列{i}" for i in range(8)] for row in range(120)],
        ))
        grid.resize(514, 263)
        grid.show()
        app.processEvents()
        vertical = grid.verticalHeader()
        initial = (vertical.isHidden(), vertical.minimumWidth(), vertical.maximumWidth())
        assert grid.set_frozen_columns([0, 2, 1]) == ("固定列必须从第 0 列连续指定",)
        assert grid.frozen_columns() == (0,)
        assert grid.set_frozen_columns([0, 1]) == ()
        grid.set_sorting_enabled(True)
        app.processEvents()
        frozen = grid._frozen_view
        assert frozen.horizontalHeader().isVisible()
        QTest.mouseClick(frozen.horizontalHeader().viewport(), Qt.LeftButton,
                         pos=QPoint(150, 12))
        assert grid.horizontalHeader().sortIndicatorSection() == 1
        QTest.mouseClick(frozen.viewport(), Qt.LeftButton, pos=QPoint(14, 42))
        assert grid.currentIndex().row() == 1
        assert len(grid.selectionModel().selectedIndexes()) == 8
        frozen.setColumnWidth(0, 146)
        for mode, height in (("dark", 44), ("light", 22)):
            ThemeManager.instance().set_mode(mode)
            grid.set_row_height(height)
            grid.resize(560, 330)
            app.processEvents()
            origin = frozen.viewport().mapTo(grid, QPoint())
            grid.horizontalScrollBar().setValue(124)
            grid.verticalScrollBar().setValue(152)
            app.processEvents()
            assert grid.horizontalScrollBar().value() == 124
            assert frozen.viewport().mapTo(grid, QPoint()) == origin
            assert origin.y() == grid.viewport().y()
            assert frozen.x() + frozen.width() == grid.viewport().x()
            assert frozen.horizontalHeader().height() == grid.horizontalHeader().height()
            assert frozen.verticalScrollBar().value() == 152
            assert frozen.verticalScrollBar().maximum() == grid.verticalScrollBar().maximum()
            frozen.verticalScrollBar().setValue(500)
            assert grid.verticalScrollBar().value() == 500
            assert grid.rowAt(1) == frozen.rowAt(1)
        grid.resize(140, 150)
        app.processEvents()
        assert not frozen.isVisible() and not grid.isColumnHidden(0)
        assert grid.frozen_columns() == (0, 1)
        grid.resize(560, 330)
        app.processEvents()
        assert frozen.isVisible() and grid.isColumnHidden(0)
        grid.set_frozen_columns(None)
        assert grid.columnWidth(0) == 146
        assert (vertical.isHidden(), vertical.minimumWidth(), vertical.maximumWidth()) == initial
        grid.set_frozen_columns(range(8))
        app.processEvents()
        assert not frozen.isVisible() and grid.viewport().width() > 0
        grid.close()

    def sort_with_selection() -> None:
        for use_proxy in (False, True):
            source = DataModel(
                ["标识", "分数"],
                [["甲", 6], ["乙", 1], ["丙", 6], ["丁", None], ["戊", 0]],
            )
            proxy = DataFilterProxyModel()
            proxy.setSourceModel(source)
            model = proxy if use_proxy else source
            grid = DataGrid(model)
            grid.set_frozen_columns([0])
            grid.show()
            app.processEvents()
            selection = grid.selectionModel()
            grid.setCurrentIndex(model.index(2, 0))
            selection.select(model.index(0, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
            original = QPersistentModelIndex(model.index(2, 1))
            for order in (Qt.AscendingOrder, Qt.DescendingOrder):
                source.sort(1, order)
                app.processEvents()
                assert grid.currentIndex().data() == "丙"
                assert grid._frozen_view.currentIndex() == grid.currentIndex()
                assert {i.data() for i in selection.selectedRows()} == {"甲", "丙"}
                assert model.index(original.row(), 0).data() == "丙"
            grid.close()

    def selection_and_snapshot() -> None:
        model = DataModel(
            [DataColumn(key, editable=True) for key in "abcde"],
            [[1, 2, 3, 4, 5], [6, 7, 8, 9, 0]],
        )
        grid = DataGrid(model)
        grid.resize(500, 250)
        grid.show()
        app.processEvents()
        grid.set_frozen_columns([0, 1])
        header = grid.horizontalHeader()
        header.setSectionHidden(2, True)
        header.moveSection(4, 3)
        grid.selectAll()
        app.processEvents()
        assert grid.export_selection(",", True) == "a,b,e,d\n1,2,5,4\n6,7,0,9"
        assert grid.copy_selection() == "1\t2\t5\t4\n6\t7\t0\t9"
        snapshot = grid.column_state()
        assert snapshot[0]["width"] > 0 and not snapshot[0]["hidden"]
        snapshot[0]["width"] = 156
        assert not grid.restore_column_state(snapshot)
        assert grid._frozen_view.columnWidth(0) == 156
        grid.setCurrentIndex(model.index(0, 0))
        app.clipboard().setText('"一\n二"\t"三\t四"\t4\t5')
        assert grid.paste_clipboard()
        assert model.row(0) == ("一\n二", "三\t四", 3, "5", "4")
        grid.selectRow(0)
        assert grid.copy_selection() == '"一\n二"\t"三\t四"\t4\t5'
        grid.set_frozen_columns(None)
        assert not grid.isColumnHidden(0) and grid.columnWidth(0) == 156
        assert grid.isColumnHidden(2)
        grid.close()

    check("冻结列显示和恢复", freeze_and_restore)
    check("保留原有列显隐状态", preserve_existing_hidden_state)
    check("冻结区排序、选择、双向滚动、行对齐和窄窗恢复", geometry_and_interaction)
    check("冻结列快照与隐藏、调序、带引号多行选区往返", selection_and_snapshot)
    check("冻结列和代理排序后当前行与多选区跟随同值记录", sort_with_selection)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
