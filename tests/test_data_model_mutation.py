# -*- coding: utf-8 -*-
"""DataModel 批量插入和移除行测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataModel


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

    def insertion_and_removal_signals() -> None:
        model = DataModel(["value"], [["a"], ["d"]])
        inserted = []
        removed = []
        model.rowsInserted.connect(lambda *_args: inserted.append(True))
        model.rowsRemoved.connect(lambda *_args: removed.append(True))
        assert model.insert_rows(1, [["b"], ["c"]])
        assert model.rows() == (("a",), ("b",), ("c",), ("d",))
        assert inserted == [True]
        assert model.remove_rows(1, 2)
        assert model.rows() == (("a",), ("d",))
        assert removed == [True]

    def boundary_and_empty_inputs() -> None:
        model = DataModel(["value"], [["a"]])
        assert model.insert_rows(-10, [["before"]])
        assert model.insert_rows(99, [["after"]])
        assert model.rows() == (("before",), ("a",), ("after",))
        assert not model.insert_rows(0, [])
        assert not model.remove_rows(-1)
        assert not model.remove_rows(99)
        assert not model.remove_rows(0, 0)

    check("批量行变更信号和顺序", insertion_and_removal_signals)
    check("边界位置和空输入", boundary_and_empty_inputs)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
