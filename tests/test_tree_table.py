# -*- coding: utf-8 -*-
"""TreeTable 层级模型、行高和空态测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components.tree_table import TreeTable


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

    def model_and_hierarchy() -> None:
        model = QStandardItemModel()
        model.setHorizontalHeaderLabels(["名称", "值"])
        category = QStandardItem("水果")
        category.appendRow([QStandardItem("苹果"), QStandardItem("红")])
        model.appendRow([category, QStandardItem("分类")])
        tree = TreeTable(model)
        assert tree.model() is model
        assert tree.model().rowCount() == 1
        assert tree.model().index(0, 0).data() == "水果"
        parent_index = tree.model().index(0, 0)
        assert tree.model().rowCount(parent_index) == 1
        assert tree.model().index(0, 0, parent_index).data() == "苹果"
        assert tree.empty_text() == "暂无数据"
        tree.deleteLater()

    def density_and_empty_state() -> None:
        tree = TreeTable(empty_text="没有条目")
        assert tree.model() is None
        assert tree.row_height() == 28
        assert tree.empty_text() == "没有条目"
        tree.set_compact(True)
        assert tree.row_height() == 22
        tree.set_row_height(10)
        assert tree.row_height() == 16
        tree.set_empty_text("更新")
        assert tree.empty_text() == "更新"
        tree.set_root_decoration_visible(False)
        assert not tree.rootIsDecorated()
        tree.deleteLater()

    def model_validation_and_replacement() -> None:
        tree = TreeTable()
        model = QStandardItemModel()
        model.appendRow(QStandardItem("一项"))
        tree.set_model(model)
        assert tree.model() is model
        tree.set_sorting_enabled(True)
        tree.set_model(None)
        assert tree.model() is None
        try:
            tree.set_model(object())
        except TypeError:
            pass
        else:
            raise AssertionError("非法 TreeTable 模型未被拒绝")
        tree.deleteLater()

    check("模型和层级结构", model_and_hierarchy)
    check("密度和空态", density_and_empty_state)
    check("模型校验和替换", model_validation_and_replacement)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
