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
from InstructionX_UIKit.code_editor import DiffEditor


from InstructionX_UIKit.code_editor import CodeEditor, completion_provider_for, JsonEditor, MarkdownEditor


def check_diff():
    view = DiffEditor()
    middle = "\n".join(str(n) for n in range(20))
    view.set_documents("a\n" + middle + "\nb", "c\n" + middle + "\nd")
    view.set_view_mode("inline")
    view.next_hunk()
    state = view.current_hunk(), view.old_text(), view.new_text(), view._document_versions()
    assert state[0] > 0
    events = []
    view._seg.currentChanged.connect(events.append)
    set_language("en", root=view)
    assert view._title_left.text() == "Original" and view._title_right.text() == "Modified"
    assert view._seg.current_text() == "Inline" and view.view_mode() == "inline"
    assert not events and state == (view.current_hunk(), view.old_text(), view.new_text(), view._document_versions())
    view.set_documents("a", "b", old_title="原始", new_title="")
    set_translations({"diff.old": "Before", "diff.new": "After"}, root=view)
    assert view._title_left.text() == "原始" and view._title_right.text() == ""
    delete(view)
    print("[通过] 差异视图语言切换不重建文档，不改变当前差异位置")


def main():
    check_diff()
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
