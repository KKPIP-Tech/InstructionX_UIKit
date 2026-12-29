# -*- coding: utf-8 -*-
"""本轮已在真实实现复现的反例。加 --strict 时按公开契约直接报错。"""

import json
from tempfile import TemporaryDirectory

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from InstructionX_UIKit import LayoutPersistence, UndoRedoCommand, UndoRedoManager, WorkspaceLayout


def shrink_history():
    manager = UndoRedoManager(limit=3)
    doc = []
    for letter in "AB":
        manager.execute(UndoRedoCommand(letter, doc.pop, lambda key=letter: doc.append(key)))
    if not manager.undo() or doc != ["A"]:
        raise AssertionError("建立混合历史失败")
    manager.set_limit(1)
    manager.undo()
    return max(0, manager.redo_count-manager.limit)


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


# 先在 setUp 中完成实际操作。意外异常、其他错误形态和无效夹具不能被 expectedFailure 吞掉。
# 每项依次给出操作、已复现值和契约期望值。修复后普通运行会提示 unexpected success。
CASES = {
    "history_limit": (shrink_history, 1, 0),
    "adjacent_file": (neighbor, None, b"unrelated"),
    "fractional_version": (lambda: load_version("1.5"), (1, False), (None, True)),
    "migration_future": (lambda: load_version(str(WorkspaceLayout.CURRENT_VERSION+1), migration=True),
                         (1, False), (None, True)),
    "overflow_version": (lambda: load_version("1e999"), "整数转换溢出", (None, True)),
    "overflow_panel": (panel_overflow, "整数转换溢出", (("keep",), True)),
}


class Outstanding(unittest.TestCase):
    def setUp(self):
        probe, observed, self.expected = CASES[self._testMethodName.removeprefix("test_")]
        self.actual = probe()
        self.assertIn(self.actual, (observed, self.expected), "结果与既有反例不同，须重新调查")


def add_case(name):
    def verify(self):
        self.assertEqual(self.actual, self.expected, name)
    verify.__name__ = "test_"+name
    if not (__name__ == "__main__" and "--strict" in sys.argv):
        verify = unittest.expectedFailure(verify)
    setattr(Outstanding, verify.__name__, verify)


for case in CASES:
    add_case(case)


if __name__ == "__main__":
    unittest.main(argv=[v for v in sys.argv if v != "--strict"], verbosity=2)
