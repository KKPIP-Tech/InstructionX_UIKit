# -*- coding: utf-8 -*-
"""CodeEditor 与 DiffEditor 的真实编辑、IME、面板和生命周期回归。"""

import os
import sys
import time
import traceback
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QInputMethodEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.code_editor import (
    CodeEditor,
    DiffEditor,
    language_for_file,
)
from InstructionX_UIKit.theme import ThemeManager

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
_FAILURES = []


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def pump(ms):
    deadline = time.monotonic() + ms / 1000
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.003)


def make_editor(text=""):
    editor = CodeEditor()
    editor.resize(720, 420)
    editor.set_text(text)
    cursor = editor.text_area().textCursor()
    cursor.setPosition(len(text))
    editor.text_area().setTextCursor(cursor)
    editor.show()
    editor.setFocus()
    pump(20)
    return editor


def close_editor(editor):
    editor.close()
    editor.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@check("SQL 语言注册、扩展名识别与语法高亮")
def _():
    editor = make_editor(
        "SELECT count(*) FROM users WHERE id = 42; -- note\n"
        "/* block */\nname = 'x'"
    )
    editor.set_language("sql")
    engine = editor.highlight_engine()
    assert engine is not None
    assert language_for_file("query.SQL") == "sql"
    assert any(rule.scope == "keyword" for rule in engine.rules)
    assert any(rule.scope == "string" for rule in engine.rules)
    app.processEvents()
    first_block = editor.text_area().document().firstBlock()
    formats = first_block.layout().formats()
    assert formats, "SQL 文档没有生成语法格式"
    assert any(item.format.foreground().color().name() == "#6b4fa0"
               for item in formats), formats
    editor.close()
    close_editor(editor)


@check("Log 语言扩展名识别与日志高亮")
def _():
    editor = make_editor(
        '2026-12-10T12:30:00Z ERROR request_id=42 '
        'url="https://example.com"\n'
        "WARN retry=2"
    )
    editor.set_language("log")
    assert editor.highlight_engine() is not None
    assert language_for_file("server.LOG") == "log"
    app.processEvents()
    formats = editor.text_area().document().firstBlock().layout().formats()
    assert len(formats) >= 4, formats
    editor.close()
    close_editor(editor)


@check("折叠范围按实际文本块计算，保留内层空行并排除尾部空行")
def _():
    editor = CodeEditor()
    try:
        editor.set_tab_size(4)
        editor.set_text("甲\u2028行内\n\t子\n    \t孙\n \n  另\n\n乙\n  子\n")
        assert editor._line_indents() == [0, 4, 8, None, 2, None, 0, 2, None]
        assert list(editor.fold_points().items()) == [(1, 5), (2, 3), (7, 8)]
        editor.fold_all()
        doc = editor.text_area().document()
        assert not doc.findBlockByNumber(2).isVisible()
        editor.set_text("甲\n  子\n乙\n  子\n尾")
        assert editor.fold_points() == {1: 2, 3: 4}
        assert not editor.folded_lines()
        assert all(doc.findBlockByNumber(i).isVisible() for i in range(doc.blockCount()))
        editor.fold(1)
        block = doc.findBlockByNumber(1)
        cursor = editor.text_area().textCursor()
        cursor.setPosition(block.position())
        cursor.deleteChar()
        cursor.deleteChar()
        editor._recompute_folds()
        assert editor.fold_points() == {3: 4} and not editor.folded_lines()
        assert doc.findBlockByNumber(1).isVisible()
        editor.set_text("\n".join(" " * i + "文" for i in range(300)))
        assert list(editor.fold_points().items()) == [(i, 300) for i in range(1, 300)]
    finally:
        close_editor(editor)


@check("纯文本差异回滚只检查变更行，特殊段落或新增缩进与括号时重建结构")
def _():
    diff = DiffEditor()
    try:
        old = [f"字段{i}" for i in range(5000)]
        new = ["起始", *old[:800], "新增", *old[800:3300], *old[3302:-1], "末"]
        with patch.object(CodeEditor, "_recompute_folds", side_effect=AssertionError("额外全文扫描")):
            diff.set_documents("\n".join(old), "\n".join(new))
            for i in (2, 0, 1, 0):
                assert diff.revert_hunk(i)
                for editor in (*diff.side_editors(), diff.inline_editor()):
                    assert not editor.fold_points() and not editor._fold_timer.isActive()
                    assert editor._bracket_start_depths() == [0] * editor.text_area().blockCount()
        diff.set_documents("首\n  层(\n尾", "首\n内容\n尾")
        right = diff.side_editors()[1]
        assert right._unindented_plain_text
        assert diff.revert_hunk(0)
        assert right.fold_points() == {1: 2}
        assert right._bracket_start_depths() == [0, 0, 1]
        for sep in ("\r", "\r\n", "\u2029", "\ufdd0", "\ufdd1"):
            right.set_text("主" + sep + "\u00a0子")
            assert right.fold_points() == {1: 2}
            assert not right._unindented_plain_text
        right.set_text("普通\n行")
        assert right._unindented_plain_text
        right.text_area().textCursor().insertText("起始(\n  ")
        assert not right._unindented_plain_text
        right._recompute_folds()
        assert right.fold_points() == {1: 2} and right._bracket_start_depths() == [0, 1, 1]
    finally:
        close_editor(diff)


