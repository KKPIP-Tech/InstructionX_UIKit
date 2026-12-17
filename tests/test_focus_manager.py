# -*- coding: utf-8 -*-
"""FocusManager 焦点顺序、跳过禁用项和生命周期测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import FocusManager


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

    def focus_order_and_navigation() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        first, second, third = QLineEdit(), QLineEdit(), QLineEdit()
        for widget in (first, second, third):
            layout.addWidget(widget)
        root.show()
        app.processEvents()
        manager = FocusManager(root)
        assert manager.set_focus_order((first, second, third)) == (
            first,
            second,
            third,
        )
        assert manager.focus(0)
        app.processEvents()
        assert manager.current_widget is first
        assert manager.focus_next()
        app.processEvents()
        assert manager.current_widget is second
        assert manager.focus_next()
        app.processEvents()
        assert manager.current_widget is third
        assert manager.focus_next(wrap=False) is False
        manager.close()
        root.close()

    def skip_disabled_and_match_descendant_focus() -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        first, second, third = QLineEdit(), QLineEdit(), QLineEdit()
        for widget in (first, second, third):
            layout.addWidget(widget)
        root.show()
        app.processEvents()
        manager = FocusManager(root)
        manager.set_focus_order((first, second, third))
        assert manager.focus(2)
        app.processEvents()
        second.setEnabled(False)
        assert manager.focus_previous()
        app.processEvents()
        assert manager.current_widget is first
        manager.clear()
        assert manager.focus_order == ()
        manager.close()
        root.close()

    def reject_invalid_order() -> None:
        root = QWidget()
        manager = FocusManager(root)
        try:
            widget = QLineEdit()
            manager.set_focus_order((widget, widget))
        except ValueError:
            pass
        else:
            raise AssertionError("重复控件未被拒绝")
        try:
            manager.set_focus_order((object(),))
        except TypeError:
            pass
        else:
            raise AssertionError("非法焦点控件未被拒绝")
        manager.close()
        root.close()

    check("焦点顺序和前后导航", focus_order_and_navigation)
    check("跳过禁用项和清空顺序", skip_disabled_and_match_descendant_focus)
    check("非法焦点顺序输入被拒绝", reject_invalid_order)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
