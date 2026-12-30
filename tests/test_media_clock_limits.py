# -*- coding: utf-8 -*-
"""正在等待回执时变更可回看区间、可用动作、时间戳和速率。"""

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


from fractions import Fraction
from InstructionX_UIKit.components import MediaTimeline, MediaTransport


class ClockReceipts(unittest.TestCase):
    def transport(self, **kw):
        t = MediaTransport()
        self.addCleanup(t.close)
        self.assertTrue(t.set_state(length=200, frame_rate=30, position=8, epoch=7, **kw))
        return t

    def timeline(self, **kw):
        t = MediaTimeline()
        self.addCleanup(t.close)
        self.assertTrue(t.set_timebase(30, epoch=7, **kw))
        t.set_bounds(0, 6)
        t.set_position(8)
        return t

    def test_receipt_without_frame_keeps_actual_pts(self):
        a = self.transport()
        a.set_position(9, pts=Fraction(7, 20))
        cmd = a.request("pause")
        self.assertTrue(a.acknowledge(cmd, playing=False))
        self.assertEqual(a.presented_pts(), Fraction(7, 20))

    def test_invalid_timestamp_does_not_consume_request(self):
        a = self.transport()
        cmd = a.request("seek", 19)
        self.assertFalse(a.acknowledge(cmd, frame=19, pts=float("nan")))
        self.assertEqual(a.position(), 8)
        self.assertTrue(a.acknowledge(cmd, frame=19, pts=Fraction(19, 30)))
        self.assertEqual(a.presented_pts(), Fraction(19, 30))

    def test_stale_transport_does_not_rewind_a_newer_position(self):
        a = self.transport()
        play = a.request("play")
        jump = a.request("seek", 151)
        self.assertTrue(a.acknowledge(jump, frame=149, playing=False))
        self.assertFalse(a.acknowledge(play, frame=9, playing=True))
        self.assertEqual(a.position(), 149)
        self.assertFalse(a.is_playing())

    def test_progress_and_speed_use_independent_commands(self):
        a = self.transport()
        jump = a.request("seek", 151)
        speed = a.request("speed", 2)
        self.assertTrue(a.acknowledge(speed))
        self.assertTrue(a.acknowledge(jump, frame=150))
        self.assertEqual(a.position(), 150)

    def test_newer_play_state_without_position_preserves_seek(self):
        a = self.transport()
        cmd = a.request("seek", 64)
        pause = a.request("pause")
        self.assertTrue(a.acknowledge(pause, playing=False))
        self.assertTrue(a.acknowledge(cmd, frame=65, playing=True))
        self.assertEqual(a.position(), 65)
        self.assertFalse(a.is_playing())

    def test_late_seek_does_not_override_buffering(self):
        a = self.transport()
        first = a.request("seek", 100)
        second = a.request("play")
        self.assertTrue(a.acknowledge(second, playing=True, status="buffering"))
        self.assertTrue(a.acknowledge(first, frame=99, playing=False))
        self.assertEqual(a.position(), 99)
        self.assertTrue(a.is_playing())
        self.assertEqual(a._status, "buffering")

    def test_out_of_scope_range(self):
        v = self.timeline()
        cmd = v.request_seek(160)
        loop = v.request_loop((125, 170))
        v.set_bounds(0, 3)
        self.assertFalse(v.set_position(160, request=cmd))
        self.assertFalse(v.set_loop((10, 60), request=loop))
        self.assertEqual(v.position(), 8)
        self.assertFalse(v._queue.pending)

    def test_in_range_after_extension(self):
        v = self.timeline()
        cmd = v.request_seek(30)
        v.set_bounds(0, 8)
        self.assertTrue(v.set_position(29, request=cmd))
        self.assertEqual(v.position(), 29)

    def test_drop_offline_requests(self):
        v = self.timeline()
        cmd = v.request_seek(74)
        v.set_bounds()
        self.assertFalse(v.set_position(74, request=cmd))
        self.assertEqual(v.position(), 8)
        self.assertFalse(v._queue.pending)

    def test_capability_revocation(self):
        t = self.transport()
        seek, mode = t.request("seek", 84), t.request("mode", "repeat")
        t.set_capabilities(["mode"])
        self.assertFalse(t.acknowledge(seek, frame=83))
        self.assertTrue(t.acknowledge(mode))
        self.assertEqual(t.mode(), "repeat")
        self.assertEqual(t.position(), 8)

    def test_invalid_timebase_drops_edit(self):
        t = self.timeline()
        cmd = t.request_seek(90)
        self.assertFalse(t.set_timebase(0))
        self.assertFalse(t.set_position(90, request=cmd))
        self.assertFalse(t._queue.pending)

    def test_speed_revocation(self):
        t = self.transport()
        cmd = t.request("speed", 2)
        t.set_speeds((1, 3))
        self.assertFalse(t.acknowledge(cmd))
        self.assertFalse(t._queue.pending)
        self.assertEqual(t._speed_view.currentIndex(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
