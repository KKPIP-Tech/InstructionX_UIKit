# -*- coding: utf-8 -*-
"""Demo 代码、差异、JSON 和 Markdown 编辑器入口回归。"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demo.main_window import MainWindow
from demo.pages import USAGE
from demo.pages.code_editor import (
    DiffDemoPage, JsonEditorDemoPage, MarkdownEditorDemoPage, create_page,
)
from InstructionX_UIKit.code_editor import CodeEditor
from InstructionX_UIKit.theme import ThemeManager


def check_editor_pages(app):
    window = MainWindow()
    window.show()
    try:
        for key, cls, name in (
            ("json_editor", JsonEditorDemoPage, "JsonEditor"),
            ("markdown_editor", MarkdownEditorDemoPage, "MarkdownEditor"),
            ("diff_editor", DiffDemoPage, "DiffEditor"),
        ):
            assert name in USAGE[key]
            window.navigate(key)
            app.processEvents()
            assert "code_editor" not in window._page_cache
            page = window._page_cache[key]
            example = page.findChild(cls)
            assert example.isVisible()
            if key == "json_editor":
                assert len(page.findChildren(CodeEditor)) == 1
                example.editor.set_text('{"标签":3}')
                example.indent.setCurrentIndex(1)
                example.format_button.click()
                assert '    "标签": 3' in example.editor.text()
                example.editor.set_text('{"标签":')
                example.format_button.click()
                assert "无效" in example.status.text() and example.editor.text() == '{"标签":'
                example.reset_button.click()
                assert example.editor.indent == 2 and example.editor.validate()
                example.editor.set_text('{"独立":true}')
            elif key == "markdown_editor":
                assert len(page.findChildren(CodeEditor)) == 1
                example.mode.setCurrentText("源码")
                example.editor.source_editor().set_text("# 标题\n正文")
                assert "2 行" in example.status.text()
                example.mode.setCurrentText("预览")
                assert example.editor.preview().markdown() == "# 标题\n正文"
                example.reset.click()
                assert "UIKit" in example.editor.markdown()
            else:
                original = example.new_edit.toPlainText()
                assert example.btn_large.isVisible() and not example.diff.is_loading()
                example.new_edit.setPlainText("未应用草稿")
                example.btn_large.click()
                assert example.diff.is_loading() and example.btn_large.text() == "取消对比"
                example.btn_large.click()
                assert not example.diff.is_loading() and not example.diff.revert_enabled()
                example.btn_large.click()
                example.new_edit.setPlainText("新草稿")
                assert not example.diff.is_loading()
                example.btn_large.click()
                window.navigate("json_editor")
                app.processEvents()
                assert not example.diff._loader._timer.isActive() and example.diff.is_loading()
                window.navigate(key)
                deadline = time.monotonic() + 15
                while example.diff.is_loading() and time.monotonic() < deadline:
                    QTest.qWait(5)
                assert not example.diff.is_loading() and example.diff.hunk_count() == 22
                assert example.diff.old_text().count("\n") == example.diff.new_text().count("\n") == 19999
                assert example.btn_large.text() == "返回输入对比" and example._inputs.isHidden()
                assert example.diff.revert_hunk(1) and "21 处" in example.stats_label.text()
                assert example.new_edit.toPlainText() == "新草稿"
                example.btn_large.click()
                assert example.diff.new_text() == "新草稿" and example.new_edit.isVisible()
                example.btn_reset.click()
                assert example.diff.new_text() == original
                total = example.diff.hunk_count()
                assert total > 1 and example.diff.revert_hunk(0)
                assert example.stats_label.text() == f"共 {total-1} 处差异块，当前 1/{total-1}"
                assert example.new_edit.toPlainText() == example.diff.new_text() != original
                example.btn_update.click()
                assert example.diff.hunk_count() == total - 1
                example.new_edit.undo()
                assert example.new_edit.toPlainText() == original
                assert not example.diff.revert_enabled() and "请更新" in example.stats_label.text()
                example.diff.next_hunk()
                assert "请更新" in example.stats_label.text()
                assert example.diff.revert_hunk(0)
                assert example.new_edit.toPlainText() == original
                example.btn_update.click()
                assert example.diff.revert_enabled() and example.diff.hunk_count() == total
                example.old_edit.setPlainText("")
                example.new_edit.setPlainText("草稿")
                assert not example.diff.revert_enabled()
                example.btn_update.click()
                assert example.diff.revert_hunk(0)
                assert example.new_edit.toPlainText() == "" and example.stats_label.text() == "共 0 处差异块"
                example.btn_reset.click()
                example.new_edit.setPlainText(example.old_edit.toPlainText())
                example.btn_update.click()
                assert example.diff.hunk_count() == 0
                example.btn_reset.click()
                assert example.diff.hunk_count() > 0
        window.navigate("code_editor")
        app.processEvents()
        assert "独立" not in window._page_cache["code_editor"].json_demo.editor.text()
        window.navigate("json_editor")
        assert window._page_cache["json_editor"].findChild(JsonEditorDemoPage).editor.json_value() == {"独立": True}
        print("[通过] 独立加载三类编辑器、保留错误输入和跨页面状态隔离")
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    check_editor_pages(app)
    page = create_page()
    page.resize(1000, 800)
    page.show()
    app.processEvents()
    assert page.tabs.count() == 4
    editor = page.editor_demo.editor
    before = editor.text()
    page.editor_demo.btn_cursors.click()
    assert len(editor.multi_selections()) == 3
    QTest.keyClicks(editor.text_area(), "xyz")
    lines = before.split("\n")
    assert editor.text() == "\n".join([s + "xyz" for s in lines[:3]] + lines[3:])
    print("[通过] 代码编辑器多光标示例只在前三行末尾插入")
    assert page.tabs.tabText(3) == "Markdown 编辑器"
    assert page.markdown_demo.editor.markdown()
    page.markdown_demo.mode.setCurrentText("预览")
    app.processEvents()
    assert page.markdown_demo.editor.mode() == "preview"
    page.close()
    print("[通过] Demo Markdown 编辑器入口和模式切换")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
