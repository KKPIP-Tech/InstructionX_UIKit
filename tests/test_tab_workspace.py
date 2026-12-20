# -*- coding: utf-8 -*-
"""TabWorkspace 稳定 ID、顺序和关闭请求测试。"""

from __future__ import annotations

import gc
import os
import sys
import weakref
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import TabWorkspace, ThemeManager
from InstructionX_UIKit.components import Tabs
from tests.perf.qt_touch import close_button
from tests.perf.qt_window_check import checked_callbacks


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

    def stable_ids_and_order() -> None:
        workspace = TabWorkspace()
        first = QLabel("一")
        second = QLabel("二")
        workspace.add_tab("first", first, "第一项")
        workspace.add_tab("second", second, "第二项", closable=False)
        assert workspace.tab_ids == ("first", "second")
        assert workspace.set_current_tab("second")
        assert workspace.current_tab_id == "second"
        workspace.tabBar().moveTab(1, 0)
        assert workspace.tab_ids == ("second", "first")
        assert workspace.set_tab_title("first", "更新")
        assert workspace.tabText(workspace.index_of("first")) == "更新"
        removed = workspace.remove_tab("first")
        assert removed is first
        assert first.parent() is None
        assert workspace.tab_ids == ("second",)
        workspace.remove_tab("second")

    def close_request() -> None:
        workspace = TabWorkspace()
        workspace.add_tab("closable", QLabel("可关"), "可关")
        workspace.add_tab("fixed", QLabel("固定"), "固定", closable=False)
        requests = []
        workspace.tab_close_requested.connect(requests.append)
        workspace.tabCloseRequested.emit(workspace.index_of("closable"))
        workspace.tabCloseRequested.emit(workspace.index_of("fixed"))
        assert requests == ["closable"]
        assert workspace.close_tab("closable")
        assert not workspace.close_tab("missing")
        workspace.remove_tab("fixed")

    def keyboard_close() -> None:
        for kind in (TabWorkspace, Tabs):
            tabs = kind()
            edit = QLineEdit("abc", tabs)
            requests = []
            if kind is TabWorkspace:
                tabs.add_tab("home", QLabel("首页", tabs), "首页", closable=False)
                tabs.add_tab("doc", edit, "记录")
                tabs.tab_close_requested.connect(requests.append)
            else:
                tabs.setTabsClosable(True)
                tabs.addTab(QLabel("首页", tabs), "首页")
                tabs.addTab(edit, "记录")
                tabs.tabCloseRequested.connect(requests.append)
            tabs.resize(400, 200)
            tabs.show()
            QTest.qWait(40)
            bar = tabs.tabBar()
            try:
                bar.setFocus()
                if kind is TabWorkspace:
                    QTest.keyClick(bar, Qt.Key_Delete)
                QTest.keyClick(bar, Qt.Key_Right)
                assert tabs.currentIndex() == 1
                edit.setFocus()
                edit.setCursorPosition(0)
                QTest.keyClick(edit, Qt.Key_Delete)
                assert edit.text() == "bc" and not requests
                bar.setFocus()
                bar.moveTab(1, 0)
                QTest.keyClick(bar, Qt.Key_Delete, Qt.ShiftModifier)
                repeat = QKeyEvent(QEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier, "", True)
                QApplication.sendEvent(bar, repeat)
                button = close_button(bar, 0)
                button.setDisabled(True)
                QTest.keyClick(bar, Qt.Key_Delete)
                button.setEnabled(True)
                button.hide()
                QTest.keyClick(bar, Qt.Key_Delete)
                button.show()
                assert not requests
                QTest.keyClick(bar, Qt.Key_Delete)
                assert requests == (["doc"] if kind is TabWorkspace else [0])
                assert tabs.count() == 2 and bar.hasFocus()
                tabs.setTabsClosable(False)
                QTest.keyClick(bar, Qt.Key_Delete)
                tabs.setTabsClosable(True)
                if kind is TabWorkspace:
                    tabs.set_current_tab("home")
                    QTest.keyClick(bar, Qt.Key_Delete)
                    tabs.set_current_tab("doc")
                side, _ = bar._close_button(0)
                bar.setTabButton(0, side, QPushButton("自定义", bar))
                QTest.keyClick(bar, Qt.Key_Delete)
                assert len(requests) == 1
            finally:
                tabs.close()
                tabs.deleteLater()
                app.processEvents()

    def invalid_inputs() -> None:
        workspace = TabWorkspace()
        try:
            workspace.add_tab("", QLabel(), "空")
        except ValueError:
            pass
        else:
            raise AssertionError("空 tab_id 未被拒绝")
        try:
            workspace.add_tab("bad", object(), "错误")
        except TypeError:
            pass
        else:
            raise AssertionError("非 QWidget 内容未被拒绝")

    def theme_lifetime() -> None:
        manager = ThemeManager.instance()
        previous = manager.mode

        def temporary_tabs(variant, visible):
            tabs = Tabs(variant)
            tabs.setTabsClosable(True)
            tabs.addTab(QLabel("内容", tabs), "标题")
            if visible:
                tabs.show()
                app.processEvents()
            tabs.close()
            # 最后一个调用方引用消失时，主题单例不能继续持有窗口或其标签栏。
            return weakref.ref(tabs), weakref.ref(tabs.tabBar())

        manager.set_mode("light")
        retained = Tabs()
        try:
            light = retained.styleSheet()
            refs = [ref for variant in Tabs.VARIANTS for visible in (False, True)
                    for ref in temporary_tabs(variant, visible)]
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            gc.collect()
            assert all(ref() is None for ref in refs)
            manager.set_mode("dark")
            assert retained.styleSheet() != light
            manager.set_mode("light")
            assert retained.styleSheet() == light
        finally:
            retained.deleteLater()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            manager.set_mode(previous)

    check("稳定 ID、顺序和内容所有权", stable_ids_and_order)
    check("可关闭标签请求", close_request)
    with checked_callbacks():
        check("标题键盘关闭、重排、固定项、长按及编辑器隔离", keyboard_close)
        check("主题切换保留存活订阅并释放所有无主标签页", theme_lifetime)
    check("非法标签参数", invalid_inputs)
    app.processEvents()
    return 1 if _FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
