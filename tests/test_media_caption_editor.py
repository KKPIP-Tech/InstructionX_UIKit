# -*- coding: utf-8 -*-
"""字幕轨和校对表联动。"""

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
from PySide6.QtGui import QInputMethodEvent, QTextCursor
from InstructionX_UIKit.components import CaptionEditor
from InstructionX_UIKit.media import CaptionCue, CaptionPolicy


class Editor(unittest.TestCase):
    def setUp(self):
        w = self.w = CaptionEditor()
        self.cues = (CaptionCue("a", "zh", 240, 600, "第一句", pair="p"),
                     CaptionCue("b", "zh", 600, 792, "第二句"),
                     CaptionCue("c", "zh", 780, 840, "末句"),
                     CaptionCue("ae", "en", 240, 600, "First", pair="p"))
        w.set_policy(CaptionPolicy(min_frames=30))
        w.set_cues(self.cues, frame_rate=60, revision=2, reset=True)
        w.set_locale("zh")
        w.set_window(0, 960)
        self.requests, self.seeks = [], []
        w.cue_edit_requested.connect(self.requests.append)
        w.seek_requested.connect(lambda *args: self.seeks.append(args))
        w.resize(960, 560)
        w.show()
        QTest.qWait(65)
        self.addCleanup(w.close)

    def test_seek_and_hidden_neighbor(self):
        w = self.w
        w.set_review_mode(True)
        w.set_playhead(599)
        self.assertEqual([c.id for c in w.active_cues()], ["a"])
        w.set_playhead(600)
        self.assertEqual(w.active_cues(), (self.cues[1],))
        self.assertEqual(w.selected().id, "a")
        self.assertFalse(self.seeks)
        w.next_issue()
        self.assertEqual(self.seeks, [("b", 600, "issue")])
        w._query.setText("第二")
        self.assertEqual(w._model.rowCount(), 1)
        w._buttons["cueAlign"].click()
        self.assertEqual(len(self.requests), 1)
        e = self.requests[0]
        self.assertTrue(w.set_cues(e.after, operation_id=e.operation_id, revision=3))
        self.assertEqual(w.selected().end, 780)
        self.assertFalse(w.track().problems)
        w.set_playhead(840)
        self.assertFalse(w.active_cues())
        self.assertEqual(w.selected().id, "b")
        self.assertEqual(len(self.seeks), 1)

    def test_compose_draft_and_reorder(self):
        w = self.w
        w.set_playhead(400)
        w._body.setFocus()
        w._body.setPlainText("本地草稿")
        w._body.moveCursor(QTextCursor.End)
        APP.sendEvent(w._body, QInputMethodEvent("ni", []))
        self.assertTrue(w.is_composing())
        self.assertFalse(w._save())
        self.assertFalse(w.select_cue("b", notify=True))
        self.assertFalse(self.requests)
        self.assertFalse(self.seeks)
        w.set_playhead(601)
        self.assertEqual(w._body.textCursor().position(), 4)
        APP.sendEvent(w._body, QInputMethodEvent("", []))
        self.assertFalse(w.is_composing())
        w.set_cues((replace(self.cues[0].shifted(180), text="来自宿主"), *self.cues[1:]), revision=3)
        self.assertEqual(w.selected().id, "a")
        self.assertEqual(w._start.text(), "420")
        self.assertEqual(w._end.text(), "780")
        self.assertEqual(w._body.toPlainText(), "本地草稿")
        self.assertIn("来自宿主", w._status.text())
        w.reload()
        self.assertEqual(w._body.toPlainText(), "来自宿主")

    def test_drag_overlap_snap_and_confirm(self):
        w = self.w
        w.set_cues(self.cues[:2], frame_rate=60, revision=3, reset=True)
        w.set_window(0, 960)
        v = w.viewport()
        w.grab()
        QTest.qWait(70)
        problems = []
        w.conflict_found.connect(problems.append)
        start = QPoint(round(v.x(600))-4, 76)

        def drag(delta):
            target = start+QPoint(round(delta*(v.width()-12)/960), 0)
            QTest.mousePress(v, Qt.LeftButton, pos=start)
            QTest.mouseMove(v, target)
            QTest.mouseRelease(v, Qt.LeftButton, pos=target)

        drag(12)
        self.assertFalse(self.requests)
        self.assertEqual(problems[-1][0].actual, 12)
        w.set_speech([.4, .3], 0, 960, edges=[569], tolerance=4, source_revision=8)
        drag(-28)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].context["snap"], 569)
        self.assertEqual(self.requests[0].context["source_revision"], 8)
        self.assertFalse(problems[-1])
        self.assertTrue(w.reject_edit(self.requests[0].operation_id, "已恢复"))
        self.assertEqual(w.selected().end, 600)
        w.set_speech([], 0, 960, connected=False)
        self.assertFalse(v.edges)

    def test_pair_and_read_only(self):
        w = self.w
        w.set_locale("zh", second="en", linked=True)
        w.set_playhead(300)
        self.assertEqual([c.id for c in w.active_cues()], ["a", "ae"])
        w._end.setText("560")
        w._save()
        self.assertEqual(set(self.requests[0].targets), {"a", "ae"})
        w.set_cues([replace(self.cues[0], locked=True)], revision=6, reset=True)
        self.assertTrue(w._body.isReadOnly())
        w.set_cues([], revision=7)
        self.assertIsNone(w.selected())
        self.assertFalse(w.active_cues())



if __name__ == "__main__":
    unittest.main(verbosity=2)
