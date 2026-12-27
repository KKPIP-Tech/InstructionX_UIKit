# -*- coding: utf-8 -*-
"""独立字幕候选、取消、音源世代和选中范围。"""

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
from InstructionX_UIKit.components import CaptionEditor
from InstructionX_UIKit.media import CaptionCue, CaptionSource


class Batch(unittest.TestCase):
    def setUp(self):
        w = self.w = CaptionEditor()
        self.source = CaptionSource("a", "声音", 7, 2)
        self.original = tuple(CaptionCue(str(i), "zh", i*60, i*60+59, "甲和甲", locked=i == 2)
                              for i in range(12))
        w.set_cues(self.original, frame_rate=60, revision=7, reset=True)
        w.set_caption_sources((self.source,))
        self.requests = []
        w.cue_edit_requested.connect(self.requests.append)
        self.b = w._batch
        self.addCleanup(w.close)
        self.addCleanup(self.b.close)

    def test_reconnect_16(self):
        w = self.w
        job = w.request_candidates("transcribe", "a", 0, 960, "zh")
        cues = [CaptionCue("r"+str(i), "zh", i*60, i*60+59, "候选") for i in range(16)]
        w.set_caption_sources([replace(self.source, generation=8)])
        self.assertFalse(w.set_candidates(job, cues))
        self.assertTrue(self.b.expired)
        self.assertFalse(self.b.accept_selection())
        self.assertFalse(self.requests)
        self.assertEqual(w.track().cues, self.original)
        new = w.request_candidates("transcribe", "a", 0, 960, "zh")
        self.assertNotEqual(new.id, job.id)
        self.assertTrue(w.set_candidates(new, error="离线"))
        self.assertEqual(self.b.info.text(), "离线")

    def test_cancel_and_choose(self):
        w = self.w
        job = w.request_candidates("translate", "a", 0, 960, "en")
        self.assertTrue(w.cancel_candidates())
        self.assertFalse(w.set_candidates(job, []))
        job = w.request_candidates("translate", "a", 0, 960, "en")
        cues = [CaptionCue("t"+str(i), "en", i*60, i*60+59, "Translation") for i in range(2)]
        self.assertTrue(w.set_candidates(job, cues))
        self.assertFalse(w.set_candidates(job, []))
        self.assertFalse(self.b.accept_selection())
        self.assertFalse(self.requests)
        m = self.b.model
        self.assertTrue(m.setData(m.index(1, 0), Qt.Checked, Qt.CheckStateRole))
        self.assertTrue(self.b.accept_selection())
        self.assertEqual(self.requests[0].targets, ("t1",))
        self.assertEqual(self.requests[0].context["task"], job)
        self.assertEqual(w.track().cues, self.original)

    def test_replacement_and_lock(self):
        self.w.show_batch_review()
        b = self.b
        b.find.setText("甲")
        b.replacement.setText("乙")
        b.compare_rows()
        QTest.qWait(50)
        self.assertEqual(b.model.rowCount(), 12)
        self.assertFalse(b.accept_selection())
        self.assertFalse(self.requests)
        b.skip.setChecked(True)
        b.compare_rows()
        self.assertTrue(b.accept_selection())
        self.assertEqual(sum(c.text.count("乙") for c in self.requests[0].after), 22)
        self.assertEqual(self.requests[0].before, self.original)

    def test_old_project_cannot_write(self):
        w = self.w
        job = w.request_candidates("transcribe", "a", 0, 960, "zh")
        self.assertTrue(w.set_candidates(job, [replace(self.original[0], text="新内容")]))
        w.set_cues(self.original, revision=8)
        self.assertFalse(self.b.model.rowCount())
        self.assertTrue(self.b.expired)
        self.assertFalse(self.requests)


if __name__ == "__main__":
    unittest.main(verbosity=2)
