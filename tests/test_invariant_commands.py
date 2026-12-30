# -*- coding: utf-8 -*-
"""交叉检查命令注册表、快捷键和面板；使用定向按键及宿主回调计数。"""

from itertools import permutations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from InstructionX_UIKit import (
    CommandPalette, CommandRegistry, CommandSpec, ShortcutManager, ThemeManager,
)
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Commands(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.host = QWidget()
        self.addCleanup(dispose, self.host)
        self.registry = CommandRegistry()
        self.manager = ShortcutManager(self.host, self.registry)
        self.palette = CommandPalette(self.registry, self.host)
        self.calls = []
        self.registry.executed.connect(lambda key: self.calls.append(("已执行", key)))

    def register(self, key):
        shortcut = {"a": "Ctrl+K", "b": "ctrl+k", "c": "Ctrl+M"}[key]
        spec = CommandSpec(key, "同名", owner="主程序" if key == "c" else "扩展", shortcut=shortcut)
        self.registry.register(spec, lambda: self.calls.append(("回调", key)))

    def check_bindings(self, order):
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(self.registry.command_ids, tuple(order))
        self.assertEqual(self.palette.visible_command_ids(), tuple(order))
        self.assertEqual({s for s in self.host.findChildren(QShortcut) if s.isEnabled()},
                         {s for key in order if (s := self.manager.shortcut(key)) is not None})
        self.assertTrue(all(s.isEnabled() for s in self.host.findChildren(QShortcut)))
        self.assertEqual(self.calls, [])

    def test_order_and_owner_teardown(self):
        for order in permutations("abc"):
            with self.subTest(order=order):
                for key in order:
                    self.register(key)
                self.check_bindings(order)
                expected = tuple(k for k in order if k != "c")
                self.assertEqual(self.manager.conflicts, {"ctrl+k": expected})
                self.assertIsNone(self.manager.shortcut("a"))
                self.assertIsNone(self.manager.shortcut("b"))
                survivor = self.manager.shortcut("c")
                self.assertIsNotNone(survivor)
                self.assertEqual(self.registry.clear_owner("扩展"), expected)
                self.assertEqual(self.registry.clear_owner("扩展"), ())
                self.check_bindings("c")
                self.assertFalse(self.manager.conflicts)
                self.assertTrue(self.manager.shortcut("c").isEnabled())
                if survivor is not self.manager.shortcut("c"):
                    self.assertFalse(isValid(survivor))
                self.assertTrue(self.registry.unregister("c"))
                self.check_bindings("")

    def test_repeated_changes_and_palette_selection(self):
        for key in "abc":
            self.register(key)
        changed = QSignalSpy(self.registry.changed)
        results = self.palette.results_view()
        results.setCurrentRow(2)
        self.assertTrue(self.registry.set_enabled("b", False))
        self.assertTrue(self.registry.set_enabled("b", False))
        self.assertEqual(changed.count(), 1)
        self.assertEqual(results.currentRow(), 2)
        self.assertFalse(results.item(1).flags() & Qt.ItemIsEnabled)
        self.assertFalse(self.registry.execute("b"))
        QTest.keyClick(self.palette.search_input(), Qt.Key_Up)
        self.assertEqual(results.currentRow(), 0)
        QTest.keyClick(self.palette.search_input(), Qt.Key_Return)
        self.assertEqual(self.calls, [("回调", "a"), ("已执行", "a")])
        self.manager.close()
        self.registry.unregister("a")
        self.registry.set_enabled("b", True)
        self.assertIsNone(self.manager.shortcut("b"))
        self.assertIsNone(self.manager.shortcut("c"))
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertFalse(self.host.findChildren(QShortcut))

    def test_close_during_add_remove_or_conflict(self):
        for which in ("shortcut_added", "shortcut_removed", "conflict_detected"):
            with self.subTest(signal=which):
                host = QWidget()
                self.addCleanup(dispose, host)
                registry = CommandRegistry()
                for key in "ab":
                    registry.register(CommandSpec(key, key, shortcut="Ctrl+"+key.upper()))
                manager = ShortcutManager(host, registry)
                getattr(manager, which).connect(lambda *_: manager.close())
                if which == "conflict_detected":
                    registry.register(CommandSpec("c", "c", shortcut="Ctrl+A"))
                else:
                    manager.refresh()
                registry.set_enabled("b", False)
                manager.close()
                self.assertEqual(manager.refresh(), {})
                self.assertFalse(any(manager.shortcut(key) for key in registry.command_ids))
                self.assertFalse(any(s.isEnabled() for s in host.findChildren(QShortcut)))
                APP.sendPostedEvents(None, QEvent.DeferredDelete)
                self.assertFalse(host.findChildren(QShortcut))

    def test_registry_edits_in_conflict_and_removal(self):
        self.register("a")
        self.manager.conflict_detected.connect(lambda *_: self.registry.unregister("b"))
        self.register("b")
        self.assertEqual(self.manager.conflicts, {})
        self.check_bindings("a")
        removed = []
        def on_remove(key):
            removed.append((key, self.manager.shortcut(key)))
            self.registry.unregister("a")
            self.manager.refresh()
        self.manager.shortcut_removed.connect(on_remove)
        self.register("c")
        self.assertEqual(removed, [("a", None)])
        self.check_bindings("c")

    def test_same_id_new_sequence_and_nested_refresh(self):
        self.register("a")
        self.register("c")
        added = []
        def switch(key):
            added.append(key)
            if key == "a" and len(added) == 1:
                self.registry.unregister(key)
                self.registry.register(CommandSpec(key, key, shortcut="Alt+Z"))
            self.manager.refresh()
        self.manager.shortcut_added.connect(switch)
        self.manager.refresh()
        self.assertEqual(added, ["a", "c", "a"])
        self.assertEqual(self.manager.shortcut("a").key(), QKeySequence("Alt+Z"))
        self.check_bindings("ca")

    def test_signal_feedback_cannot_recurse(self):
        self.register("a")
        changes = []
        def changed(key, flag):
            changes.append((key, flag))
            if len(changes) > 8:
                self.fail("快捷键回调重复触发")
            self.registry.set_enabled(key, flag)
        self.manager.shortcut_added.connect(lambda key: changed(key, False))
        self.manager.shortcut_removed.connect(lambda key: changed(key, True))
        self.manager.refresh()
        self.assertTrue(self.registry.command("a").enabled)
        self.assertTrue(self.manager.shortcut("a").isEnabled())
        self.check_bindings("a")
        self.manager.close()

    def test_equivalent_sequences(self):
        for first, second, other in [
            ("Shift+Ctrl+K", "Ctrl+Shift+K", "Ctrl+K"),
            ("Ctrl+Escape", "ctrl+esc", "Ctrl+Return"),
            ("Ctrl+K, Shift+Ctrl+M", "CTRL+K,Ctrl+Shift+M", "Ctrl+K, Alt+M"),
            ("Ctrl++", "ctrl++", "Ctrl+-"),
        ]:
            with self.subTest(sequence=first):
                self.assertEqual(QKeySequence(first), QKeySequence(second))
                self.assertNotEqual(QKeySequence(first), QKeySequence(other))
                for key, value in zip("abc", (first, second, other), strict=True):
                    self.registry.register(CommandSpec(key, key, shortcut=value))
                self.assertEqual(self.manager.conflicts, {first.casefold(): ("a", "b")})
                self.assertIsNone(self.manager.shortcut("a"))
                self.assertIsNone(self.manager.shortcut("b"))
                self.assertEqual(self.manager.shortcut("c").key(), QKeySequence(other))
                self.registry.set_enabled("b", False)
                self.assertIsNone(self.manager.shortcut("a"))
                self.registry.unregister("b")
                self.assertEqual(self.manager.shortcut("a").key(), QKeySequence(first))
                self.registry.unregister("a")
                self.registry.unregister("c")
                self.check_bindings("")

    def test_unrecognised_names_do_not_collapse(self):
        registry = CommandRegistry()
        for index, text in enumerate(("UnknownAlpha", "UnknownBeta", "Ctrl+K, UnknownAlpha",
                                      "Ctrl+K, UnknownBeta", "unknownalpha")):
            registry.register(CommandSpec(str(index), text, shortcut=text))
        self.assertEqual(registry.shortcut_conflicts(), {"unknownalpha": ("0", "4")})

    def test_equivalent_key_delivery(self):
        if APP.platformName() != "offscreen":
            self.skipTest("需要可独占的离屏焦点")
        self.host.show()
        self.host.activateWindow()
        wait_for_scene(self.host.isActiveWindow, "离屏快捷键宿主激活")
        for key, seq in (("a", "Shift+Ctrl+K"), ("b", "Ctrl+Shift+K")):
            self.registry.register(CommandSpec(key, key, shortcut=seq), lambda k=key: self.calls.append(k))
        mods = Qt.ControlModifier | Qt.ShiftModifier
        QTest.keyClick(self.host, Qt.Key_K, mods)
        self.assertEqual(self.calls, [])
        self.registry.unregister("b")
        QTest.keyClick(self.host, Qt.Key_K, mods)
        self.assertEqual(self.calls, ["a", ("已执行", "a")])

    def test_qt_delivery(self):
        """仅在离屏插件内部激活测试窗口，不向真实桌面发送快捷键。"""
        if APP.platformName() != "offscreen":
            self.skipTest("需要可独占的离屏焦点")
        self.host.show()
        self.host.activateWindow()
        wait_for_scene(self.host.isActiveWindow, "离屏快捷键宿主激活")
        self.register("a")

        def press(expected):
            self.calls.clear()
            QTest.keyClick(self.host, Qt.Key_K, Qt.ControlModifier)
            self.assertEqual(self.calls, [] if expected is None else [("回调", expected), ("已执行", expected)])

        press("a")
        self.register("b")
        press(None)
        self.registry.unregister("a")
        press("b")
        self.registry.set_enabled("b", False)
        press(None)
        self.registry.set_enabled("b", True)
        press("b")
        self.manager.close()
        press(None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
