# -*- coding: utf-8 -*-
"""工作台中关联跟随的预览、取消、确认和字幕 ID。"""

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

from dataclasses import replace
from demo.media_workbench import MediaWorkbench
from _media_wait import until


class Follow(unittest.TestCase):
    def setUp(self):
        self.w = w = MediaWorkbench()
        self.addCleanup(w.close)
        w.resize(1350, 840)
        w.show()
        self.t = w.timeline
        self.lanes = self.t.viewport().lanes
        until(lambda: any(c.id == "C2" for _, c in self.lanes.hits), 10)

    def test_preview_and_undo(self):
        w, t = self.w, self.t
        before = t.sequence()
        w.follow.click()
        w.links.click()
        self.assertEqual(t.sequence(), before)
        self.assertFalse(t.edit_policy().follow)
        self.assertTrue(t.edit_policy().magnetic and t.edit_policy().snap)
        rect = next(r for r, c in self.lanes.hits if c.id == "C2")
        p = QPoint(round(self.lanes.x(400)), round(rect.top()+16))
        q = QPoint(round(self.lanes.x(734)), p.y())
        messages = []
        t.edit_previewed.connect(messages.append)
        QTest.mousePress(t.viewport(), Qt.LeftButton, pos=p)
        QTest.mouseMove(t.viewport(), q)
        until(lambda: bool(messages))
        count = len(messages[-1].context["fixed"])
        self.assertGreater(count, 1)
        self.assertIn(f"{count} 项将留在原位", w.notice.text())
        self.assertEqual(before, t.sequence())
        self.assertFalse(w.project.past)
        t.cancel_gesture()
        QTest.mouseRelease(t.viewport(), Qt.LeftButton, pos=q)
        self.assertFalse(w.project.past)
        self.assertIn("取消", w.notice.text())
        w.following()
        self.assertEqual(len(w.project.past), 1)
        self.assertIn(f"{count} 项已留在原位", w.notice.text())
        for key in messages[-1].context["fixed"]:
            self.assertIsNone(t.sequence().clip_map[key].owner)
            self.assertEqual(t.sequence().clip_map[key].start, before.clip_map[key].start)
        w.follow.click()
        self.assertIsNone(t.sequence().clip_map["1"].owner)
        w.undo.click()
        self.assertEqual(t.sequence().clips, before.clips)

    def test_m18_4_preserve_caption(self):
        w, t = self.w, self.t
        seq = t.sequence()
        clips = dict(seq.clip_map)
        clips["1"] = replace(clips["1"], start=297)
        clips["0"] = fixed = replace(clips["0"], owner=None, pin=None)
        state = replace(seq, revision=seq.revision+1, clips=tuple(clips.values()))
        w.project.state = replace(w.project.state, sequence=state)
        w.refresh()
        w.captions.select_cue("1")
        self.assertEqual(w.captions.selected().start, 297)
        w.following()
        cue = w.captions.selected()
        self.assertEqual((cue.id, cue.start, cue.end, cue.duration), ("1", 477, 719, 242))
        self.assertEqual(t.sequence().clip_map["0"], fixed)
        self.assertEqual(t.sequence().clip_map["1"].start, cue.start)
        w.undo.click()
        self.assertEqual((w.captions.selected().id, w.captions.selected().start), ("1", 297))


if __name__ == "__main__":
    unittest.main(verbosity=2)
