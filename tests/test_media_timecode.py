# -*- coding: utf-8 -*-
"""时码制式、非零起点和符号只影响媒体读数，不改变帧位置与呈现时刻。"""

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
from InstructionX_UIKit.media import FrameClock


class Numbering(unittest.TestCase):
    def test_whole_minute_and_ten_minutes(self):
        for multiplier in (1, 2, 4):
            clock = FrameClock(Fraction(30000*multiplier, 1001), drop_frame=True)
            for frame, expected in ((0, "00:00:00;00"),
                                    (1800*multiplier-1, f"00:00:59;{30*multiplier-1}"),
                                    (1800*multiplier, f"00:01:00;0{2*multiplier}"),
                                    (17982*multiplier-1, f"00:09:59;{30*multiplier-1}"),
                                    (17982*multiplier, "00:10:00;00"),
                                    (107892*multiplier, "01:00:00;00"),
                                    (107892*multiplier*35, "35:00:00;00")):
                if multiplier == 4:
                    hms, index = expected.split(";")
                    expected = f"{hms};{int(index):03d}"
                self.assertEqual(clock.timecode(frame), expected)
                if frame:
                    self.assertEqual(clock.timecode(-frame), "-"+expected)
                self.assertEqual(clock.frame_at(clock.at(frame)), frame)

    def test_each_minute_for_two_hours(self):
        for k in (1, 2):
            clock = FrameClock(Fraction(30000*k, 1001), drop_frame=True)
            current = 0
            for minute in range(121):
                skip = 2*k if minute % 10 else 0
                stem = f"{minute//60:02d}:{minute%60:02d}"
                self.assertEqual(clock.timecode(current), f"{stem}:00;{skip:02d}")
                current += 1800*k-skip
                self.assertEqual(clock.timecode(current-1), f"{stem}:59;{30*k-1:02d}")

    def test_non_drop_default(self):
        ordinary = FrameClock(Fraction(30000, 1001))
        self.assertEqual(ordinary.timecode(1800), "00:01:00:00")
        self.assertEqual(FrameClock(24, offset=-24).timecode(23), "-00:00:00:01")
        self.assertEqual(FrameClock(24, offset=-24).at(23), Fraction(23, 24))
        times = (0, .018, .053)
        self.assertEqual(FrameClock(60, times, offset=3600).at(2), Fraction(53, 1000))
        for bad in (24, 25, 30, 60, 29.97, Fraction(24000, 1001)):
            with self.assertRaises(ValueError):
                FrameClock(bad, drop_frame=True)
        with self.assertRaises(ValueError):
            FrameClock(24, offset=True)

    def test_ruler_frames_and_samples(self):
        v = MediaTimeline()
        self.addCleanup(v.close)
        r = Fraction(30000, 1001)
        self.assertTrue(v.set_timebase(r, offset=1799, drop_frame=True, sample_rate=48000))
        v.set_bounds(0, 12)
        v.set_position(1)
        self.assertEqual(v._format(v.presented_pts()), "00:01:00;02")
        self.assertNotIn("非丢帧", v._rate.text())
        v.display_unit("frames")
        self.assertEqual(v._format(v.presented_pts()), "1")
        v.display_unit("samples")
        self.assertEqual(v._format(v.presented_pts()), "1601")
        self.assertEqual(v.position(), 1)
        self.assertEqual(v.presented_pts(), 1/r)
        self.assertFalse(v.set_timebase(60, drop_frame=True))

    def test_transport_labels(self):
        t = MediaTransport()
        self.addCleanup(t.close)
        t.set_state(length=101, frame_rate=Fraction(30000, 1001), position=1,
                    offset=1799, drop_frame=True)
        self.assertEqual(t._first.text(), "00:00:59;29")
        self.assertEqual(t._time.text(), "00:01:00;02")
        self.assertEqual(t._duration.text(), "00:01:03;12")
        self.assertEqual(t.presented_pts(), Fraction(1001, 30000))
        self.assertNotIn("非丢帧", t._fps.text())
        cmd = t.request("seek", 4)
        self.assertIn("00:01:00;05", t._note.text())
        self.assertEqual(cmd.value, 4)
        self.assertTrue(t.acknowledge(cmd, frame=4))
        self.assertEqual(t.position(), 4)
        t.set_state(length=1920, frame_rate=60, position=756)
        self.assertEqual(t._time.text(), "00:00:12:36")
        self.assertIn("非丢帧", t._fps.text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
