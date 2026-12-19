# -*- coding: utf-8 -*-
"""编辑器分批载入的内容、撤销、输入法、请求替换和生命周期检查。"""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QInputMethodEvent, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.code_editor import CodeEditor, _document_load
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
ThemeManager.instance().apply(APP)


def settle():
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    APP.processEvents()


def wait_for(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        APP.processEvents()
        QTest.qSleep(1)
    assert condition(), "等待文档状态超时"


def drain(editor):
    wait_for(lambda: not editor.is_loading())
    settle()


def wait_for_three_documents(diff):
    """显示完成后允许旧文档分轮释放，三栏之外不允许遗留文档。"""
    loader = diff._loader
    assert len(loader._retired) <= 3
    active = [ed.text_area().document() for ed in (*diff.side_editors(), diff.inline_editor())]
    extra = [doc for doc in diff.findChildren(QTextDocument) if doc not in active]
    wait_for(lambda: not loader._retired and not loader._release.isActive()
             and all(not isValid(doc) for doc in extra), 2)
    assert len(diff.findChildren(QTextDocument)) == 3


def host_widget(editor):
    host = QWidget()
    host.setAttribute(Qt.WA_ShowWithoutActivating)
    host.setWindowFlag(Qt.WindowTransparentForInput)
    host.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    QVBoxLayout(host).addWidget(editor)
    host.resize(960, 660)
    host.show()
    settle()
    return host


def dispose(host):
    host.close()
    host.deleteLater()
    settle()
    assert not isValid(host)


def check_contents():
    editor = CodeEditor()
    host = host_widget(editor)
    ref = CodeEditor()
    done, errors = [], []
    editor.load_finished.connect(lambda: done.append(editor.text()))
    editor.load_failed.connect(errors.append)
    try:
        editor.set_text("原文\n    子")
        for i, text in enumerate((
            "", "\n", "𠀀" * 100000 + "\n", "行" * 98303 + "\r\n\t子",
            "上\n  子(\n    文\u2028字\n  )\n空\n" * 2500,
            "上\r下\u2029子\r\n尾\n" * 1000, "首\n" + "\n" * 4100 + "末",
        )):
            editor.toggle_breakpoint(1)
            old = editor.text()
            editor.set_text_async(text)
            assert editor.is_loading() and editor.text() == old
            drain(editor)
            ref.set_text(text)
            assert not errors and len(done) == i + 1 and done[-1] == ref.text()
            assert editor.fold_points() == ref.fold_points()
            assert editor._bracket_start_depths() == ref._bracket_start_depths()
            assert not editor.breakpoints() and editor.cursor_position() == (1, 1)
            assert len(editor.findChildren(QTextDocument)) == 1
            area = editor.text_area()
            assert area.document().isUndoRedoEnabled() and not area.document().isUndoAvailable()
            assert not area.document().isModified()
            area.textCursor().insertText("修改")
            assert editor.text().startswith("修改")
            area.undo()
            assert editor.text() == ref.text()
        editor.set_text("同步")
        assert not editor.is_loading() and editor.text() == "同步"
        print("[通过] 分批与同步的字符、空行、跨批折叠、括号、撤销和光标一致")
    finally:
        dispose(host)
        dispose(ref)


def check_cancel_and_retry():
    editor = CodeEditor()
    host = host_widget(editor)
    ok, cancelled, failed = [], [], []
    editor.load_finished.connect(lambda: ok.append(editor.text()))
    editor.load_cancelled.connect(lambda: cancelled.append(1))
    editor.load_failed.connect(failed.append)
    try:
        editor.set_text("旧")
        editor.set_text_async("正在准备\n" * 30000)
        wait_for(lambda: len(editor.findChildren(QTextDocument)) == 2)
        editor.set_text_async("新")
        drain(editor)
        assert ok == ["新"] and len(cancelled) == 1 and not failed
        editor.set_text_async("第二次")
        try:
            editor.set_text_async(None)
        except TypeError:
            pass
        else:
            raise AssertionError("应拒绝非文本输入")
        assert editor.cancel_load() and not editor.cancel_load() and len(cancelled) == 2
        editor.set_text_async("三")
        editor.set_text("同步覆盖")
        assert not editor.is_loading() and len(cancelled) == 3
        editor.set_text_async("四")
        APP.sendEvent(editor.text_area(), QInputMethodEvent("拼音", []))
        assert not editor.is_loading()
        ime = QInputMethodEvent()
        ime.setCommitString("中文")
        APP.sendEvent(editor.text_area(), ime)
        assert editor.text() == "中文同步覆盖"
        editor.set_text_async("五")
        editor.text_area().textCursor().insertText("输入")
        assert len(cancelled) == 5 and editor.text() == "中文输入同步覆盖"
        editor.set_text_async("六")
        editor.set_tab_size(3)
        editor.set_text_async("七")
        editor.set_language("python")
        assert len(cancelled) == 7 and not editor.is_loading()
        editor.set_language("plain")

        def broken(_doc):
            raise RuntimeError("高亮引擎不可用")

        with patch.object(_document_load, "_engine_factory", return_value=broken):
            editor.set_text_async("不应提交")
            drain(editor)
        assert failed == ["高亮引擎不可用"] and editor.text() == "中文输入同步覆盖"
        assert len(editor.findChildren(QTextDocument)) == 1
        editor.set_text_async("恢复")
        drain(editor)
        assert ok == ["新", "恢复"]
        print("[通过] 替换、同步写入、非法参数、取消、输入法预编辑、外部修改与失败恢复")
    finally:
        dispose(host)


def check_visibility_and_lifetime():
    editor = CodeEditor()
    text = "def function():\n    return 42\n" * 160
    editor.set_language("python")
    editor.set_text_async(text)
    assert editor.is_loading() and not editor._loader._timer.isActive()
    host = host_widget(editor)
    try:
        wait_for(lambda: len(editor.findChildren(QTextDocument)) == 2)
        editor.hide()
        settle()
        assert not editor._loader._timer.isActive() and editor.text() == ""
        editor.show()
        host.showMinimized()
        settle()
        assert editor.is_loading() and not editor._loader._timer.isActive()
        host.showNormal()
        drain(editor)
        assert editor.text() == text and editor.highlight_engine().document() == editor.text_area().document()
        assert editor.text_area().document().firstBlock().layout().formats()
        assert editor.fold_points()[1] == 2
        ThemeManager.instance().set_mode("dark")
        assert editor.text_area().document().firstBlock().layout().formats()
        editor.set_text_async("def other():\n    pass\n" * 2000)
        wait_for(lambda: len(editor.findChildren(QTextDocument)) == 2)
        docs = editor.findChildren(QTextDocument)
        loader = editor._loader
        dispose(host)
        assert not isValid(editor) and not isValid(loader)
        assert loader._task is None and not any(isValid(doc) for doc in docs)
        print("[通过] 隐藏及最小化暂停、显示恢复、高亮换肤与请求中销毁")
    finally:
        if isValid(host):
            dispose(host)
        ThemeManager.instance().set_mode("light")


def check_diff_columns():
    from InstructionX_UIKit.code_editor import DiffEditor

    editor = DiffEditor()
    ref = DiffEditor()
    host = host_widget(editor)
    ref_host = host_widget(ref)
    docs = [*editor.side_editors(), editor.inline_editor()]
    ok, failed, snapshots = [], [], []
    editor.load_finished.connect(lambda: ok.append(editor.new_text()))
    editor.load_failed.connect(failed.append)
    for view in docs:
        view.text_edited.connect(lambda: snapshots.append([d.text() for d in docs]))
    try:
        left = [f"字段{i}" for i in range(10040)]
        right = [*left[:610], "新增", *left[610:9998], *left[10001:], "末"]
        inputs = [
            ("\n".join(left), "\n".join(right), "plain"),
            ("首\n值𠀀\n尾", "首\n𠀀新值\n尾", "plain"),
            ("def demo():\n    pass\n", "def demo():\n    return 1\n", "python"),
            ("", "\n", "plain"), ("\n", "", "plain"), ("", "", "plain"),
        ]
        for i, (old, new, language) in enumerate(inputs):
            prior = editor.new_text()
            mode = "side-by-side" if i % 2 == 0 else "inline"
            editor.set_view_mode(mode)
            ref.set_view_mode(mode)
            editor.set_documents_async(old, new, language, "文档甲", "文档乙")
            snapshots.clear()
            assert editor.new_text() == prior and editor.is_loading()
            if i == 3:
                ThemeManager.instance().set_mode("dark")
            drain(editor)
            assert not failed and ok[-1] == new and len(ok) == i + 1
            ref.set_documents(old, new, language, "文档甲", "文档乙")
            settle()
            expected = [view.text() for view in (*ref.side_editors(), ref.inline_editor())]
            assert snapshots[-3:] == [expected] * 3
            assert editor._hunks == ref._hunks
            assert editor._title_left.text() == "文档甲" and editor._title_right.text() == "文档乙"
            assert editor.side_line_kinds() == ref.side_line_kinds()
            assert editor.side_line_labels() == ref.side_line_labels()
            assert editor.inline_line_kinds() == ref.inline_line_kinds()
            assert editor.inline_dual_labels() == ref.inline_dual_labels()
            wait_for_three_documents(editor)
            for view, reference in zip(docs, (*ref.side_editors(), ref.inline_editor())):
                assert view.language() == language and view.text_area().isReadOnly()
                assert view.text() == reference.text()
                assert view.cursor_position() == reference.cursor_position()
                assert view.region_manager()._current_pos == view.text_area().textCursor().position()
                assert view.fold_points() == reference.fold_points()
                assert view._bracket_start_depths() == reference._bracket_start_depths()
                assert editor._char_ranges[view] == ref._char_ranges[reference]
                for layer in ("diff_bg", "diff_char"):
                    def spans(ed):
                        return [(s.cursor.selectionStart(), s.cursor.selectionEnd(),
                                 s.format.background().color().rgba()) for s in
                                ed.region_manager()._custom.get(layer, ([],))[0]]
                    assert spans(view) == spans(reference)
            if editor.hunk_count():
                assert editor.revert_hunk(0) and ref.revert_hunk(0)
                assert editor.new_text() == ref.new_text() and editor._hunks == ref._hunks
        print("[通过] 并排和内联原子切换，三栏正文、统计、行号、光标、着色和回滚一致")
    finally:
        dispose(host)
        dispose(ref_host)
        ThemeManager.instance().set_mode("light")


def check_diff_requests():
    from InstructionX_UIKit.code_editor import DiffEditor

    diff = DiffEditor()
    host = host_widget(diff)
    ok, cancelled, failed = [], [], []
    diff.load_finished.connect(lambda: ok.append(diff.new_text()))
    diff.load_cancelled.connect(lambda: cancelled.append(1))
    diff.load_failed.connect(failed.append)
    old = "\n".join(f"字段{i}" for i in range(12000))
    new = old.replace("字段99\n", "修改\n")
    diff.set_documents("原文", "改动")
    try:
        diff.set_documents_async(old, new)
        assert diff.is_loading()
        wait_for(lambda: len(diff.findChildren(QTextDocument)) == 5)
        diff.hide()
        settle()
        assert diff.is_loading() and not diff._loader._timer.isActive()
        assert diff.new_text() == "改动" and not diff.revert_hunk(-1)
        assert diff.cancel_load() and not diff.cancel_load()
        settle()
        wait_for_three_documents(diff)
        diff.show()
        diff.set_documents_async(old, new)
        diff.set_documents_async("新原文", "新改动")
        drain(diff)
        assert ok == ["新改动"] and len(cancelled) == 2
        diff.set_documents_async(old, new)
        assert diff.revert_hunk(0)
        assert not diff.is_loading() and diff.new_text() == "新原文"
        diff.set_documents_async(old, new)
        diff.set_documents("旧对比", "保留")
        assert len(cancelled) == 4
        try:
            diff.set_documents_async(old, None)
        except TypeError:
            pass
        else:
            raise AssertionError("应拒绝非文本输入")
        diff.set_documents_async(old, new)
        wait_for(lambda: len(diff.findChildren(QTextDocument)) == 5)
        diff.side_editors()[0].set_tab_size(2)
        drain(diff)
        assert len(failed) == 1 and "制表宽度" in failed[0] and diff.new_text() == "保留"
        wait_for_three_documents(diff)
        diff.set_documents_async(old, new)
        wait_for(lambda: len(diff.findChildren(QTextDocument)) == 5)
        docs = diff.findChildren(QTextDocument)
        loader = diff._loader
        dispose(host)
        assert not isValid(diff) and loader._task is None
        assert not any(isValid(doc) for doc in docs)
        print("[通过] 差异准备中暂停、取消、回滚、失败和销毁时不提交半份文档")
    finally:
        if isValid(host):
            dispose(host)


def check_staging():
    from PySide6.QtWidgets import QPlainTextEdit
    from InstructionX_UIKit.code_editor import DiffEditor

    diff = DiffEditor()
    host = host_widget(diff)
    old = "\n".join(f"字段{i}" for i in range(9000))
    new = old.replace("字段458\n", "修改\n")
    editors = [ed.text_area() for ed in (*diff.side_editors(), diff.inline_editor())]

    def staging():
        return [view for view in diff.findChildren(QPlainTextEdit) if view not in editors]

    try:
        for stage in ("取消", "调整窗口", "同步替换", "销毁"):
            diff.set_documents_async(old, new)
            wait_for(lambda: bool(staging()))
            refs = staging()
            assert all(not view.isWindow() and not view.isVisible() for view in refs)
            if stage == "取消":
                assert diff.cancel_load()
            elif stage == "调整窗口":
                host.resize(866, 680)
                diff.set_view_mode("inline")
                drain(diff)
                assert diff.new_text() == new and diff.hunk_count() == 1
                assert diff.inline_editor().text_area().verticalScrollBar().maximum() > 0
            elif stage == "同步替换":
                diff.set_documents("同步", "替换")
            else:
                dispose(host)
            settle()
            assert not any(isValid(view) for view in refs)
            if isValid(host):
                assert not staging()
                wait_for_three_documents(diff)
        print("[通过] 临时排版视口在取消、换模式、替换和销毁后均释放")
    finally:
        if isValid(host):
            dispose(host)


def check_retired_documents():
    from InstructionX_UIKit.code_editor import DiffEditor

    diff = DiffEditor()
    host = host_widget(diff)
    old = "\n".join(f"字段{i}" for i in range(12500))
    new = old + "\n追加"
    try:
        diff.set_documents_async(old, new)
        drain(diff)
        for i in range(3):
            previous = diff.findChildren(QTextDocument)
            assert len(previous) == 3
            diff.set_documents_async(old, new + str(i))
            queued = []
            link = diff.load_finished.connect(lambda: queued.append(list(diff._loader._retired)))
            drain(diff)
            diff.disconnect(link)
            assert len(queued) == 1 and len(queued[0]) == 3
            assert diff.new_text() == new + str(i)
            wait_for_three_documents(diff)
            assert not any(isValid(doc) for doc in previous)
        diff.set_documents_async("小文档", "新文档")
        wait_for(lambda: not diff.is_loading())
        assert len(diff._loader._retired) <= 3
        documents = diff.findChildren(QTextDocument)
        dispose(host)
        assert not any(isValid(doc) for doc in documents)
        print("[通过] 连续替换的文档队列最多三份，限时释放，关闭不留跨窗口任务")
    finally:
        if isValid(host):
            dispose(host)


if __name__ == "__main__":
    check_contents()
    check_cancel_and_retry()
    check_visibility_and_lifetime()
    check_diff_columns()
    check_diff_requests()
    check_staging()
    check_retired_documents()
