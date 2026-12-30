# -*- coding: utf-8 -*-
"""确保每次截图对应一个存在的目标页，并且实际显示的控件就是该页。"""

from types import SimpleNamespace
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from demo.manual.examples import lessons
from InstructionX_UIKit import ThemeManager
from tests._page_checks import current_page, page_keys, page_shard
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class WindowCapture(unittest.TestCase):
    def test_close_after_last_callback(self):
        from unittest.mock import Mock
        from PySide6.QtCore import QObject, QTimer
        from shiboken6 import isValid
        from tests._page_checks import close_renderers
        from InstructionX_UIKit.components.math_render import MathRenderHub
        from InstructionX_UIKit.mermaid import MermaidRenderHub

        page = QObject()
        self.addCleanup(lambda: page.deleteLater() if isValid(page) else None)
        hub = SimpleNamespace(_busy=True, _jobs=[], _pending={"first"},
                              _page=page, shutdown=Mock())
        callback = []
        with (patch.object(MermaidRenderHub, "instance", return_value=hub),
              patch.object(MathRenderHub, "instance") as math):
            with self.assertRaisesRegex(AssertionError, "Mermaid"):
                close_renderers(APP, timeout_ms=0)
            self.assertTrue(isValid(page))
            hub.shutdown.assert_not_called()
            math.assert_not_called()

            def complete():
                callback.append(hub._page is page and isValid(page))
                hub._busy = False
                hub._pending.clear()

            QTimer.singleShot(0, page, complete)
            close_renderers(APP, timeout_ms=1000)
            self.assertEqual(callback, [True])
            self.assertIsNone(hub._page)
            self.assertFalse(isValid(page))
            hub.shutdown.assert_called_once_with()
            math.return_value.shutdown.assert_called_once_with(10)

    def test_callback_after_return_fails(self):
        from tests import _page_checks as checks

        def fail(_app):
            sys.excepthook(RuntimeError, RuntimeError("关闭时出现异常"), None)

        with (patch.object(checks, "finish_page_process", side_effect=fail),
              patch.object(sys, "excepthook"), patch("tests.perf.qt_window_check.QTimer"),
              self.assertRaisesRegex(AssertionError, "关闭时出现异常")):
            checks.run_page_process(APP, lambda: 0)

    def test_wait_for_composition(self):
        from tests.perf import native_screen as screen

        events = []
        window = object()
        with (patch.object(screen.ctypes, "WinDLL", create=True) as dll,
              patch.object(screen, "read_window_client", side_effect=lambda w: events.append(w)) as read):
            with patch.object(screen.sys, "platform", "win32"):
                flush = dll.return_value.DwmFlush
                flush.side_effect = lambda: events.append("合成") or 0
                screen.read_composed_client(window)
                self.assertEqual(events, ["合成", window])
                dll.assert_called_once_with("dwmapi")
                flush.side_effect = None
                flush.return_value = -1
                with self.assertRaisesRegex(RuntimeError, "HRESULT"):
                    screen.read_composed_client(window)
                read.assert_called_once_with(window)
                self.assertEqual(flush.call_count, 2)
            dll.reset_mock()
            with patch.object(screen.sys, "platform", "linux"):
                screen.read_composed_client(window)
                dll.assert_not_called()
                self.assertEqual(events, ["合成", window, window])

    def test_stale_then_current_wrong_and_stalled(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QImage
        from tests.perf import native_screen as screen

        window = SimpleNamespace(size=lambda: QSize(128, 96), devicePixelRatioF=lambda: 1.25)
        expected = QImage(160, 120, QImage.Format_RGBA8888)
        expected.fill(0)
        pending = screen._PendingClientSize("旧尺寸")
        with patch.object(screen, "read_window_client", side_effect=[pending, expected]) as read:
            self.assertIs(screen.read_settled_client(window), expected)
            self.assertEqual(read.call_count, 2)
        with patch.object(screen, "read_window_client", side_effect=pending) as read:
            with self.assertRaisesRegex(AssertionError, "等待窗口尺寸同步.*旧尺寸"):
                screen.read_settled_client(window, timeout_ms=0)
            self.assertEqual(read.call_count, 1)
        for fault in (QImage(), expected.copy(0, 0, 159, 120), RuntimeError("读取失败")):
            with (self.subTest(fault=fault),
                  patch.object(screen, "read_window_client", side_effect=[fault, expected]) as read):
                with self.assertRaisesRegex(RuntimeError, "客户区尺寸|读取失败"):
                    screen.read_settled_client(window)
                self.assertEqual(read.call_count, 1)


class Navigation(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.window = MainWindow()
        self.addCleanup(dispose, self.window)
        passive(self.window)
        self.window.resize(1280, 800)
        self.window.show()
        APP.processEvents()

    def test_visual_shards(self):
        keys = page_keys(self.window.nav_leaves())
        for size in (1, 8, len(keys)-1, len(keys)):
            for count in (1, min(size, 3), size):
                groups = [page_shard(keys[:size], n, count) for n in range(1, count+1)]
                self.assertTrue(all(groups))
                self.assertCountEqual([k for group in groups for k in group], keys[:size])
                self.assertEqual([groups[i % count][i // count] for i in range(size)], keys[:size])
        for index, count in [(0, 3), (4, 3), (-1, 2), (1, 0), (1, len(keys)+1)]:
            with self.subTest(index=index, count=count), self.assertRaises(ValueError):
                page_shard(keys, index, count)

    def test_full_scope_and_selective_capture(self):
        leaves = self.window.nav_leaves()
        keys = page_keys(leaves)
        self.assertEqual(set(keys), set(lessons()))
        self.assertEqual(page_keys(leaves, (keys[-1], keys[0])), [keys[0], keys[-1]])
        for requests in ([], ["missing"], [keys[0], "missing"], [keys[0], keys[0]]):
            with self.subTest(pages=requests), self.assertRaises(ValueError):
                page_keys(leaves, requests)
        wrong = SimpleNamespace(_page_key=keys[-1])
        for changed in (leaves[1:], leaves + leaves[:1], leaves[::-1],
                        [(keys[0], leaves[0][1], wrong), *leaves[1:]]):
            with self.subTest(size=len(changed)), self.assertRaises(AssertionError):
                page_keys(changed)

    def test_reject_stale_hidden_and_mislabelled(self):
        self.window.navigate("button")
        APP.processEvents()
        button = current_page(self.window, "button")
        self.window.navigate("missing")
        APP.processEvents()
        with self.assertRaises(AssertionError):
            current_page(self.window, "missing")
        self.window.navigate("table")
        APP.processEvents()
        table = current_page(self.window, "table")
        self.assertFalse(button.isVisible())
        with self.assertRaises(AssertionError):
            current_page(self.window, "button")
        # 即使键名和缓存看似正确，也必须确认实际页面栈指向同一控件。
        stale = SimpleNamespace(_current="button", _page_cache={"button": button},
                                _stack=SimpleNamespace(_current=table))
        with self.assertRaises(AssertionError):
            current_page(stale, "button")
        self.window.hide()
        with self.assertRaises(AssertionError):
            current_page(self.window, "table")
        self.window.show()
        self.window.navigate("button")
        APP.processEvents()
        self.assertIs(current_page(self.window, "button"), button)


if __name__ == "__main__":
    unittest.main(verbosity=2)