@check("无缩进文档跳过逐行扫描，编辑产生缩进后恢复折叠与括号深度")
def _():
    editor = CodeEditor()
    try:
        with patch.object(editor, "_line_indents", wraps=editor._line_indents) as scan:
            editor.set_text("甲(\r\n乙\u2028  软换行\u2029丙)\n" + "正文\n" * 5000)
            assert not editor.fold_points() and not scan.called
            assert editor._bracket_start_depths()[:4] == [0, 1, 1, 0]
            cursor = editor.text_area().textCursor()
            cursor.setPosition(editor.text_area().document().findBlockByNumber(1).position())
            cursor.insertText("\u00a0\t[")
            editor._recompute_folds()
            assert scan.call_count == 1 and editor.fold_points() == {1: 2}
            assert editor._bracket_start_depths()[:4] == [0, 1, 2, 1]
            editor.fold(1)
            editor.set_text("无缩进\n尾")
            assert not editor.fold_points() and not editor.folded_lines()
            assert editor.text_area().document().lastBlock().isVisible()
    finally:
        close_editor(editor)


@check("只读编辑和差异回滚不扫描补全词，恢复编辑后按新文档生成")
def _():
    editor, diff = CodeEditor(), DiffEditor()
    try:
        editor.set_text("old_name")
        assert editor._completion_symbols_timer.isActive()
        editor.set_readonly(True)
        assert not editor._completion_symbols_timer.isActive()
        editor.set_text("current_name")
        diff.set_documents("旧\n行", "新\n行")
        assert diff.revert_hunk(0)
        for ed in (editor, *diff.side_editors(), diff.inline_editor()):
            assert not ed._completion_symbols_timer.isActive()
            assert ed._completion_symbols_cache is None
        editor.set_readonly(False)
        assert editor._document_completion_symbols() == ["current_name"]
        editor.set_text("fresh_name")
        assert editor._completion_symbols_timer.isActive()
        pump(210)
        assert editor._completion_symbols_cache == ["fresh_name"]
    finally:
        close_editor(editor)
        close_editor(diff)


@check("文本、光标、只读、诊断与折叠")
def _():
    editor = make_editor("def foo():\n    return 1\n" * 30)
    editor.goto_line(42)
    assert editor.cursor_position() == (42, 1), editor.cursor_position()
    editor.set_diagnostics([{"line": 42, "severity": "error", "message": "示例"}])
    assert editor.diagnostics()[0]["line"] == 42
    assert 42 in editor.diagnostic_lines()
    editor.toggle_breakpoint(42)
    assert 42 in editor.breakpoints()
    editor.toggle_breakpoint(42)
    assert 42 not in editor.breakpoints()
    editor.fold_all()
    assert editor.folded_lines()
    editor.unfold_all()
    assert not editor.folded_lines()
    editor.set_readonly(True)
    before = editor.text()
    QTest.keyClicks(editor.text_area(), "x")
    assert editor.text() == before
    editor.set_readonly(False)
    editor.close()
    close_editor(editor)


@check("Ctrl+D 多选与批量编辑")
def _():
    editor = make_editor("foo\nfoo\nfoo")
    for _index in range(3):
        QTest.keyClick(editor.text_area(), Qt.Key_D, Qt.ControlModifier)
    selections = editor.multi_selections()
    assert len(selections) == 3, selections
    QTest.keyClicks(editor.text_area(), "X")
    assert editor.text() == "X\nX\nX", editor.text()
    editor.close()
    close_editor(editor)


@check("同文多选支持连续输入、退格、换行、粘贴和每批一次撤销")
def _():
    editor = make_editor("foo\nfoo\nfoo")
    try:
        area = editor.text_area()
        for _index in range(3):
            QTest.keyClick(area, Qt.Key_D, Qt.ControlModifier)
        QTest.keyClicks(area, "Box")
        assert editor.text() == "Box\nBox\nBox"
        QTest.keyClick(area, Qt.Key_Backspace)
        assert editor.text() == "Bo\nBo\nBo"
        QTest.keyClick(area, Qt.Key_Return)
        assert editor.text() == "Bo\n\nBo\n\nBo\n"
        app.clipboard().setText("一二")
        QTest.keyClick(area, Qt.Key_V, Qt.ControlModifier)
        assert editor.text() == "Bo\n一二\nBo\n一二\nBo\n一二"
        QTest.keyClick(area, Qt.Key_Z, Qt.ControlModifier)
        assert not editor.multi_selections()
        assert editor.text() == "Bo\n\nBo\n\nBo\n"
        area.undo()
        assert editor.text() == "Bo\nBo\nBo"
    finally:
        close_editor(editor)


@check("多选时中文预编辑不提前改文档，提交后按 Qt 字符边界批量删除")
def _():
    editor = make_editor()
    try:
        area = editor.text_area()
        rare = "\U00020000"
        source = "\n".join([rare + "foo"] * 3)
        editor.set_text(source)
        cursor = area.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(5, QTextCursor.KeepAnchor)
        area.setTextCursor(cursor)
        for _index in range(4):
            editor.select_next_occurrence()
        expected = [(2, 5), (8, 11), (14, 17)]
        assert editor.multi_selections() == expected
        app.sendEvent(area, QInputMethodEvent("ni", []))
        assert editor.text() == source and editor.multi_selections() == expected
        event = QInputMethodEvent()
        event.setCommitString("你好")
        app.sendEvent(area, event)
        assert editor.text() == "\n".join([rare + "你好"] * 3)
        for _index in range(3):
            QTest.keyClick(area, Qt.Key_Backspace)
        assert editor.text() == "\n\n"
        QTest.keyClick(area, Qt.Key_Backspace)
        assert editor.text() == "" and not editor.multi_selections()
    finally:
        close_editor(editor)


