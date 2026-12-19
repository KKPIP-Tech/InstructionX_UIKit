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


if __name__ == "__main__":
    check_contents()
    check_cancel_and_retry()
    check_visibility_and_lifetime()
