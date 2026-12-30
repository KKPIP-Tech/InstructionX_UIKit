# -*- coding: utf-8 -*-
"""字幕统计在空态、输入中及嵌套语言覆盖下同步刷新。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from InstructionX_UIKit.components import CaptionEditor
from InstructionX_UIKit.media import CaptionCue


class CaptionLanguage(unittest.TestCase):
    def test_live_fields_follow_language_without_changing_track(self):
        w = CaptionEditor()
        self.addCleanup(w.close)
        set_language("en", root=w)
        self.assertIn("0 graphemes", w._info.text())
        w.set_cues([CaptionCue("a", "zh", 0, 60, "示例")], frame_rate=30, revision=1)
        w.select_cue("a")
        w._body.setPlainText("改写的草稿")
        cursor = w._body.textCursor()
        cursor.setPosition(2)
        w._body.setTextCursor(cursor)
        self.assertIn("5 graphemes", w._info.text())
        self.assertIn("2.5/s", w._info.text())
        set_language("zh", root=w)
        self.assertIn("5 字素", w._info.text())
        set_translations({"media.cueInfo": "{count}/{duration}/{speed}"}, root=w)
        self.assertEqual(w._info.text(), "5/2.00/2.5")
        set_translations({"media.cueInfo": ""}, root=w)
        self.assertEqual(w._info.text(), "")
        self.assertTrue(w._dirty)
        self.assertEqual(w._body.toPlainText(), "改写的草稿")
        self.assertEqual(w._body.textCursor().position(), 2)
        self.assertEqual(w.selected().text, "示例")


if __name__ == "__main__":
    unittest.main(verbosity=2)