@check("任意位置光标的增减、连续输入、主题、选区清理与只读约束")
def _():
    editor = make_editor("a\nxy\nz")
    try:
        area = editor.text_area()
        editor.set_cursors([1])

        def click(pos, modifier=Qt.AltModifier):
            cursor = area.textCursor()
            cursor.setPosition(pos)
            QTest.mouseClick(area.viewport(), Qt.LeftButton, modifier, area.cursorRect(cursor).center())
            app.processEvents()

        click(4)
        click(6)
        click(4)
        click(4)
        assert editor.multi_selections() == [(1, 1), (6, 6), (4, 4)]
        for mode in ("dark", "light"):
            ThemeManager.instance().set_mode(mode)
            app.processEvents()
            assert len(editor.multi_selections()) == 3
            cursor = area.textCursor()
            cursor.setPosition(1)
            rect = area.cursorRect(cursor)
            image = area.viewport().grab().toImage()
            point = rect.center() * image.devicePixelRatio()
            assert image.pixelColor(point).name().lower() == ThemeManager.instance().tokens[
                "color.focus"
            ].lower()
        QTest.keyClicks(area, "ABC")
        assert editor.text() == "aABC\nxyABC\nzABC"
        assert area.textCursor().position() == 10
        QTest.keyClick(area, Qt.Key_Escape)
        assert not editor.multi_selections()
        editor.set_cursors([1, 6])
        QTest.keyClick(area, Qt.Key_Delete)
        assert editor.text() == "aBC\nxABC\nzABC"
        click(2, Qt.NoModifier)
        assert not editor.multi_selections()
        editor.set_cursors([1, 6])
        editor.set_readonly(True)
        before = editor.text()
        QTest.keyClicks(area, "ignored")
        QTest.keyClick(area, Qt.Key_Backspace)
        assert editor.text() == before
        editor.set_readonly(False)
        editor.goto_line(1)
        assert not editor.multi_selections()
    finally:
        ThemeManager.instance().set_mode("light")
        close_editor(editor)


@check("空行与末尾允许插入，非法位置拒绝整批修改，换文档清空附加光标")
def _():
    editor = make_editor()
    try:
        editor.set_text("\U00020000甲\n\nz\n")
        editor.set_cursors([3, 4, 3, 6, 7])
        expected = [(4, 4), (3, 3), (6, 6), (7, 7)]
        assert editor.multi_selections() == expected
        for invalid in ([0, 1], [-1], [8], [0, "3"]):
            try:
                editor.set_cursors(invalid)
            except (TypeError, ValueError):
                pass
            else:
                raise AssertionError("错误位置未被拒绝")
            assert editor.multi_selections() == expected
        editor.set_text("a" * 4100)
        assert not editor.multi_selections()
        try:
            editor.set_cursors(range(4097))
        except ValueError:
            pass
        else:
            raise AssertionError("光标容量未受限")
        editor.set_cursors([0, 2])
        editor.set_cursors([])
        assert not editor.multi_selections()
    finally:
        close_editor(editor)


@check("查找、计数、大小写与全部替换")
def _():
    editor = make_editor("alpha beta alpha\nAlpha alpha")
    editor.open_find_bar(replace=True)
    bar = editor.find_bar()
    bar.find_edit.setText("alpha")
    editor.find_update()
    assert editor.find_count()[1] == 4, editor.find_count()
    bar.case_btn.setChecked(True)
    editor.find_update()
    assert editor.find_count()[1] == 3, editor.find_count()
    editor.find_next()
    assert editor.find_count()[0] >= 0
    bar.replace_edit.setText("omega")
    editor.replace_all()
    assert editor.text() == "omega beta omega\nAlpha omega", editor.text()
    editor.close_find_bar()
    assert editor.find_count() == (-1, 0)
    editor.close()
    close_editor(editor)


@check("括号深度与实际文本块一致，软换行不分块且原地编辑会刷新缓存")
def _():
    editor = CodeEditor()
    try:
        editor.set_text("}\n{\u2028[𠀀\r\n(\u2029]}\n\n)\n")
        depths = editor._bracket_start_depths()
        assert depths == [0, 0, 2, 3, 1, 1, 0], depths
        assert len(depths) == editor.text_area().document().blockCount()
        assert editor._bracket_start_depths() is depths
        cursor = editor.text_area().textCursor()
        cursor.setPosition(2)
        cursor.deleteChar()
        assert editor._bracket_start_depths() == [0, 0, 1, 2, 0, 0, 0]
        editor.set_text("普通行\n" * 1000)
        assert editor._bracket_start_depths() == [0] * 1001
    finally:
        close_editor(editor)


@check("无括号的光标位置无需读取全文，首尾与扩展汉字旁不会残留匹配")
def _():
    editor = CodeEditor()
    try:
        editor.set_text("𠀀(文)尾\n" + "普通行\n" * 2000)
        area = editor.text_area()
        cursor = area.textCursor()
        for pos in (2, 3, 4, 5):
            cursor.setPosition(pos)
            area.setTextCursor(cursor)
            assert editor.region_manager()._bracket_ranges == [(2, 3), (4, 5)]
        reads = []
        original = editor.text
        editor.text = lambda: reads.append(True) or original()
        for pos in (6, 7, 8, 5000, area.document().characterCount() - 1, 0):
            cursor.setPosition(pos)
            area.setTextCursor(cursor)
            assert not editor.region_manager()._bracket_ranges
        assert not reads
    finally:
        close_editor(editor)


