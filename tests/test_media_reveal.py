# -*- coding: utf-8 -*-
"""受限高度和动态分层的片段定位不改变编辑内容。"""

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

from _media_wait import until
from demo.manual.examples.media import _coastal_project
from InstructionX_UIKit.components import MediaTimeline


class Reveal(unittest.TestCase):
    def test_reveal(self):
        t = MediaTimeline(overview=False, controls=False)
        self.addCleanup(t.close)
        self.assertFalse(t.reveal_clip("missing"))
        seq, _, _ = _coastal_project()
        t.set_sequence(seq, reset=True)
        t.set_audio_expanded("v")
        t.set_position(480)
        t.select_clip("C2")
        t.set_window(0, 2)
        self.assertTrue(t.reveal_clip("C2", horizontal=False))
        t.resize(900, 254)
        t.show()
        view = t.viewport()
        lanes = view.lanes
        until(lambda: lanes.offset > 0)
        self.assertEqual(t.time_window().start, 0)
        self.assertTrue(t.reveal_clip("C2"))
        until(lambda: any(c.id == "C2" for r, c in lanes.hits))
        box = next(r for r, c in lanes.hits if c.id == "C2")
        self.assertGreaterEqual(box.top(), lanes.row_top)
        self.assertLessEqual(box.bottom(), view.height())
        self.assertIsNone(lanes._row_at(QPoint(24, lanes.row_top-3)))
        self.assertEqual(t.selected_clip(), "C2")
        self.assertTrue(t.reveal_clip("music"))
        until(lambda: any(c.id == "music" for r, c in lanes.hits))
        self.assertEqual(t.position(), 480)
        self.assertIs(seq, t.sequence())
        t.set_track_collapsed("b", True)
        self.assertFalse(t.reveal_clip("9"))
        self.assertTrue(t.reveal_clip("0"))
        until(lambda: lanes.offset == 0)
        self.assertFalse(t.reveal_clip("invalid"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
