# -*- coding: utf-8 -*-
"""独立播放条和标尺即使请求参数相同也只能接收自己的回执。"""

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

    def test_transport_isolation(self):
        a, b = self.transport(), self.transport()
        first, second = a.request("seek", 75), b.request("seek", 75)
        self.assertFalse(a.acknowledge(second, frame=71))
        self.assertNotEqual(first, second)
        self.assertEqual(a.position(), 8)
        self.assertTrue(a.acknowledge(replace(first), frame=74))
        self.assertTrue(b.acknowledge(second, frame=75))

    def test_ruler_and_bar_are_different_senders(self):
        a, b = self.transport(), self.timeline()
        first, second = a.request("seek", 75), b.request_seek(75)
        self.assertFalse(b.set_position(71, request=first))
        self.assertFalse(a.acknowledge(second, frame=71))
        self.assertTrue(b.set_position(75, request=second))
        self.assertTrue(a.acknowledge(first, frame=75))

    def test_ruler_reject_different_senders(self):
        a, b = self.timeline(), self.timeline()
        first, second = a.request_loop((30, 75)), b.request_loop((30, 75))
        self.assertFalse(a.reject(second, "旧视图已关闭"))
        self.assertFalse(b.set_loop((34, 74), request=first))
        self.assertTrue(a.set_loop((30, 75), request=first))
        self.assertTrue(b.set_loop((30, 75), request=second))

    def test_group_does_not_override_sender(self):
        a, b = self.transport(playback_id="program"), self.transport(playback_id="program")
        cmd = a.request("step", 1)
        other = b.request("step", 1)
        self.assertEqual(cmd.playback_id, "program")
        self.assertNotEqual(cmd.sender_id, other.sender_id)
        self.assertEqual(a.sender_id(), cmd.sender_id)
        self.assertEqual(a.playback_id(), cmd.playback_id)
        self.assertFalse(a.acknowledge(other, frame=9))
        self.assertTrue(a.acknowledge(cmd, frame=9))

    def test_position_reports(self):
        a, b = self.transport(playback_id="program"), self.timeline(playback_id="program")
        for clock in (a, b):
            self.assertFalse(clock.set_position(64, playback_id="source", epoch=7))
            self.assertEqual(clock.position(), 8)
            self.assertTrue(clock.set_position(64, playback_id="program", epoch=7))
            self.assertEqual(clock.position(), 64)
        cmd = a.request("seek", 72)
        a.set_state(length=200, frame_rate=30, position=8, epoch=8, playback_id="source")
        self.assertFalse(a.acknowledge(cmd, frame=72))
        self.assertFalse(a.set_position(2, playback_id="program"))
        self.assertEqual(a.request("play").playback_id, "source")
        self.assertEqual(cmd.sender_id, a.sender_id())
        self.assertEqual(b.playback_id(), "program")
        self.assertEqual(b.request_seek(7).sender_id, b.sender_id())
        b.set_timebase(60)
        self.assertEqual(b.request_seek(9).playback_id, "program")

    def test_invalid_identifiers_do_not_consume_receipts(self):
        a = self.transport(playback_id="program")
        cmd = a.request("play")
        with self.assertRaises(ValueError):
            a.set_state(length=60, frame_rate=60, playback_id="   ")
        self.assertFalse(a.acknowledge(replace(cmd, sender_id="other")))
        self.assertTrue(a.acknowledge(cmd, playing=True))
        self.assertTrue(a.is_playing())


if __name__ == "__main__":
    unittest.main(verbosity=2)
