# -*- coding: utf-8 -*-
"""用独立的 Unicode 字素序列与 UTF-16 编码，核对多光标文档内容和撤销。"""

from itertools import combinations
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QInputMethodEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.code_editor import CodeEditor
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)



def offset(text):
    return len(text.encode("utf-16-le")) // 2


def commit(area, text):
    event = QInputMethodEvent()
    event.setCommitString(text)
    APP.sendEvent(area, event)


class EditorContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.editor = CodeEditor()
        self.addCleanup(dispose, self.editor)
        self.area = self.editor.text_area()

    def test_all_caret_pairs(self):
        """逐对选取扩展汉字、组合字符、空行首尾，核对批量插入、退格和删除。"""
        glyphs = ("甲", "\U00020000", "e\u0301", "\n", "\n", "z")
        start = "".join(glyphs)
        positions = [offset("".join(glyphs[:i])) for i in range(len(glyphs) + 1)]
        add = "测\U00020001"
        for left, right in combinations(range(len(positions)), 2):
            for action in ("输入", "退格", "删除"):
                with self.subTest(left=left, right=right, action=action):
                    self.editor.set_text(start)
                    a, b = positions[left], positions[right]
                    self.editor.set_cursors([a, b, a])
                    self.assertEqual(self.editor.multi_selections(), [(b, b), (a, a)])
                    self.assertEqual(self.area.textCursor().position(), a)
                    if action == "输入":
                        pieces = list(glyphs)
                        for pos in (right, left):
                            pieces.insert(pos, add)
                        APP.sendEvent(self.area, QInputMethodEvent("ce", []))
                        self.assertEqual(self.editor.text(), start)
                        commit(self.area, add)
                        a += offset(add)
                        b += 2 * offset(add)
                        self.assertEqual(self.editor.multi_selections(), [(b, b), (a, a)])
                    else:
                        step = -1 if action == "退格" else 0
                        removed = {left + step, right + step}
                        pieces = [g for i, g in enumerate(glyphs) if i not in removed]
                        QTest.keyClick(self.area, Qt.Key_Backspace if step else Qt.Key_Delete)
                    expected = "".join(pieces)
                    self.assertEqual(self.editor.text(), expected)
                    self.area.undo()
                    self.assertEqual(self.editor.text(), start)
                    self.assertFalse(self.area.document().isUndoAvailable())
                    self.area.redo()
                    self.assertEqual(self.editor.text(), expected)

    def test_invalid_last_position_is_atomic(self):
        text = "\U00020000a\u0301末"
        self.editor.set_text(text)
        self.editor.set_cursors([2, 0])
        for invalid in (1, 3, offset(text) + 1, -1):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    self.editor.set_cursors(iter([0, offset(text), invalid]))
                self.assertEqual(self.editor.multi_selections(), [(2, 2), (0, 0)])
                self.assertEqual(self.area.textCursor().position(), 0)
                self.assertEqual(self.editor.text(), text)
                self.assertFalse(self.area.document().isUndoAvailable())

    def test_across_large_match_boundary(self):
        bar = self.editor.find_bar()
        self.editor.resize(750, 420)
        self.editor.show()
        self.editor.open_find_bar(replace=True)
        bar.find_edit.setText("x")
        bar.replace_edit.setText("新\U00020001")
        for prefix in ("x"*20000, ("x"*100 + "\n")*200):
            with self.subTest(lines=prefix.count("\n")):
                source = "\U00020000" + prefix + "\n末x"
                self.editor.set_text(source)
                APP.processEvents()
                self.assertEqual(self.editor.find_count(), (0, 20001))
                self.assertEqual(bar._count, (1, 20001))
                lines = [i for i, row in enumerate(source.splitlines(), 1) if "x" in row]
                self.assertEqual(self.editor.search_match_lines(), lines)
                self.assertEqual(list(self.editor._visible_search_lines(lines[-1], lines[-1])), lines[-1:])
                self.editor.find_prev()
                APP.processEvents()
                hit = self.area.textCursor()
                self.assertEqual(self.editor.find_count(), (20000, 20001))
                self.assertEqual(bar._count, (20001, 20001))
                self.assertEqual(hit.selectedText(), "x")
                self.assertEqual(hit.selectionEnd(), offset(source))
                self.assertTrue(any(a <= hit.selectionStart() < b
                                    for a, b in self.editor.region_manager()._search_ranges))
                self.assertLess(len(self.editor.region_manager()._search_ranges), 20000)
                self.editor.find_next()
                self.assertEqual(self.area.textCursor().selectionStart(), 2)
                self.editor.find_prev()
                bar.replace_btn.click()
                self.assertEqual(self.editor.text(), source[:-1]+"新\U00020001")
                self.assertEqual(self.editor.find_count()[1], 20000)
                self.area.undo()
                bar.replace_all_btn.click()
                self.assertEqual(self.editor.text(), source.replace("x", "新\U00020001"))
                self.assertEqual(self.editor.find_count(), (-1, 0))
                self.area.undo()
                self.assertEqual(self.editor.text(), source)
                self.assertFalse(self.area.document().isUndoAvailable())
                self.area.redo()
                self.assertEqual(self.editor.text(), source.replace("x", "新\U00020001"))

    def test_visible_matches_at_scroll_and_wrap(self):
        """按 Qt 返回的实际光标抽样。末行没有换行符，文字方向可能在行内反复切换。"""
        self.editor.resize(748, 416)
        self.editor.show()
        self.editor.open_find_bar()
        self.editor.find_bar().find_edit.setText("x")
        area = self.area
        samples = [
            "x " * 1500,
            ("אבגד x זחטי " * 5 + " x abc " * 4) * 88,
            ("x " * 40 + "אבגד x זחטי " * 30 + " x abc " * 20) * 9,
            "x " * 600 + "אב גד x " * 100 + "x " * 580,
            "中x " * 780,
        ]

        def assert_visible(source, wrapped):
            APP.processEvents()
            APP.processEvents()
            box = area.viewport().rect().adjusted(2, 2, -3, -3)
            ranges = self.editor.region_manager()._search_ranges
            self.assertEqual(self.editor.find_count()[1], source.count("x"))
            self.assertTrue(ranges)
            if not wrapped:
                self.assertLess(len(ranges), 200)
            observed = set()
            # 独立使用 QWidget 屏幕命中及矩形，避开复用搜索器的分桶和文字次序。
            rows = range(7, box.bottom(), 17) if wrapped else [int(area.fontMetrics().height() / 2) + 4]
            for y in rows:
                for x in range(6, box.right(), 6):
                    cursor = area.cursorForPosition(QPoint(x, y))
                    pos = cursor.position()
                    if (pos in observed or pos >= len(source) or source[pos] != "x"
                            or not box.contains(area.cursorRect(cursor))):
                        continue
                    observed.add(pos)
                    self.assertTrue(any(a <= pos < b for a, b in ranges), (pos, x, y))
            self.assertTrue(observed)

        for n, source in enumerate(samples):
            self.editor.set_word_wrap(False)
            self.editor.set_text(source)
            self.editor.find_update()
            APP.processEvents()
            bar = area.horizontalScrollBar()
            self.assertGreater(bar.maximum(), 0)
            for fraction in (0, 0.2, 0.45, 0.7, 1):
                with self.subTest(sample=n, horizontal=fraction):
                    bar.setValue(round(fraction * bar.maximum()))
                    assert_visible(source, False)
            if n <= 2:
                self.editor.set_word_wrap(True)
                APP.processEvents()
                vertical = area.verticalScrollBar()
                for fraction in (0, 0.4, 1):
                    with self.subTest(sample=n, vertical=fraction):
                        vertical.setValue(round(fraction * vertical.maximum()))
                        assert_visible(source, True)

    def test_interleaved_edit_undo_and_hidden_find(self):
        bar = self.editor.find_bar()
        self.editor.set_text("xx")
        bar.find_edit.setText("x")
        bar.replace_edit.setText("y")
        self.editor.find_update()
        self.area.insertPlainText("新\U00020000")
        self.editor.replace_all()
        self.assertEqual(self.editor.text(), "新\U00020000yy")
        self.area.undo()
        self.editor.replace_all()
        self.assertEqual(self.editor.text(), "新\U00020000yy")
        self.area.undo()
        self.assertEqual(self.editor.find_count()[1], 2)
        self.editor.close_find_bar()
        self.editor.replace_all()
        self.assertEqual(self.editor.text(), "新\U00020000xx")
        self.assertEqual(self.editor.find_count(), (-1, 0))
        self.assertEqual(self.editor.search_match_lines(), [])

    def test_regex_zero_width_and_adjacent_nonempty(self):
        bar = self.editor.find_bar()
        bar.regex_btn.setChecked(True)
        for query, repl, expected, count in [
            (r"(?=x)", "y", "xxx\U00020000x", 0),
            (r"x|(?=x)", "", "\U00020000", 4),
            (r"(xx|x)", r"\1", r"\1\1"+"\U00020000"+r"\1", 3),
            (r"x+", "xx", "xx\U00020000xx", 2),
            (r"[", "z", "xxx\U00020000x", 0),
        ]:
            with self.subTest(query=query):
                raw = "xxx\U00020000x"
                self.editor.set_text(raw)
                bar.find_edit.setText(query)
                bar.replace_edit.setText(repl)
                self.editor.find_update()
                self.assertEqual(self.editor.find_count()[1], count)
                self.editor.replace_all()
                self.assertEqual(self.editor.text(), expected)
                self.area.undo()
                self.assertEqual(self.editor.text(), raw)

    def test_find_replace_and_readonly(self):
        source = "\U00020000甲甲\n\U00020000甲\ne\u0301甲\n甲"
        for query in ("甲", "\U00020000", "e\u0301", "无"):
            for replacement in ("", "新\U00020001"):
                with self.subTest(query=query, replacement=replacement):
                    self.editor.set_text(source)
                    bar = self.editor.find_bar()
                    bar.find_edit.setText(query)
                    bar.replace_edit.setText(replacement)
                    self.editor.find_update()
                    self.assertEqual(self.editor.find_count()[1], source.count(query))
                    self.assertEqual(self.editor.search_match_lines(),
                                     [i for i, line in enumerate(source.splitlines(), 1) if query in line])
                    self.area.setReadOnly(True)
                    self.editor.find_next()
                    self.editor.replace_current()
                    self.editor.replace_all()
                    self.assertEqual(self.editor.text(), source)
                    self.assertFalse(self.area.document().isUndoAvailable())
                    self.area.setReadOnly(False)
                    self.editor.replace_all()
                    self.assertEqual(self.editor.text(), source.replace(query, replacement))
                    self.assertEqual(self.area.document().isUndoAvailable(), query in source)
                    self.area.undo()
                    self.assertEqual(self.editor.text(), source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
