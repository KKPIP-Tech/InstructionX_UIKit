# -*- coding: utf-8 -*-
"""DataFilterProxyModel 多条件过滤测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import DataFilterProxyModel, DataModel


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

    def match_all_terms() -> None:
        source = DataModel(
            ["name", "kind"],
            [["Alpha", "One"], ["Alpha", "Two"], ["Beta", "One"]],
        )
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(source)
        proxy.set_filter_terms(["alpha", "one"])
        assert proxy.rowCount() == 1
        assert proxy.filter_terms() == ("alpha", "one")
        assert proxy.filter_match_all()

    def match_any_terms_and_columns() -> None:
        source = DataModel(
            ["name", "kind"],
            [["Alpha", "One"], ["Alpha", "Two"], ["Beta", "Three"]],
        )
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(source)
        proxy.set_filter_columns([1])
        proxy.set_filter_terms(["one", "three"], match_all=False)
        assert proxy.rowCount() == 2
        assert proxy.filter_columns() == (1,)
        assert not proxy.filter_match_all()

    def text_mode_clears_terms() -> None:
        source = DataModel(["name"], [["Alpha"], ["Beta"]])
        proxy = DataFilterProxyModel()
        proxy.setSourceModel(source)
        proxy.set_filter_terms(["alpha", "beta"])
        proxy.set_filter_text("beta")
        assert proxy.filter_terms() == ()
        assert proxy.rowCount() == 1
        proxy.clear_filter()
        assert proxy.rowCount() == 2
        try:
            proxy.set_filter_terms("beta")
        except TypeError:
            pass
        else:
            raise AssertionError("字符串过滤词未被拒绝")

    check("全部条件过滤", match_all_terms)
    check("任一条件和指定列过滤", match_any_terms_and_columns)
    check("单文本模式清理多条件状态", text_mode_clears_terms)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
