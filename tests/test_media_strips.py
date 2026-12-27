# -*- coding: utf-8 -*-
"""多轨胶片与波形集成，含实际工具栏和声道区间拖动。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from _media_wait import until
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from demo.manual.examples.media import media_timeline


class StripTests(unittest.TestCase):
    def setUp(self):
        e = self.editor = media_timeline()
        e.resize(1000, 830)
        e.show()
        self.addCleanup(e.deleteLater)
        self.addCleanup(e.close)
        self.v = e.timeline
        self.tools = self.v._tools
        until(lambda: bool(self.v._content.images.cache))

    def apply(self, action, value=1):
        t = self.tools
        t._action.setCurrentIndex(t.actions.index(action))
        t._value.setText(str(value))
        t._apply.click()

    def test_wave_handles(self):
        v = self.v.viewport()
        spans = self.v.sequence().audio_spans()
        self.apply("expandAudio")
        until(lambda: len(v.lanes.content.grips) >= 16)
        self.assertEqual(self.v.sequence().audio_spans(), spans)
        self.assertIn("v", v.lanes.expanded)
        self.assertTrue(self.v._content.images.cache)
        box = next(r for r, c, s, kind in v.lanes.content.grips if c.id == "C2" and kind == "audio_in")
        point = box.center().toPoint()
        end = point-QPoint(18, 0)
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, point)
        QTest.mouseMove(v, end)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, end)
        self.assertLess(self.v.sequence().audio_spans()["SC2"][1][0], 240)
        self.assertEqual(self.v.sequence().clip_map["C2"].start, 240)
        self.editor.undo()
        self.assertEqual(self.v.sequence().audio_spans(), spans)
        self.assertEqual(v.render_stats()["backend"], "raster" if APP.platformName() in ("offscreen", "minimal") else "canvas")

    def test_action_and_history(self):
        v = self.v
        original = v.sequence().audio_spans()
        self.tools._tracks.setCurrentIndex(self.tools._tracks.findData("sync"))
        self.apply("audioDetach")
        key = v.selected_clip()
        self.assertNotEqual(key, "C2")
        self.assertEqual(len(v.sequence().audio_spans()), len(original))
        self.assertEqual(v.sequence().audio_spans()["SC2"][0], key)
        self.apply("audioLink")
        self.assertFalse(v.sequence().clip_map[key].audio[0].linked)
        self.apply("audioOffset", 800)
        self.assertEqual(v.sequence().audio_spans()["SC2"][1][0], 241)
        self.apply("audioSync")
        self.apply("audioCollect")
        self.assertEqual(v.sequence().audio_spans(), original)
        self.assertEqual(v.selected_clip(), "C2")
        self.editor.undo()
        self.assertEqual(v.sequence().audio_spans()["SC2"][0], key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
