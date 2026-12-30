# -*- coding: utf-8 -*-
"""用宿主已提交的完整文本和游标核对历史，不读取管理器的私有命令栈。"""

from itertools import product
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication

from InstructionX_UIKit import UndoRedoCommand, UndoRedoManager

APP = QCoreApplication.instance() or QCoreApplication([])


class History(unittest.TestCase):
    def test_all_prefixes(self):
        for capacity in (1, 2, 4):
            for path in product(("执行", "登记", "撤销", "重做", "清空"), repeat=4):
                with self.subTest(capacity=capacity, events=path):
                    self.replay(capacity, path)

    def test_resize_with_two_sides(self):
        # 各容量、各撤销游标、各新上限均检查两侧截取及之后的历史移动。
        for size in range(2, 7):
            for restored in range(size+1):
                for limit in range(1, size+2):
                    for direction in ("撤销", "重做"):
                        path = (("执行",) * size + ("撤销",) * restored +
                                (limit,) + (direction,) * (size+1) +
                                (size+2,) + ("撤销" if direction == "重做" else "重做",) * (size+1) +
                                ("登记", "撤销", "重做"))
                        with self.subTest(size=size, restored=restored, limit=limit, direction=direction):
                            self.replay(size, path)

    def replay(self, capacity, path):
        history = UndoRedoManager(limit=capacity)
        document = []
        observed = []
        history.history_changed.connect(lambda u, r: observed.append((tuple(document), u, r)))
        # 参考模型记录完整版本，游标前后分别是已应用和可重放的版本。
        versions = [()]
        cursor = 0
        for index, action in enumerate(path):
            prefix = path[:index+1]
            previous = len(observed)
            changed = True
            if action in ("执行", "登记"):
                item = str(index)
                command = UndoRedoCommand(item, lambda: document.pop(), lambda k=item: document.append(k))
                if action == "执行":
                    history.execute(command)
                else:
                    document.append(item)
                    history.record(command)
                current = versions[cursor]+(item,)
                versions = versions[max(0, cursor+1-capacity):cursor+1]+[current]
                cursor = len(versions)-1
            elif type(action) is int:
                capacity = action
                history.set_limit(capacity)
            elif action == "清空":
                changed = len(versions) > 1
                history.clear()
                versions = [versions[cursor]]
                cursor = 0
            else:
                direction = -1 if action == "撤销" else 1
                changed = 0 <= cursor+direction < len(versions)
                result = history.undo() if direction < 0 else history.redo()
                self.assertIs(result, changed, prefix)
                if changed:
                    cursor += direction
            # 用完整版本序列的视窗作为独立参照。缩容后被丢弃的版本不能随扩容复活。
            left = max(0, cursor-capacity)
            versions = versions[left:cursor+capacity+1]
            cursor -= left
            current = versions[cursor]
            available = len(versions)-cursor-1
            self.assertEqual(tuple(document), current, prefix)
            self.assertEqual((history.undo_count, history.redo_count), (cursor, available), prefix)
            self.assertEqual(history.undo_title(), current[-1] if cursor else None, prefix)
            self.assertEqual(history.redo_title(), versions[cursor+1][-1] if available else None, prefix)
            flags = (cursor > 0, available > 0)
            self.assertEqual((history.can_undo, history.can_redo), flags, prefix)
            self.assertEqual(observed[previous:], [(current, *flags)] if changed else [], prefix)

    def test_rejected_operation_preserves_branch(self):
        # 只在产生业务副作用前抛出异常，管理器不承担回滚宿主代码的职责。
        for operation in ("execute", "undo", "redo"):
            with self.subTest(operation=operation):
                manager = UndoRedoManager(limit=2)
                document, signals = [], []
                manager.history_changed.connect(lambda *flags: signals.append(flags))
                fail = None
                error = RuntimeError("宿主暂时拒绝")

                def append(value):
                    if fail == value:
                        raise error
                    document.append(value)

                def revert():
                    if fail == "undo":
                        raise error
                    document.pop()

                def command(value):
                    return UndoRedoCommand(value, revert, lambda: append(value))

                def snapshot():
                    return (tuple(document), manager.undo_title(), manager.redo_title(),
                            manager.undo_count, manager.redo_count, tuple(signals))

                manager.execute(command("a"))
                manager.execute(command("b"))
                manager.undo()
                before = snapshot()
                fail = {"undo": "undo", "redo": "b", "execute": "c"}[operation]
                act = {"execute": lambda: manager.execute(command("c")),
                       "undo": manager.undo, "redo": manager.redo}[operation]
                with self.assertRaises(RuntimeError) as caught:
                    act()
                self.assertIs(caught.exception, error)
                self.assertEqual(snapshot(), before)
                fail = None
                act()
                expected = {"undo": [], "redo": ["a", "b"], "execute": ["a", "c"]}
                self.assertEqual(document, expected[operation])
                self.assertEqual(len(signals), len(before[-1])+1)
                if operation == "execute":
                    self.assertFalse(manager.redo())
                elif operation == "undo":
                    self.assertTrue(manager.redo())
                    self.assertTrue(manager.redo())
                    self.assertEqual(document, ["a", "b"])

    def test_resize_at_end(self):
        history = UndoRedoManager(limit=3)
        document = []
        for label in "ABCD":
            history.execute(UndoRedoCommand(label, document.pop, lambda key=label: document.append(key)))
        history.set_limit(2)
        history.set_limit(4)
        self.assertTrue(history.undo())
        self.assertTrue(history.undo())
        self.assertFalse(history.undo())
        self.assertEqual(document, list("AB"))
        history.set_limit(1)
        self.assertTrue(history.redo())
        self.assertFalse(history.redo())
        self.assertEqual(document, list("ABC"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
