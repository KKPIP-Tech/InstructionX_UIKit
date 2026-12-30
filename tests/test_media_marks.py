# -*- coding: utf-8 -*-
"""同帧批注聚合、独立列表选择和跨区间操作。"""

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

from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaClip, MediaMarker, MediaTrack, MediaSequence


class MarkTests(unittest.TestCase):
    def setUp(self):
        t = self.t = MediaTimeline(overview=False)
        t.set_sequence(MediaSequence(60, (MediaTrack("v", story=True),),
                       (MediaClip("c", "v", 50, 200, source_in=20),),
                       tuple(MediaMarker(str(n), 90, "复核"+str(n), done=n < 30) for n in range(100))))
        t.set_review_visible(True)
        t.resize(912, 802)
        t.show()
        QTest.qWait(35)
        self.addCleanup(t.deleteLater)
        self.addCleanup(t.close)
        self.edits = []
        t.edit_requested.connect(self.confirm)

    def confirm(self, edit):
        self.edits.append(edit)
        self.t.set_sequence(edit.after, operation_id=edit.operation_id)

    def test_cluster_and_filter(self):
        t = self.t
        self.assertEqual(len(t.visible_markers()), 100)
        self.assertEqual(len(t.set_marker_filter(done=False)), 70)
        self.assertEqual(len(t.set_marker_filter()), 100)
        v = t.viewport()
        QTest.qWait(32)
        r = t._review
        self.assertEqual(len(r.hits), 1)
        QTest.mouseClick(v, Qt.LeftButton, Qt.NoModifier, r.hits[0][0].center().toPoint())
        self.assertIsNone(r.current)
        self.assertEqual(len(r.cluster), 100)
        for n in range(100):
            self.assertTrue(t.select_marker(str(n)))
        self.assertFalse(self.edits)
        self.assertEqual(t.position(), 0)

    def test_rebind_and_jump(self):
        t = self.t
        t.select_clip("c")
        t.select_marker("42")
        r = t._review
        r.link.setCurrentIndex(2)
        r.done.setChecked(True)
        r.note.setText("已执行")
        r.save.click()
        self.assertEqual(len(self.edits), 1)
        mark = t.sequence().marker_map["42"]
        self.assertEqual((mark.owner, mark.position, mark.note, mark.done), ("c", 60, "已执行", True))
        jumps = []
        t.jump_requested.connect(lambda *args: jumps.append(args))
        r.jump.click()
        self.assertEqual(jumps, [("42", 90, 1)])
        self.assertEqual(t.position(), 0)
        r.remove.click()
        self.assertNotIn("42", t.visible_markers())
        self.assertIsNotNone(r.current)
        t.add_marker("空隙", frame=2, owner="c")
        self.assertEqual(len(self.edits), 2)

    def test_drag_interval(self):
        v = self.t.viewport()
        y = v.top()+30
        p, q = [QPoint(round(v.lanes.x(f)), y) for f in (120, 180)]
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, p)
        QTest.mouseMove(v, q)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, q)
        self.assertEqual(len(self.edits), 1)
        self.assertAlmostEqual(self.t.sequence().markers[-1].duration, 60, delta=1)
        self.assertEqual(len(self.t.sequence().markers), 101)

    def test_no_global_key(self):
        t = self.t
        QTest.keyClick(t.viewport(), Qt.Key_M)
        t._review.query.setFocus()
        QTest.keyClick(t._review.query, Qt.Key_M)
        self.assertFalse(self.edits)
        t._tools._mark.click()
        self.assertEqual(len(self.edits), 1)
        self.assertEqual(len(t.sequence().markers), 101)


if __name__ == "__main__":
    unittest.main(verbosity=2)
