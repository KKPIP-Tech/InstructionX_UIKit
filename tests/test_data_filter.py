# -*- coding: utf-8 -*-
"""DataFilterProxyModel 的过滤契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataColumn, DataFilterProxyModel, DataModel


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

    def all_columns() -> None:
        source = DataModel(
            [DataColumn("name"), DataColumn("kind")],
            [["Alpha", "One"], ["Beta", "Two"], ["Gamma", "One"]],
        )
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(source)
        assert proxy.rowCount() == 3
        proxy.set_filter_text("a")
        assert proxy.rowCount() == 3
        proxy.set_filter_text("two")
        assert proxy.rowCount() == 1
        assert proxy.data(proxy.index(0, 0)) == "Beta"
        assert proxy.filter_text() == "two"

    def selected_columns_and_signal() -> None:
        source = DataModel(["name", "kind"], [["Alpha", "One"], ["Beta", "Two"]])
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(source)
        changed = []
        proxy.filter_text_changed.connect(changed.append)
        proxy.set_filter_columns([1, 1])
        assert proxy.filter_columns() == (1,)
        proxy.set_filter_text("alpha")
        assert proxy.rowCount() == 0
        proxy.set_filter_text("one")
        assert proxy.rowCount() == 1
        assert changed == ["alpha", "one"]
        proxy.clear_filter()
        assert proxy.rowCount() == 2

    def invalid_columns() -> None:
        proxy = DataFilterProxyModel()
        try:
            proxy.set_filter_columns([-1])
        except ValueError:
            pass
        else:
            raise AssertionError("负数过滤列未被拒绝")

    check("全部列大小写不敏感过滤", all_columns)
    check("指定列过滤和信号", selected_columns_and_signal)
    check("非法过滤列校验", invalid_columns)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