@check("扩展汉字查找替换与括号区间遵循 Qt 偏移，防止只读写入")
def _():
    rare = "\U00020000"
    text = f"{rare}甲\n{rare}乙\n甲"
    editor = make_editor()
    try:
        editor.set_text(text)
        editor.goto_line(3, 2)
        editor.open_find_bar(replace=True)
        bar = editor.find_bar()
        bar.find_edit.setText("甲")
        bar.replace_edit.setText("改")
        assert editor._search_matches == [(2, 3), (8, 9)]
        assert editor.search_match_lines() == [1, 3]
        editor.replace_all()
        assert editor.text() == text.replace("甲", "改")
        area = editor.text_area()
        area.undo()
        assert editor.text() == text
        editor.set_text(f"{rare}(甲)abc")
        editor.goto_line(1, 4)
        assert editor._regions._bracket_ranges == [(2, 3), (4, 5)]
        editor.goto_line(1, 9)
        assert editor._current_prefix() == ("abc", 5)
        editor.set_text("原文")
        bar.find_edit.setText("原文")
        editor.set_readonly(True)
        assert not bar.replace_btn.isEnabled() and not bar.replace_all_btn.isEnabled()
        editor.replace_current()
        editor.replace_all()
        editor._apply_completion("改写")
        QTest.keyClick(area, Qt.Key_Tab)
        assert editor.text() == "原文"
        editor.set_readonly(False)
        assert bar.replace_btn.isEnabled() and bar.replace_all_btn.isEnabled()
        area.insertPlainText("前缀")
        editor.replace_all()
        assert editor.text() == "前缀改"
    finally:
        close_editor(editor)


@check("补全、悬停与快捷键配置")
def _():
    editor = make_editor("pri")
    editor.set_language("python")
    editor.set_completion_provider(
        lambda prefix, line, col, language: [
            {"label": "print", "kind": "function", "detail": "内置", "insert": "print("}
        ])
    editor._trigger_completion()
    popup = editor.completion_popup()
    assert popup.count() >= 1
    editor._apply_completion(popup.current_insert_text())
    assert editor.text() == "print(", editor.text()
    editor.set_hover_provider(lambda line, col: f"<b>{line}:{col}</b>")
    editor._show_hover_at(QPoint(0, 0))
    bubble = editor.hover_bubble()
    assert bubble.isVisible()
    assert bubble._label.text() == "<b>1:1</b>", bubble._label.text()
    editor.set_shortcut("trigger_completion", "Ctrl+J")
    assert editor.shortcut("trigger_completion") == "Ctrl+J"
    editor.set_shortcuts_enabled(False)
    assert not editor.shortcuts_enabled()
    editor.close()
    close_editor(editor)


@check("IME 提交与主题切换")
def _():
    editor = make_editor("")
    event = QInputMethodEvent()
    event.setCommitString("中文输入")
    QApplication.sendEvent(editor.text_area(), event)
    assert "中文输入" in editor.text(), editor.text()
    editor.set_language("python")
    assert editor.highlight_engine() is not None
    ThemeManager.instance().set_mode("dark")
    ThemeManager.instance().set_mode("light")
    pump(20)
    editor.close()
    close_editor(editor)


@check("Diff 模式、滚动、字符差异与 hunk 回退")
def _():
    diff = DiffEditor()
    diff.resize(900, 520)
    diff.set_documents("a\nb\nc\n", "a\nB\nc\n")
    assert diff.old_text() == "a\nb\nc\n"
    assert diff.new_text() == "a\nB\nc\n"
    assert diff.hunk_count() >= 1
    diff.set_view_mode("inline")
    assert diff.inline_editor() is not None
    diff.set_char_diff_enabled(True)
    diff.set_view_mode("side-by-side")
    assert len(diff.side_editors()) == 2
    diff.next_hunk()
    diff.prev_hunk()
    diff.set_revert_enabled(True)
    assert diff.revert_hunk(0)
    assert diff.new_text() == diff.old_text()
    diff.set_auto_breakpoint(480)
    diff.resize(460, 520)
    pump(30)
    diff.close()
    close_editor(diff)


@check("IME 预编辑、输入查询与提交")
def _():
    editor = make_editor("abc")
    preedit = QInputMethodEvent("zhong", [])
    QApplication.sendEvent(editor.text_area(), preedit)
    assert editor.text() == "abc", editor.text()
    rect = editor.text_area().inputMethodQuery(Qt.ImCursorRectangle)
    assert rect.isValid(), rect
    commit = QInputMethodEvent()
    commit.setCommitString("中文")
    QApplication.sendEvent(editor.text_area(), commit)
    assert editor.text() == "abc中文", editor.text()
    editor.close()
    close_editor(editor)


