# -*- coding: utf-8 -*-
"""JsonEditor 格式化、校验和宿主数据边界测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit.code_editor import JsonEditor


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

    def format_and_read_value() -> None:
        editor = JsonEditor({"name": "UIKit", "items": [1, 2]}, indent=4)
        assert editor.editor().language() == "json"
        assert editor.indent == 4
        assert '"name": "UIKit"' in editor.text()
        assert editor.validate()
        assert editor.json_value() == {"name": "UIKit", "items": [1, 2]}
        editor.set_indent(2)
        editor.set_json([True, None, "文本"])
        assert editor.json_value() == [True, None, "文本"]

    def invalid_text_reports_without_erasing() -> None:
        editor = JsonEditor()
        states: list[tuple[bool, str]] = []
        editor.validation_changed.connect(lambda valid, message: states.append((valid, message)))
        editor.set_text('{"broken":')
        assert not editor.validate()
        assert editor.last_error()
        assert editor.text() == '{"broken":'
        try:
            editor.json_value()
        except ValueError:
            pass
        else:
            raise AssertionError("非法 JSON 未抛出 ValueError")
        assert states and states[-1][0] is False

    def reject_invalid_options_and_serialize_values() -> None:
        for indent in (0, -1, True, "2"):
            try:
                JsonEditor(indent=indent)
            except (TypeError, ValueError):
                pass
            else:
                raise AssertionError(f"非法 indent 未被拒绝: {indent!r}")
        editor = JsonEditor()
        try:
            editor.set_json({"bad": {1, 2}})
        except ValueError:
            pass
        else:
            raise AssertionError("不可序列化值未被拒绝")

    def readonly_delegates_to_code_editor() -> None:
        editor = JsonEditor({"ok": True})
        editor.set_readonly(True)
        assert editor.editor()._text.isReadOnly()

    check("JSON 格式化和宿主值读取", format_and_read_value)
    check("非法 JSON 保留文本并发出诊断", invalid_text_reports_without_erasing)
    check("JSON 选项和不可序列化值校验", reject_invalid_options_and_serialize_values)
    check("只读状态委托给 CodeEditor", readonly_delegates_to_code_editor)
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
