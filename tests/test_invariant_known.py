# -*- coding: utf-8 -*-
"""本轮已在真实实现复现的反例。加 --strict 时按公开契约直接报错。"""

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
STRICT = __name__ == "__main__" and "--strict" in sys.argv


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
        try:
            LayoutPersistence.save(target, WorkspaceLayout("ok"))
        except FileExistsError:
            # 对已存在的相邻文件可以安全拒绝，但不能删除它。
            if target.exists():
                raise
        else:
            if json.loads(target.read_bytes())["workspace_id"] != "ok":
                raise AssertionError("没有写入目标工作区")
        return unrelated.read_bytes() if unrelated.exists() else None


def load_version(value, *, migration=False):
    with TemporaryDirectory() as dirname:
        path = Path(dirname)/"layout.json"
        original = '{"layout_version":'+("0" if migration else value)+'}'
        path.write_text(original, encoding="utf-8")
        rules = {0: lambda old: dict(old, layout_version=int(value))} if migration else None
        try:
            layout, notes = LayoutPersistence.load(path, migrations=rules)
        except OverflowError:
            if value != "1e999":
                raise
            return "整数转换溢出"
        if path.read_text(encoding="utf-8") != original:
            raise AssertionError("加载修改了源文件")
        return (layout.layout_version if layout is not None else None, bool(notes))


def panel_overflow():
    with TemporaryDirectory() as dirname:
        path = Path(dirname)/"panels.json"
        path.write_text('{"panels":[{"panel_id":"keep"},{"panel_id":"broken","area":"float",'
                        '"floating_geometry":[0,0,1e999,240]}]}', encoding="utf-8")
        try:
            layout, notes = LayoutPersistence.load(path)
        except OverflowError:
            return "整数转换溢出"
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


# 先在 setUp 中完成实际操作。意外异常、其他错误形态和无效夹具不能被 expectedFailure 吞掉。
# 每项依次给出操作、已复现值和契约期望值。修复后普通运行会提示 unexpected success。
CASES = {
    "history_limit": (shrink_history, (False, 2), (True, 1)),
    "adjacent_file": (neighbor, None, b"unrelated"),
    "overlapping_saves": (lambda: overlapping_writes(same_path=True),
                          ("乙", "源文件已消失", "乙"), ("甲", "成功", "乙")),
    "equivalent_shortcuts": (equivalent_shortcuts, (2, False, False), (0, True, True)),
    "boolean_version": (lambda: load_version("true"), (1, False), (None, True)),
    "fractional_version": (lambda: load_version("1.5"), (1, False), (None, True)),
    "migration_future": (lambda: load_version(str(WorkspaceLayout.CURRENT_VERSION+1), migration=True),
                         (1, False), (None, True)),
    "overflow_version": (lambda: load_version("1e999"), "整数转换溢出", (None, True)),
    "overflow_panel": (panel_overflow, "整数转换溢出", (("keep",), True)),
    "search_lines": (lambda: search_limit(lines=True), [1], [1, 2]),
    "search_count": (search_limit, 20_000, 20_001),
}


class Outstanding(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        probe, observed, self.expected = CASES[self._testMethodName.removeprefix("test_")]
        self.actual = probe()
        self.assertIn(self.actual, (observed, self.expected), "结果与既有反例不同，须重新调查")


REPAIRED = {"history_limit", "equivalent_shortcuts", "overflow_panel", "boolean_version", "fractional_version", "migration_future", "overflow_version", "adjacent_file", "overlapping_saves"}


def add_case(name):
    def verify(self):
        self.assertEqual(self.actual, self.expected, name)
    verify.__name__ = "test_"+name
    if not STRICT and name not in REPAIRED:
        verify = unittest.expectedFailure(verify)
    setattr(Outstanding, verify.__name__, verify)


for case in CASES:
    add_case(case)


if STRICT:
    class ReplaceAll(unittest.TestCase):
        def test_full_edit_and_undo(self):
            """单独核对查找截断对真实文档的影响，严格模式才执行两万次实际替换。"""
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
