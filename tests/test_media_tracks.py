# -*- coding: utf-8 -*-
"""多轨编辑的实际控件交互、宿主确认和旧版本撤回。"""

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
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaTrack, MediaClip, MediaSequence
from demo.manual.examples.media import media_timeline


def sequence():
    return MediaSequence(60, (MediaTrack("a", story=True), MediaTrack("b", dynamic=True)),
                         (MediaClip("l", "a", 0, 300), MediaClip("r", "a", 300, 200),
                          MediaClip("x", "b", 10, 110, owner="l", pin=12)))


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.t = t = MediaTimeline(overview=False)
        t.resize(860, 568)
        t.set_sequence(sequence())
        t.show()
        QTest.qWait(64)
        self.v = t.viewport()
        self.g = self.v.lanes
        self.addCleanup(t.deleteLater)
        self.addCleanup(t.close)

    def drag(self, release=True):
        t, v = self.t, self.v
        first = self.g.hits[0][0].center().toPoint()
        second = QPoint(round(self.g.x(430)), first.y())
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, first)
        QTest.mouseMove(v, second)
        QTest.qWait(65)
        if release:
            QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, second)
        return second

    def test_gesture_and_revision(self):
        t = self.t
        edited, preview = [], []
        t.edit_requested.connect(edited.append)
        t.edit_previewed.connect(preview.append)
        self.assertFalse(t.edit_policy().follow or t.edit_policy().magnetic or t.edit_policy().snap)
        t.set_magnetic_enabled(True)
        t.set_follow_connections(True)
        t.set_snap_policy(True)
        self.drag()
        self.assertTrue(preview)
        self.assertEqual(len(edited), 1)
        self.assertEqual(edited[0].gesture_id, preview[0].gesture_id)
        self.assertEqual(t.sequence().clip_map["x"].start, 10)
        edit = edited[0]
        self.assertEqual(edit.after.clip_map["x"].start, 210)
        self.assertFalse(t.set_sequence(edit.after, operation_id="old"))
        self.assertTrue(t.set_sequence(edit.after, operation_id=edit.operation_id))
        self.assertFalse(t.set_sequence(edit.before))
        self.assertIsNone(t.request_edit("move", "l", delta=0))
        self.assertEqual(t.selected_clip(), "l")

    def test_conflicts_and_late_release(self):
        t = self.t
        edited, errors = [], []
        t.edit_requested.connect(edited.append)
        t.edit_rejected.connect(lambda error, msg: errors.append(error.code))
        self.drag()
        self.assertEqual(errors[-1], "overlap")
        t.set_magnetic_enabled(True)
        end = self.drag(False)
        self.assertTrue(t.set_sequence(t.sequence().restored(3)))
        QTest.mouseRelease(self.v, Qt.LeftButton, Qt.NoModifier, end)
        self.assertEqual(edited, [])
        self.assertIsNone(self.g.ghost)
        self.assertEqual(t.sequence().revision, 3)
        t.set_sequence(t.sequence(), readonly=True)
        self.drag()
        self.assertFalse(edited)

    def test_view_policy_and_markers(self):
        before = self.t.sequence()
        self.t.set_connections_visible(False)
        self.t.set_track_collapsed("b", True)
        QTest.qWait(45)
        self.assertEqual(len(self.g.hits), 2)
        self.assertEqual(self.g.handles, [])
        self.assertIs(self.t.sequence(), before)
        self.t.set_position(90)
        issued = []
        self.t.edit_requested.connect(issued.append)
        QTest.keyClick(self.v, Qt.Key_M)
        self.assertEqual(len(issued), 0)
        self.t._tools._mark.click()
        self.assertEqual(len(issued), 1)
        e = issued[0]
        self.assertTrue(self.t.set_sequence(e.after, operation_id=e.operation_id))
        self.assertEqual(self.t.sequence().markers[0].position, 90)
        self.assertEqual(self.t.position(), 90)
        self.assertEqual(self.v.render_stats()["backend"], "raster" if APP.platformName() in ("offscreen", "minimal") else "canvas")

    def test_full_demo_split(self):
        e = media_timeline()
        self.addCleanup(e.deleteLater)
        v = e.timeline
        self.assertEqual(len(v._tools.index.lanes), 9)
        e.split()
        new = v.selected_clip()
        self.assertNotEqual(new, "C2")
        e.later()
        self.assertEqual(v.sequence().clip_map[new].start, 600)
        self.assertEqual(v.sequence().marker_at("wind"), (600, True))
        self.assertEqual(len(v._tools.index.lanes), 12)
        self.assertEqual(len(e.past), 2)
        e.undo()
        self.assertEqual(v.sequence().marker_at("wind"), (420, True))
        e.redo()
        self.assertEqual(v.sequence().marker_at("wind"), (600, True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
