# -*- coding: utf-8 -*-
"""LogViewer 有界增量追加与只读契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.components import LogViewer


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
    QApplication.instance() or QApplication([])

    def append_and_trim() -> None:
        viewer = LogViewer(max_lines=3)
        appended: list[str] = []
        trimmed: list[int] = []
        viewer.line_appended.connect(appended.append)
        viewer.lines_trimmed.connect(trimmed.append)
        viewer.append_line("第一行")
        viewer.append_lines(["第二行", "第三行", "第四行"])
        assert viewer.isReadOnly()
        assert viewer.line_count() == 3
        assert viewer.toPlainText().splitlines() == ["第二行", "第三行", "第四行"]
        assert appended == ["第一行", "第二行", "第三行", "第四行"]
        assert trimmed == [1]

    def replace_and_clear() -> None:
        viewer = LogViewer(max_lines=2)
        viewer.set_lines(["a", "b", "c"])
        assert viewer.line_count() == 2
        assert viewer.toPlainText().splitlines() == ["b", "c"]
        viewer.set_max_lines(1)
        assert viewer.max_lines == 1
        assert viewer.toPlainText() == "c"
        viewer.clear_log()
        assert viewer.line_count() == 0
        assert viewer.toPlainText() == ""

    def filter_and_auto_scroll() -> None:
        viewer = LogViewer(max_lines=10)
        viewer.set_lines(["INFO ready", "WARN slow", "info done"])
        viewer.set_filter_text("info")
        visible = []
        block = viewer.document().begin()
        while block.isValid():
            visible.append(block.isVisible())
            block = block.next()
        assert visible == [True, False, True]
        viewer.set_filter_text("")
        block = viewer.document().begin()
        while block.isValid():
            assert block.isVisible()
            block = block.next()
        viewer.set_auto_scroll(False)
        assert viewer.auto_scroll is False

    def validate_inputs() -> None:
        for value in (0, -1, True, "3"):
            try:
                LogViewer(value)
            except (TypeError, ValueError):
                pass
            else:
                raise AssertionError(f"非法 max_lines 未被拒绝: {value!r}")
        viewer = LogViewer()
        for method in (viewer.append_lines, viewer.set_lines):
            try:
                method("单个字符串")
            except TypeError:
                pass
            else:
                raise AssertionError("字符串输入未被拒绝")

    check("日志追加超过上限时保留最新行", append_and_trim)
    check("日志替换、缩减上限和清空", replace_and_clear)
    check("日志过滤和自动滚动开关", filter_and_auto_scroll)
    check("日志查看器参数校验", validate_inputs)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
