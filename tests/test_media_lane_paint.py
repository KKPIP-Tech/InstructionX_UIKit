# -*- coding: utf-8 -*-
"""连续缩放后逐项核对时间轴的命中、裁剪和实际片段填充。"""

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
from _media_wait import until
from InstructionX_UIKit import T
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaTrack, MediaSequence, MediaClip, MediaMarker


class LanePaint(unittest.TestCase):
    def setUp(self):
        self.v = v = MediaTimeline(controls=False)
        self.addCleanup(v.close)
        tracks = (MediaTrack("a", story=True), MediaTrack("b", kind="audio"), MediaTrack("c", overlap=True))
        clips = tuple(MediaClip(f"{t.id}{i}", t.id, i*100, 100, online=i != 4)
                      for t in tracks for i in range(18))
        extra = MediaClip("top", "c", 250, 235, z_order=5)
        self.s = MediaSequence(Fraction(30000, 1001), tracks, (extra, *clips), (MediaMarker("x", 221),))
        v.set_sequence(self.s)
        v.set_overview([0, .2, .3, 1]*1300)
        v.resize(925, 472)
        v.show()
        self.area = v.viewport()
        self.real = APP.platformName() not in ("offscreen", "minimal")
        until(lambda: self.area.render_stats()["draws"] > 0, 8)

    def snap(self, change):
        before = self.area.render_stats()["draws"]
        change()
        until(lambda: self.area.render_stats()["draws"] > before, 7)
        APP.processEvents()
        if self.real:
            self.assertEqual(self.area.render_stats()["backend"], "canvas", self.area.render_stats())
            return self.area._canvas.grabFramebuffer().copy()
        return self.area.grab().toImage()

    def test_clips(self):
        self.v.select_clip("a3")
        for first, stop in ((185, 560), (180, 971), (199, 477)):
            image = self.snap(lambda: self.v.set_window(first/self.s.frame_rate, stop/self.s.frame_rate))
            self.assertFalse(image.isNull())
            sx, sy = image.width()/self.area.width(), image.height()/self.area.height()
            items = self.area.lanes.hits
            self.assertEqual(items[-1][1].id, "top")
            painted = 0
            for r, c in items:
                self.assertAlmostEqual(r.left(), self.area.x(c.start/self.s.frame_rate), places=5)
                self.assertAlmostEqual(r.right(), self.area.x(c.end/self.s.frame_rate), places=5)
                if c.id not in ("a2", "a3", "a4", "b3"):
                    continue
                self.assertEqual(self.area.frame_at(r.center().x()), c.start+50)
                self.assertEqual(self.area.frame_at(r.center().x()-1e-5), c.start+49)
                color = image.pixelColor(round(sx*r.center().x()), round(sy*(r.top()+8)))
                kind = "danger" if c.id == "a4" else "success" if c.id == "b3" else "primary"
                expected = QColor(T("color."+kind+".subtle"))
                self.assertLessEqual(max(abs(x-y) for x, y in zip(color.getRgb(), expected.getRgb())), 3,
                                     (c.id, color.name(), expected.name()))
                painted += 1
            self.assertEqual(painted, 4)
            self.assertEqual([key for _, key in self.area.lanes.marks], ["x"])
            self.assertAlmostEqual(self.area.lanes.marks[0][0].center().x(), self.area.lanes.x(221))

    def test_overview(self):
        flat = self.snap(lambda: self.v.set_overview([0]*5200))
        bars = self.snap(lambda: self.v.set_overview([1]*5200))
        self.assertNotEqual(flat, bars)
        self.snap(lambda: self.v.set_track_collapsed("b", True))
        self.assertFalse(any(c.track_id == "b" for _, c in self.area.lanes.hits))
        self.snap(lambda: self.v.set_track_collapsed("b", False))
        self.assertTrue(any(c.track_id == "b" for _, c in self.area.lanes.hits))


if __name__ == "__main__":
    unittest.main(verbosity=2)
