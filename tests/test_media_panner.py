# -*- coding: utf-8 -*-
"""空间声场的投影、组约束、候选、版本和写入时刻。"""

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
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import SpatialAudioPanner
from InstructionX_UIKit.media import (
    Channel, ChannelLayout, SoundObject, SoundProjection, EditConflict, move_sound_objects,
)


class SpatialAudio(unittest.TestCase):
    def setUp(self):
        self.v = v = SpatialAudioPanner()
        self.addCleanup(v.close)
        self.a, self.b = SoundObject("03", (.6, .44, .36), spread=.24, gain_db=-3), SoundObject("01", (-.4, -.1, 0))
        v.set_layout(ChannelLayout(3, (Channel(101, "C", "C", (0, 1, 0)), Channel(111, "LFE", "LFE"))))
        v.set_objects([self.a, self.b], 1)
        v.select(["03"])
        v.resize(810, 420)
        v.show()
        QTest.qWait(100)
        self.room = v.viewport()
        self.results = []
        v.position_requested.connect(self.results.append)

    def mouse(self, kind, point):
        point = QPointF(point)
        event = QMouseEvent(kind, point, self.room.mapToGlobal(point),
                            Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                            Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier)
        APP.sendEvent(self.room, event)

    def test_top_and_front(self):
        proj = SoundProjection()
        point = proj.unproject((328, 152.4), self.a.xyz, (244, 214), 140)
        for a, b in zip(self.a.xyz, point):
            self.assertAlmostEqual(a, b)
        v, room = self.v, self.room
        self.assertEqual([c.id for _, _, c in room._cache[1]], [101])
        v.set_projection("xz")
        v.set_projection("xy")
        self.assertEqual(v.objects()[0], self.a)
        v.set_projection("xz")
        start = room.to_screen(self.a.xyz).toPoint()
        QTest.mousePress(room, Qt.LeftButton, pos=start)
        QTest.mouseRelease(room, Qt.LeftButton, pos=start+QPoint(-24, -19))
        edit, = self.results
        self.assertEqual(edit.after[0].xyz[1], .44)
        self.assertEqual((edit.after[0].spread, edit.after[0].gain_db), (.24, -3))
        self.assertTrue(v.reject_edit(edit.operation_id, "撤回"))
        self.assertEqual(v.display_objects()[0], self.a)

    def test_height_and_write_time(self):
        self.assertAlmostEqual((330-251.16)/(330-111), .36)
        v, room = self.v, self.room
        v.select(["01"])
        v.set_automation(180, write=True)
        *_, axis, top, bottom = room.geometry_map()
        self.mouse(QEvent.MouseButtonPress, QPointF(axis, bottom))
        self.mouse(QEvent.MouseMove, QPointF(axis, bottom-(bottom-top)*.36))
        self.assertAlmostEqual(v.display_objects()[1].xyz[2], .36)
        v.set_automation(213, write=True)
        self.mouse(QEvent.MouseButtonRelease, QPointF(axis, top-10))
        edit, = self.results
        self.assertEqual(edit.after[0].xyz, (-.4, -.1, 1.))
        self.assertEqual(edit.context["frame"], 180)
        self.assertEqual(edit.context["layout"], 3)
        self.assertTrue(v.set_objects([self.a, edit.after[0]], 2, operation_id=edit.operation_id))

    def test_intersection_and_locks(self):
        a = replace(self.a, xyz=(.8, .2, .36))
        first, second = move_sound_objects((a, self.b), (.5, 0, 0))
        self.assertEqual(first.xyz[0], 1.)
        self.assertAlmostEqual(second.xyz[0], -.2)
        self.assertAlmostEqual(first.xyz[0]-second.xyz[0], 1.2)
        v = self.v
        v.set_objects([a, replace(self.b, locked=True)], 2)
        v.select(["03", "01"])
        self.assertFalse(v._home.isEnabled())
        v.center_selected()
        self.assertFalse(self.results)

    def test_conflict_removed_at_frame(self):
        v, room = self.v, self.room
        v.set_automation(180, write=True)
        start = room.to_screen(self.a.xyz)
        self.mouse(QEvent.MouseButtonPress, start)
        self.mouse(QEvent.MouseMove, start+QPointF(-28, 7))
        self.assertIsNotNone(v._session.draft)
        v.set_layout(ChannelLayout(4, ()))
        v.set_objects([self.b], 2)
        self.mouse(QEvent.MouseButtonRelease, start+QPointF(-30, 10))
        self.assertFalse(self.results)
        self.assertIsNone(v._session.draft)
        self.assertEqual(v.selection(), ((), None))
        self.assertEqual(v.display_objects(), (self.b,))

    def test_overlap_and_capture(self):
        v, room = self.v, self.room
        point = room.to_screen(self.a.xyz)
        self.mouse(QEvent.MouseButtonPress, point)
        self.mouse(QEvent.MouseMove, point-QPointF(16, 14))
        APP.sendEvent(room, QEvent(QEvent.UngrabMouse))
        self.mouse(QEvent.MouseButtonRelease, point)
        self.assertFalse(self.results)
        self.assertEqual(v.display_objects(), (self.a, self.b))
        b = replace(self.b, xyz=self.a.xyz)
        v.set_objects([self.a, b], 2)
        QTest.qWait(90)
        self.assertEqual(room.candidates(point), ("01", "03"))
        with self.assertRaises(EditConflict):
            v.set_objects([self.a, self.a], 3)
        self.assertEqual(v.objects(), (self.a, b))

    def test_perspective(self):
        for plane in ("xy", "xz", "yz"):
            m = SoundProjection("perspective", plane)
            args = ((300, 230), 134)
            projected = m.project(self.a.xyz, *args)
            hit = m.unproject(projected, self.a.xyz, *args)
            for a, b in zip(self.a.xyz, hit):
                self.assertAlmostEqual(a, b)
        bad = SoundProjection("perspective", "xy", 0)
        self.assertIsNone(bad.unproject((0, 0), (.1, .6, .5), (0, 0), 100))
        self.assertFalse(self.results)


if __name__ == "__main__":
    unittest.main(verbosity=2)
