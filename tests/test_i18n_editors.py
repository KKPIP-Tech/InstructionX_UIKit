# -*- coding: utf-8 -*-
"""界面翻译与编辑器编程语言、候选数据和光标独立。"""

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from InstructionX_UIKit import ThemeManager, set_language, set_translations, translate
from tests.perf.qt_window_check import checked_callbacks


from InstructionX_UIKit.code_editor import CodeEditor, completion_provider_for, JsonEditor, MarkdownEditor


def main():
    host = QWidget()
    editor = CodeEditor(parent=host)
    editor.set_language("python")
    source = "def hello():\n    return '原文'"
    editor.set_text(source)
    bar = editor.find_bar()
    bar.find_edit.setText("def")
    bar.replace_edit.setText("替换内容")
    bar.set_count(1, 1)
    popup = editor._ensure_completion()
    provider = completion_provider_for("python")
    items = provider("de", 1, 1, "python")
    items.append({"label": "user", "detail": "Python 关键字", "insert": "custom"})
    popup.set_items(items)
    popup._list.setCurrentRow(len(items) - 1)
    json = JsonEditor(parent=host)
    markdown = MarkdownEditor(parent=host)
    set_language("en_US", root=host)
    assert bar.find_edit.placeholderText() == "Find"
    assert bar.prev_btn.toolTip() == bar.prev_btn.accessibleName() == "Previous (Shift+Enter)"
    assert bar.pattern() == "def" and bar.replacement() == "替换内容"
    assert editor.language() == "python" and editor.text() == source
    assert popup._list.item(0).text() == "def    Python keyword"
    assert popup.current_insert_text() == "custom" and "Python 关键字" in popup._list.currentItem().text()
    assert json._editor.accessibleName() == "JSON editor"
    assert markdown._source.accessibleName() == "Markdown source editor"
    set_translations({"editor.matches": "{current} of {total}", "editor.case_button": "AB"}, root=editor)
    assert bar.count_label.text() == "1 of 1" and bar.case_btn.text() == "AB"
    set_language("en_US")
    assert provider("de", 1, 1, "python")[0]["detail"] == "Python keyword"
    set_language(None)
    delete(host)
    print("[通过] 查找、替换、语言服务、补全选中项、外部候选和复合编辑器")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        main()