@check("键盘编辑、补全选择与查找栏焦点")
def _():
    editor = make_editor("  pri")
    editor.set_tab_size(2)
    QTest.keyClick(editor.text_area(), Qt.Key_Tab)
    assert editor.text() == "  pri  ", editor.text()
    QTest.keyClick(editor.text_area(), Qt.Key_Backtab, Qt.ShiftModifier)
    assert editor.text() == "pri  ", editor.text()
    QTest.keyClick(editor.text_area(), Qt.Key_Home)
    assert editor.cursor_position() == (1, 1), editor.cursor_position()
    QTest.keyClick(editor.text_area(), Qt.Key_End)
    assert editor.cursor_position() == (1, 6), editor.cursor_position()
    editor.set_text("pri")
    cursor = editor.text_area().textCursor()
    cursor.setPosition(3)
    editor.text_area().setTextCursor(cursor)
    editor.set_completion_provider(lambda prefix, line, col, language: [
        {"label": "print", "insert": "print("},
        {"label": "priority", "insert": "priority"},
    ])
    editor._trigger_completion()
    QTest.keyClick(editor.text_area(), Qt.Key_Down)
    QTest.keyClick(editor.text_area(), Qt.Key_Return)
    assert editor.text() == "priority", editor.text()
    assert editor.completion_popup().isHidden()
    editor.open_find_bar()
    assert QApplication.focusWidget() is editor.find_bar().find_edit
    QTest.keyClick(editor.find_bar().find_edit, Qt.Key_Escape)
    assert editor.find_bar().isHidden()
    assert QApplication.focusWidget() is editor.text_area()
    QTest.keyClicks(editor.text_area(), "X")
    assert editor.text() == "priorityX", editor.text()
    QTest.keyClick(editor.text_area(), Qt.Key_Z, Qt.ControlModifier)
    assert editor.text() == "pri", editor.text()
    QTest.keyClick(editor.text_area(), Qt.Key_Y, Qt.ControlModifier)
    assert editor.text() == "priorityX", editor.text()
    QTest.keyClick(editor.text_area(), Qt.Key_Home)
    QTest.keyClick(editor.text_area(), Qt.Key_Right, Qt.ShiftModifier)
    QTest.keyClick(editor.text_area(), Qt.Key_Backspace)
    assert editor.text() == "riorityX", editor.text()
    editor.close()
    close_editor(editor)


@check("Diff 超长重复前后缀仍准确定位字符区间和相似度")
def _():
    from InstructionX_UIKit.code_editor.diff_editor import (
        _char_segments, _line_matcher, _line_ratio,
    )
    prefix = "𠀀" * 10000
    suffix = "末" * 10000
    left, right = prefix + "原" + suffix, prefix + "新" + suffix
    start, end, matcher = _line_matcher(left, right)
    assert (start, end, matcher.a, matcher.b) == (10000, 10000, "原", "新")
    assert _line_ratio(left, right) == 20000 / 20001
    assert _line_ratio(left, left) == _line_ratio("", "") == 1.0
    assert _char_segments(left, right) == ([(20000, 20001)], [(20000, 20001)])
    assert _char_segments(left, prefix + suffix) == ([(20000, 20001)], [])
    assert _char_segments(left, left + "𠀁") == ([], [(30001, 30003)])
    assert _char_segments(left, left) == ([], [])


@check("Diff 长行始终选最早的等长匹配，区间、相似度与标准库一致")
def _():
    import difflib
    import itertools
    import random
    from InstructionX_UIKit.code_editor.diff_editor import _LongLineMatcher

    # 小规模穷举能查出旧侧和新侧同长但起点优先级相反的情况。
    texts = ["".join(p) for n in range(7) for p in itertools.product("甲乙", repeat=n)]
    for a, b in itertools.product(texts, repeat=2):
        ref = difflib.SequenceMatcher(None, a, b, autojunk=False)
        got = _LongLineMatcher(a, b)
        assert got.get_matching_blocks() == ref.get_matching_blocks(), (a, b)
        assert got.get_opcodes() == ref.get_opcodes()
        assert got.ratio() == ref.ratio()

    rng = random.Random(196)
    got = _LongLineMatcher("", "")
    for _case in range(150):
        a, b = ("".join(rng.choices("ab甲乙𠀀", k=rng.randrange(130))) for _i in range(2))
        ref = difflib.SequenceMatcher(None, a, b, autojunk=False)
        got.set_seqs(a, b)
        assert got.get_opcodes() == ref.get_opcodes(), (a, b)
        for _i in range(4):
            bounds = (sorted(rng.choices(range(len(a) + 1), k=2))
                      + sorted(rng.choices(range(len(b) + 1), k=2)))
            assert got.find_longest_match(*bounds) == ref.find_longest_match(*bounds)


@check("Diff 超长重复正文、错位、密集替换与两种视图的 UTF-16 区间")
def _():
    from InstructionX_UIKit.code_editor.diff_editor import (
        _char_segments, _line_matcher, _line_ratio, _LongLineMatcher,
    )
    common = "𠀀甲" * 2048
    a, b = "左旧" + common + "右", "右" + common + "左新"
    assert isinstance(_line_matcher(a, b)[2], _LongLineMatcher)
    assert _line_ratio(a, b) == 4096 / 4099
    old = [(0, 2), (6146, 6147)]
    new = [(0, 1), (6145, 6147)]
    assert _char_segments(a, b) == (old, new)
    dense = [(i, i + 1) for i in range(3, 4096, 4)]
    assert _char_segments("甲乙丙丁" * 1024, "甲乙丙戊" * 1024) == (dense, dense)
    diff = DiffEditor()
    try:
        diff.set_documents(a, b)
        left, right = diff.side_editors()
        inline = diff.inline_editor()
        removed = [(x, y, "delete") for x, y in old]
        added = [(x, y, "insert") for x, y in new]
        assert diff._char_ranges[left] == {0: removed}
        assert diff._char_ranges[right] == {0: added}
        assert diff._char_ranges[inline] == {0: removed, 1: added}
        diff.set_view_mode("inline")
        assert diff.revert_hunk(0) and diff.new_text() == a
        assert all(not diff._char_ranges[ed] for ed in (left, right, inline))
    finally:
        close_editor(diff)


