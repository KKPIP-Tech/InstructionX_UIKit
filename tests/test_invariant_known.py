# -*- coding: utf-8 -*-
"""保留原始反例的操作入口。所有用例默认直接按契约断言，兼容原来的 --strict。"""

import json
from tempfile import TemporaryDirectory

import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QApplication, QWidget

from InstructionX_UIKit import (
    CommandRegistry, CommandSpec, LayoutPersistence, ShortcutManager, ThemeManager,
    UndoRedoCommand, UndoRedoManager, WorkspaceLayout,
)
from InstructionX_UIKit.code_editor import CodeEditor
from tests._layout_interleaving import overlapping_writes
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def shrink_history():
    manager = UndoRedoManager(limit=3)
    doc = []
    for letter in "AB":
        manager.execute(UndoRedoCommand(letter, doc.pop, lambda key=letter: doc.append(key)))
    if not manager.undo() or doc != ["A"]:
        raise AssertionError("建立混合历史失败")
    manager.set_limit(1)
    if manager.limit != 1:
        raise AssertionError("未成功调整容量")
    manager.undo()
    return manager.redo_count <= manager.limit, manager.redo_count


def neighbor():
    with TemporaryDirectory() as dirname:
        target = Path(dirname)/"work.json"
        unrelated = Path(dirname)/"work.json.tmp"
        unrelated.write_bytes(b"unrelated")
        LayoutPersistence.save(target, WorkspaceLayout("ok"))
        if json.loads(target.read_bytes())["workspace_id"] != "ok":
            raise AssertionError("没有写入目标工作区")
        return unrelated.read_bytes()


def load_version(value, *, migration=False):
    with TemporaryDirectory() as dirname:
        path = Path(dirname)/"layout.json"
        original = '{"layout_version":'+("0" if migration else value)+'}'
        path.write_text(original, encoding="utf-8")
        rules = {0: lambda old: dict(old, layout_version=int(value))} if migration else None
        layout, notes = LayoutPersistence.load(path, migrations=rules)
        if path.read_text(encoding="utf-8") != original:
            raise AssertionError("加载修改了源文件")
        return (layout.layout_version if layout is not None else None, bool(notes))


def panel_overflow():
    with TemporaryDirectory() as dirname:
        path = Path(dirname)/"panels.json"
        path.write_text('{"panels":[{"panel_id":"keep"},{"panel_id":"broken","area":"float",'
                        '"floating_geometry":[0,0,1e999,240]}]}', encoding="utf-8")
        layout, notes = LayoutPersistence.load(path)
        return (layout.panel_ids if layout else None, bool(notes))


def equivalent_shortcuts():
    """判断依据来自 Qt 对实际键位的解析，不依赖字符串拼写。"""
    first, second = "Ctrl+Shift+K", "Shift+Ctrl+K"
    if QKeySequence(first) != QKeySequence(second) or QKeySequence(first).isEmpty():
        raise AssertionError("对照快捷键在此平台不等价")
    host = QWidget()
    try:
        commands = CommandRegistry()
        manager = ShortcutManager(host, commands)
        conflicts = QSignalSpy(manager.conflict_detected)
        commands.register(CommandSpec("a", "甲", shortcut=first))
        if manager.shortcut("a") is None:
            raise AssertionError("单条绑定没有生效")
        commands.register(CommandSpec("b", "乙", shortcut=second))
        installed = sum(manager.shortcut(key) is not None for key in ("a", "b"))
        reported = any(set(ids) == {"a", "b"} for ids in manager.conflicts.values())
        return installed, reported, conflicts.count() > 0
    finally:
        dispose(host)


def search_limit(*, lines=False):
    editor = CodeEditor()
    try:
        editor.find_bar().find_edit.setText("x")
        size = 2_000 if lines else 20_000
        # 阈值以内的同类对照必须先成立。
        for n in (size - 1, size, size + 1):
            editor.set_text("x" * (n - 1) + "\nx")
            editor.find_update()
            actual = editor.search_match_lines() if lines else editor.find_count()[1]
            if n <= size and actual != ([1, 2] if lines else n):
                raise AssertionError(f"对照文档 {n} 个命中时结果错误，得到 {actual}")
        return actual
    finally:
        dispose(editor)


class Outstanding(unittest.TestCase):
    """保留旧的测试名称，历史复现命令可以原样运行。"""

    def setUp(self):
        self.enterContext(checked_callbacks())

    def test_history_limit(self):
        self.assertEqual(shrink_history(), (True, 1))

    def test_adjacent_file(self):
        self.assertEqual(neighbor(), b"unrelated")

    def test_overlapping_saves(self):
        self.assertEqual(overlapping_writes(same_path=True), ("甲", "成功", "乙"))

    def test_equivalent_shortcuts(self):
        self.assertEqual(equivalent_shortcuts(), (0, True, True))

    def test_boolean_version(self):
        self.assertEqual(load_version("true"), (None, True))

    def test_fractional_version(self):
        self.assertEqual(load_version("1.5"), (None, True))

    def test_migration_future(self):
        self.assertEqual(load_version(str(WorkspaceLayout.CURRENT_VERSION+1), migration=True), (None, True))

    def test_overflow_version(self):
        self.assertEqual(load_version("1e999"), (None, True))

    def test_overflow_panel(self):
        self.assertEqual(panel_overflow(), (("keep",), True))

    def test_search_lines(self):
        self.assertEqual(search_limit(lines=True), [1, 2])

    def test_search_count(self):
        self.assertEqual(search_limit(), 20_001)


class ReplaceAll(unittest.TestCase):
    def test_full_edit_and_undo(self):
        """核对两万零一处替换及一次撤销的全文。"""
        self.enterContext(checked_callbacks())
        editor = CodeEditor()
        self.addCleanup(dispose, editor)
        source = ("x" * 100 + "\n") * 200 + "x"
        editor.set_text(source)
        editor.find_bar().find_edit.setText("x")
        editor.find_bar().replace_edit.setText("y")
        editor.find_update()
        editor.replace_all()
        after = editor.text()
        editor.text_area().undo()
        self.assertEqual(editor.text(), source)
        self.assertEqual((after.count("x"), after.count("y")), (0, 20_001))
        self.assertEqual(after, source.replace("x", "y"))


if __name__ == "__main__":
    unittest.main(argv=[v for v in sys.argv if v != "--strict"], verbosity=2)
