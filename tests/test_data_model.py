# -*- coding: utf-8 -*-
"""DataModel 的 Model/View 协议与数据边界测试。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QPersistentModelIndex, Qt

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataColumn, DataModel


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
    QCoreApplication.instance() or QCoreApplication([])

    def model_basics() -> None:
        model = DataModel(
            [
                DataColumn("name", "姓名"),
                DataColumn("score", "分数", editable=True),
            ],
            [{"name": "张三", "score": 90}, ["李四", 86]],
        )
        assert model.rowCount() == 2
        assert model.columnCount() == 2
        assert model.headerData(0, Qt.Horizontal) == "姓名"
        assert model.headerData(1, Qt.Vertical) == 2
        assert model.data(model.index(0, 0), Qt.DisplayRole) == "张三"
        assert model.data(model.index(1, 1), Qt.EditRole) == 86
        assert model.data(model.index(0, 0), Qt.ToolTipRole) is None
        assert model.rows()[0] == {"name": "张三", "score": 90}

    def editing_and_signals() -> None:
        model = DataModel(
            [
                DataColumn("name"),
                DataColumn(
                    "score",
                    editable=True,
                    validator=lambda value: value >= 0 or "分数不能为负数",
                ),
            ],
            [["张三", 90]],
        )
        changes = []
        model.dataChanged.connect(lambda *args: changes.append(args))
        assert not model.setData(model.index(0, 0), "王芳")
        assert model.setData(model.index(0, 1), 92)
        assert model.value(0, "score") == 92
        assert not model.setData(model.index(0, 1), -1)
        assert model.value(0, "score") == 92
        assert len(changes) == 1
        assert model.flags(model.index(0, 1)) & Qt.ItemIsEditable
        assert not model.flags(model.index(0, 0)) & Qt.ItemIsEditable

    def row_lifecycle() -> None:
        model = DataModel(["name", "score"])
        model.append_rows([["张三", 90], {"name": "李四"}])
        assert model.rowCount() == 2
        assert model.data(model.index(1, 1), Qt.DisplayRole) == ""
        model.set_rows([])
        assert model.rowCount() == 0
        model.append_rows([])
        assert model.rowCount() == 0

    def sorting() -> None:
        model = DataModel(
            ["name", "score"],
            [
                {"name": "b", "score": 2},
                {"name": "a", "score": 10},
                {"name": "c"},
                {"name": "A", "score": 1},
            ],
        )
        model.sort(1, Qt.AscendingOrder)
        assert [model.value(i, "score") for i in range(model.rowCount())] == [
            1, 2, 10, None
        ]
        model.sort(0, Qt.DescendingOrder)
        assert [model.value(i, "name") for i in range(model.rowCount())] == [
            "c", "b", "A", "a"
        ]

    def persistent_sorting() -> None:
        large = 2**58
        model = DataModel(["值"], [[large + 1], [large], [large], [], []])
        refs = [QPersistentModelIndex(model.index(i, 0)) for i in range(5)]
        during = []
        model.layoutAboutToBeChanged.connect(
            lambda: during.append(QPersistentModelIndex(model.index(1, 0)))
        )
        model.sort(0)
        assert [idx.row() for idx in refs] == [2, 0, 1, 3, 4]
        assert during[0].row() == 0
        model.sort(0, Qt.DescendingOrder)
        assert [idx.row() for idx in refs] == [0, 1, 2, 3, 4]
        assert [idx.row() for idx in during] == [1, 2]
        model.remove_rows(1)
        assert not refs[1].isValid() and refs[2].row() == 1

    def invalid_schema() -> None:
        for columns in (["name", "name"], [""]):
            try:
                DataModel(columns)
            except ValueError:
                continue
            raise AssertionError("非法列定义未被拒绝")
        try:
            DataModel(["name"], ["字符串不是数据行"])
        except TypeError:
            return
        raise AssertionError("非法数据行未被拒绝")

    def validator_contract() -> None:
        try:
            DataColumn("score", editable=True, validator="invalid")
        except TypeError:
            pass
        else:
            raise AssertionError("非法 validator 未被拒绝")
        model = DataModel(
            [DataColumn("value", editable=True, validator=lambda value: None)],
            [[1]],
        )
        assert model.setData(model.index(0, 0), 2)

    check("列定义、表头与显示数据", model_basics)
    check("可编辑列与 dataChanged", editing_and_signals)
    check("行追加、重置与空单元格", row_lifecycle)
    check("数值、文本和空值排序", sorting)
    check("精确排序大整数并区分重复行、空行与通知中新建的索引", persistent_sorting)
    check("非法列定义与数据行", invalid_schema)
    check("列级编辑校验器契约", validator_contract)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