@check("Diff 大文件的相邻锚点合并后保留整行插入、删除及首尾替换")
def _():
    from InstructionX_UIKit.code_editor.diff_editor import diff_opcodes

    old = [f"字段{i}" for i in range(1600)]
    new = ["首行", *old[1:430], "增补", *old[430:950], *old[951:1599], "尾行"]
    assert diff_opcodes(old, new) == [
        ("replace", 0, 1, 0, 1),
        ("equal", 1, 430, 1, 430),
        ("insert", 430, 430, 430, 431),
        ("equal", 430, 950, 431, 951),
        ("delete", 950, 951, 951, 951),
        ("equal", 951, 1599, 951, 1599),
        ("replace", 1599, 1600, 1599, 1600),
    ]


@check("Diff 大文件的重复行不作锚点，乱序块按最长有序序列定位")
def _():
    from InstructionX_UIKit.code_editor.diff_editor import (
        _lis_pairs, _unique_positions, diff_opcodes,
    )

    assert _unique_positions(["甲", "乙", "乙", "甲", "乙", "丙", "丙"], 1, 6) == {
        "乙": -1, "甲": 3, "丙": 5}
    anchors = [(0, 0), (2, 1), (3, 5)]
    assert _lis_pairs([]) == []
    assert _lis_pairs(anchors) is anchors
    assert _lis_pairs([(0, 2), (1, 1), (2, 3), (3, 4)]) == [(1, 1), (2, 3), (3, 4)]
    old = [f"字段{i}" for i in range(900)]
    new = ["首", *old[1:100], *old[102:151], *old[100:102], *old[151:-1], "尾"]
    old[406] = new[406] = old[812] = new[812] = "重复"
    expected = [
        ("replace", 0, 1, 0, 1), ("equal", 1, 100, 1, 100),
        ("delete", 100, 102, 100, 100), ("equal", 102, 151, 100, 149),
        ("insert", 151, 151, 149, 151), ("equal", 151, 899, 151, 899),
        ("replace", 899, 900, 899, 900)]
    assert diff_opcodes(old, new) == expected
    assert diff_opcodes(tuple(old), iter(new)) == expected


@check("Diff 匹配和字符配对可以分批运行，中途丢弃不会改写原文")
def _():
    from InstructionX_UIKit.code_editor import diff_editor as de

    old = [f"字段{i}" for i in range(36000)]
    new = ["新首", *old[1:300], *old[330:420], *old[300:330], *old[420:-1], "新末"]
    expected = de.diff_opcodes(old, new)
    task = de._opcode_steps(old, new)
    next(task)
    task.close()
    task = de._opcode_steps(old, new)
    next(task)
    next(task)
    assert de._finish_steps(task) == expected
    assert old[300] == "字段300" and new[300] == "字段330"
    pairs = de._align_replace_rows(old[:24], new[:24])
    task = de._align_replace_rows(old[:24], new[:24], steps=True)
    next(task)
    assert de._finish_steps(task) == pairs


@check("Diff 一次配对生成两种视图，保留中间未改行、占位和双列行号")
def _():
    from InstructionX_UIKit.code_editor import diff_editor

    diff = DiffEditor()
    try:
        with patch.object(diff_editor, "_align_replace_rows",
                          wraps=diff_editor._align_replace_rows) as align, \
                patch.object(diff_editor, "_char_segments",
                             wraps=diff_editor._char_segments) as compare:
            diff.set_documents("头\n数值一\n短句二\n间隔\n同文三\n原四\n原五\n尾",
                               "头\n插入行\n数值一新\n短句二新\n间隔\n同文三改\n尾")
            diff.set_view_mode("inline")
            assert align.call_count == 2 and compare.call_count == 3
        assert diff.hunk_count() == 1
        assert diff.side_line_labels() == (
            [1, None, 2, 3, 4, 5, 6, 7, 8], [1, 2, 3, 4, 5, 6, None, None, 7])
        assert diff.inline_editor().text() == (
            "头\n插入行\n数值一\n数值一新\n短句二\n短句二新\n间隔\n同文三\n同文三改\n原四\n原五\n尾")
        assert diff.inline_dual_labels() == [
            ("1", "1", None), (None, "2+", "+"), ("2−", None, "−"), (None, "3+", "+"),
            ("3−", None, "−"), (None, "4+", "+"), ("4", "5", None), ("5−", None, "−"),
            (None, "6+", "+"), ("6−", None, "−"), ("7−", None, "−"), ("8", "7", None)]
        assert diff.revert_hunk(0)
        assert diff.inline_editor().text() == diff.old_text() == diff.new_text()
        assert not diff._char_ranges[diff.inline_editor()]
    finally:
        close_editor(diff)


def compare_diff_views(actual, expected):
    """用完整重建核对局部回滚结果，包括只读状态、导航和字符层。"""
    for name in ("old_text", "new_text", "hunk_count", "current_hunk", "side_line_kinds",
                 "inline_line_kinds", "inline_prefixes", "side_line_labels", "inline_line_labels",
                 "inline_dual_labels"):
        assert getattr(actual, name)() == getattr(expected, name)(), name
    assert actual._hunks == expected._hunks
    for name in ("_badge_left", "_badge_right", "_stats_label", "_hunk_label"):
        assert getattr(actual, name).text() == getattr(expected, name).text()
    for name in ("_ed_left", "_ed_right", "_ed_inline"):
        a, b = getattr(actual, name), getattr(expected, name)
        assert a.text() == b.text() and a.cursor_position() == b.cursor_position(), name
        assert actual._char_ranges[a] == expected._char_ranges[b]
        assert a.fold_points() == b.fold_points()
        assert a._bracket_start_depths() == b._bracket_start_depths()
        doc = a.text_area().document()
        assert a.text_area().isReadOnly() and doc.isUndoRedoEnabled()
        assert not doc.isModified() and not doc.isUndoAvailable()
        assert not a.diagnostics() and not a.breakpoints() and not a.folded_lines()
        for provider in ("line_label_provider", "line_marker_provider", "dual_line_label_provider"):
            left, right = getattr(a, provider)(), getattr(b, provider)()
            if right is not None:
                assert all(left(i) == right(i) for i in range(doc.blockCount() + 2))
        for layer in ("diff_bg", "diff_char"):
            def spans(editor):
                items = editor.region_manager()._custom.get(layer, ([],))[0]
                return [(it.cursor.selectionStart(), it.cursor.selectionEnd(),
                         it.format.background().color().rgba()) for it in items]
            assert spans(a) == spans(b), (name, layer)


