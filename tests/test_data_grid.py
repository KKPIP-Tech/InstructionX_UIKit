# -*- coding: utf-8 -*-
"""DataGrid 视图、空态和模型生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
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

    def loading_and_incremental_data() -> None:
        model = DataModel(["甲", "乙", "丙"])
        grid = DataGrid(model, empty_text="没有记录")
        grid.resize(550, 320)
        grid.show()
        grid.set_frozen_columns([0])
        changes = []
        grid.loading_changed.connect(changes.append)
        grid.set_loading(True, "读取中")
        app.processEvents()
        assert grid._empty_label.isVisible() and grid._empty_label.text() == "读取中"
        assert grid._empty_label.width() == grid.viewport().width() + grid._frozen_view.width()
        model.append_rows([[i, i + 1, i + 2] for i in range(100)])
        grid.selectRow(25)
        grid.verticalScrollBar().setValue(624)
        app.processEvents()
        assert grid._loading_label.isVisible() and grid.is_loading()
        assert not grid._empty_label.isVisible()
        grid.set_loading(True, "正在刷新")
        assert grid._loading_label.text() == "正在刷新"
        grid.set_loading(False)
        app.processEvents()
        assert not grid._loading_label.isVisible() and changes == [True, False]
        assert grid.verticalScrollBar().value() == 624 and grid.currentIndex().row() == 25
        model.set_rows([])
        app.processEvents()
        assert grid._empty_label.isVisible() and grid._empty_label.text() == "没有记录"
        grid.close()

    def status_bounds() -> None:
        for frozen in ([], [0]):
            model = DataModel(["甲", "乙", "丙"])
            grid = DataGrid(model, empty_text="没有匹配记录")
            grid.resize(440, 180)
            grid.show()
            app.processEvents()
            grid.set_frozen_columns(frozen)
            changes = []
            grid.loading_changed.connect(changes.append)
            grid.set_loading(True, "正在读取下一批数据")
            for populated in (False, True, False):
                model.set_rows([[i, i + 1, i + 2] for i in range(60)] if populated else [])
                app.processEvents()
                label = grid._loading_label if populated else grid._empty_label
                for w, h in ((360, 160), (360, 48), (108, 94), (48, 48), (20, 20), (440, 180)):
                    grid.resize(w, h)
                    app.processEvents()
                    area = grid.viewport().geometry()
                    if grid._frozen_active:
                        area = area.united(grid._frozen_view.geometry())
                        area.setTop(grid.viewport().y())
                    assert changes == [True] and grid.is_loading()
                    if h >= 160:
                        assert label.isVisible() and label.text() == "正在读取下一批数据"
                    if area.height() < label.sizeHint().height():
                        assert not label.isVisible()
                    if label.isVisible():
                        rect = label.geometry()
                        assert label.text() and area.contains(rect), (area, rect)
                        assert not grid.horizontalHeader().geometry().intersects(rect)
                        assert label.testAttribute(Qt.WA_TransparentForMouseEvents)
                        assert grid.childAt(rect.center()) is not label
            grid.set_loading(False)
            assert changes == [True, False] and grid._empty_label.text() == "没有匹配记录"
            grid.close()

    def audit_overlays() -> None:
        from tools.audit_components import audit_widget

        model = DataModel(["甲", "乙"])
        grid = DataGrid(model)
        grid.resize(360, 160)
        grid.show()
        app.processEvents()
        label = grid._empty_label

        def collision():
            return any(issue.kind == "COLLIDE" for issue in audit_widget(grid, "data_grid"))

        assert label.isVisible() and not collision()
        label.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        assert collision()
        label.setAttribute(Qt.WA_TransparentForMouseEvents)
        label.move(label.x(), label.y() - 5)
        assert collision()
        label.setGeometry(grid.viewport().geometry())
        assert not collision()
        model.append_rows([[1, 2]])
        app.processEvents()
        assert not label.isVisible() and not collision()
        label.show()
        assert collision()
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
    check("冻结区空态与增量加载提示不改变选区和滚动位置", loading_and_incremental_data)
    check("小窗口收起放不下的提示，恢复尺寸后仍显示最新加载状态并允许鼠标穿透", status_bounds)
    check("版面审计仍报告拦截鼠标、偏离视口或覆盖已有数据的错误提示", audit_overlays)
    check("列顺序、宽度和显隐状态", column_state_round_trip)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