@check("Diff 局部回滚的首尾、空行、增删、多行和内联视图逐项等同完整重建")
def _():
    diff, reference = DiffEditor(), DiffEditor()
    cases = [
        ("头\n尾", "增加\n头\n尾"), ("头\n尾", "头\n尾\n追加"),
        ("头\n尾\n", "头\n尾"), ("头\n尾", "头\n尾\n"), ("\n\n", "\n"),
        ("", "原\n文"), ("甲\n乙", ""), ("[甲𠀀]\n    子\n尾", "[乙]\n  子\n尾"),
        ("首\n中\n末\n新\n夹\n行\n行2\n行3\n行4\n行5\n尾\n",
         "首\n插入\n中\n末\n新\n行\n行2\n行3\n新行4\n行5\n新尾\n"),
    ]
    try:
        signals = []
        diff.hunk_reverted.connect(signals.append)
        for i, (old, new) in enumerate(cases):
            mode = "inline" if i % 2 else "side-by-side"
            diff.set_view_mode(mode)
            reference.set_view_mode(mode)
            diff.set_documents(old, new)
            with patch.object(diff, "_render_side", side_effect=AssertionError("多余的全文重建")):
                while diff.hunk_count():
                    hunk = diff._hunks[0]
                    lines = new.split("\n")
                    lines[hunk.new_start:hunk.new_end] = old.split("\n")[hunk.old_start:hunk.old_end]
                    new = "\n".join(lines)
                    reference.set_documents(old, new)
                    diff._ed_right.toggle_breakpoint(1)
                    diff._ed_right.set_line_label_provider(lambda _n: None)
                    diff._ed_right.set_diagnostics([{"line": 1, "message": "提示"}])
                    signals.clear()
                    assert diff.revert_hunk(0) and signals == [0]
                    compare_diff_views(diff, reference)
            assert new == old
    finally:
        close_editor(diff)
        close_editor(reference)


@check("Diff 仅对唯一且保持次序的共有行复用操作区间，连续回滚与完整对比一致")
def _():
    from InstructionX_UIKit.code_editor import diff_editor

    diff, full = DiffEditor(), DiffEditor()
    old = [f"行{i}" for i in range(1010)]
    new = ["首", *old[:14], "替换", old[15], "第二处", *old[17:800], *old[802:-1], "末"]
    try:
        diff.set_documents("\n".join(old), "\n".join(new))
        assert diff.hunk_count() == 4
        with patch.object(diff, "_alignment_is_stable", wraps=diff._alignment_is_stable) as stable:
            for index in (1, 1, 0, 0):
                hunk = diff._hunks[index]
                expected = diff._opcodes_after_revert(index)
                new[hunk.new_start:hunk.new_end] = old[hunk.old_start:hunk.old_end]
                assert expected == diff_editor.diff_opcodes(old, new)
                with patch.object(diff_editor, "diff_opcodes", side_effect=AssertionError("重复匹配")):
                    assert diff.revert_hunk(index)
                full.set_documents("\n".join(old), "\n".join(new))
                compare_diff_views(diff, full)
            assert stable.call_count == 1
        for changed in (["首", *old, "首"], [*old[5:], *old[:5]]):
            diff.set_documents("\n".join(old), "\n".join(changed))
            assert diff._opcodes_after_revert(0) is None
            with patch.object(diff_editor, "diff_opcodes", wraps=diff_editor.diff_opcodes) as match:
                assert diff.revert_hunk(0) and match.call_count == 1
            full.set_documents("\n".join(old), diff.new_text())
            compare_diff_views(diff, full)
    finally:
        close_editor(diff)
        close_editor(full)


@check("Diff 旧视图被改写、存在折叠或重复行重新配对时回退全文重建")
def _():
    diff, reference = DiffEditor(), DiffEditor()
    try:
        for reason in ("折叠", "外部编辑", "重复行", "段落符"):
            old, new, index = "头\n  子\n尾", "头\n  另\n尾", 0
            if reason == "重复行":
                old = "\n".join("丙甲丁乙丁甲乙丙丁乙")
                new, index = "\n".join("甲丁甲乙丁丁乙乙丙丁"), 2
            if reason == "段落符":
                old, new = "甲\u2029乙\n原", "甲\u2029乙\n新"
            diff.set_documents(old, new)
            if reason == "折叠":
                diff._ed_left.fold(1)
            if reason == "外部编辑":
                diff._ed_inline.set_text("相同块数\n不同内容\n尾\n末")
            with patch.object(diff, "_render_side", wraps=diff._render_side) as full:
                assert diff.revert_hunk(index) and full.call_count == 1, reason
            reference.set_documents(old, diff.new_text())
            compare_diff_views(diff, reference)
    finally:
        close_editor(diff)
        close_editor(reference)


@check("Diff 稀疏差异仅扫描变更块并按需格式化双列行号")
def _():
    diff = DiffEditor()
    try:
        old = [f"原文{i}" for i in range(8000)]
        new = ["头", *old[:20], "增加一", "增加二", *old[20:7654],
               *old[7656:7997], "末", old[7998], "末二"]
        with patch.object(DiffEditor, "_dual_label", wraps=DiffEditor._dual_label) as label:
            diff.set_documents("\n".join(old), "\n".join(new))
            assert label.call_count < 100
            provider = diff.inline_editor().dual_line_label_provider()
            assert provider(0) is None and provider(1) == (None, "1+", "+")
            assert provider(21) == ("20", "21", None)
            assert provider(24) == ("21", "24", None)
        dual = diff.inline_dual_labels()
        assert [provider(i + 1) for i in range(len(dual))] == dual
        assert provider(len(dual) + 1) is None
        for inline, tables in ((False, diff.side_line_kinds()), (True, [diff.inline_line_kinds()])):
            rows = [r for i in range(diff.hunk_count()) for r in diff._hunk_rows(i, inline)]
            assert len(rows) < 20 and rows == sorted(set(rows))
            for table in tables:
                assert all(i in rows for i, kind in enumerate(table) if kind != "equal")
        assert dual[-1] == (None, "8001+", "+")
    finally:
        close_editor(diff)


@check("Diff 并排与内联视图在扩展汉字前后精确标记变更")
def _():
    diff = DiffEditor()
    diff.set_documents("首\n甲𠀀原文𠀁末\n标题𠀀原文\n尾", "首\n甲𠀀新文𠀂末\n标题𠀀新文\n尾")
    left, right = diff.side_editors()

    def selected(editor, layer="diff_char"):
        selections = editor.region_manager()._custom.get(layer, ([],))[0]
        return [item.cursor.selectedText() for item in selections]

    assert selected(left) == ["原", "𠀁", "原"]
    assert selected(right) == ["新", "𠀂", "新"]
    assert selected(left, "diff_bg") == ["甲𠀀原文𠀁末\u2029标题𠀀原文"]
    assert selected(right, "diff_bg") == ["甲𠀀新文𠀂末\u2029标题𠀀新文"]
    diff.set_view_mode("inline")
    inline = diff.inline_editor()
    assert selected(inline) == ["原", "𠀁", "新", "𠀂", "原", "新"]
    diff.set_char_diff_enabled(False)
    assert not any(selected(ed) for ed in (left, right, inline))
    diff.set_char_diff_enabled(True)
    assert selected(inline) == ["原", "𠀁", "新", "𠀂", "原", "新"]
    assert diff.revert_hunk(0)
    assert not any(selected(ed) for ed in (left, right, inline))
    close_editor(diff)


@check("Diff 回滚按钮只计算视口附近的行，滚动后命中对应差异块")
def _():
    diff = DiffEditor()
    try:
        diff.resize(1080, 580)
        old = [f"行{i}原" for i in range(1200)]
        new = [f"行{i}新" if i % 4 == 1 else old[i] for i in range(len(old))]
        diff.set_documents("\n".join(old), "\n".join(new))
        diff.set_view_mode("side-by-side")
        diff.show()
        pump(20)
        slot = diff.revert_slot()
        area = diff.side_editors()[0].text_area()
        bar = area.verticalScrollBar()
        assert diff.hunk_count() == 300 and bar.maximum() > 0
        rect = slot._hunk_button_rect
        with patch.object(slot, "_hunk_button_rect", wraps=rect) as visited:
            for part in (0, 0.1, 0.63, 1):
                bar.setValue(round(part * bar.maximum()))
                app.processEvents()
                visited.reset_mock()
                slot.grab()
                expected = {i: r for i, h in enumerate(diff._hunks)
                            if (r := rect(h)) is not None}
                assert slot._btn_rects == expected and expected
                assert visited.call_count <= len(expected) + 2
        index = sorted(expected)[len(expected) // 2]
        target = diff._hunks[index].new_start
        QTest.mouseClick(slot, Qt.LeftButton, pos=expected[index].center())
        new[target] = old[target]
        assert diff.new_text() == "\n".join(new) and diff.hunk_count() == 299
    finally:
        close_editor(diff)


@check("Diff 自动断点、滚动同步、hunk 导航与只读")
def _():
    old = "".join(f"line {index}\n" for index in range(80))
    new_lines = old.splitlines()
    new_lines[40] = "changed"
    diff = DiffEditor()
    diff.resize(900, 520)
    diff.set_documents(old, "\n".join(new_lines) + "\n")
    diff.set_view_mode("side-by-side")
    diff.show()
    pump(30)
    left, right = diff.side_editors()
    left_bar = left.text_area().verticalScrollBar()
    right_bar = right.text_area().verticalScrollBar()
    left_bar.setValue(left_bar.maximum())
    pump(30)
    assert right_bar.value() == left_bar.value(), (left_bar.value(), right_bar.value())
    diff.next_hunk()
    assert diff.current_hunk() >= 0
    previous = diff.current_hunk()
    diff.prev_hunk()
    assert diff.current_hunk() == previous
    diff.set_auto_breakpoint(700)
    diff.set_view_mode("auto")
    diff.resize(600, 520)
    pump(30)
    assert diff.view_mode() == "inline", diff.view_mode()
    before = diff.new_text()
    QTest.keyClicks(diff.inline_editor().text_area(), "x")
    assert diff.new_text() == before
    diff.resize(900, 520)
    pump(30)
    assert diff.view_mode() == "side-by-side", diff.view_mode()
    diff.close()
    close_editor(diff)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
