# -*- coding: utf-8 -*-
"""检验源坐标、代理变换、时间域和分数帧率。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fractions import Fraction as F

from PySide6.QtGui import QImage
from InstructionX_UIKit.media import MediaFrame, MediaMapping, MediaView, MediaSpan, MediaTime


def frame(**options):
    image = QImage(384, 216, QImage.Format_RGBA8888)
    image.fill(0)
    return MediaFrame(image, "coast", 756, F(756, 60), source_size=(3840, 2160), **options)


class MediaGeometryTests(unittest.TestCase):
    def test_m01_1_2(self):
        for dpr in (1, 1.25, 1.5, 2):
            m = MediaMapping(frame(), (960, 600), dpr=dpr)
            c = m.hit(480, 300)
            self.assertEqual(c.pixel, (1920, 1080))
            self.assertEqual(c.uv, (0.5, 0.5))
            self.assertEqual(c.pts, F(63, 5))
            self.assertEqual(m.hit(480, 30).pixel, (1920, 0))
            for x, y in ((480, 29), (480, 570), (960, 30), (-1, 31)):
                self.assertIsNone(m.hit(x, y))

    def test_m01_4(self):
        m = MediaMapping(frame(crop=(500, 196, 3072, 1728)), (960, 600))
        self.assertEqual(m.hit(480, 300).pixel, (2036, 1060))
        self.assertEqual(m.project(2036, 1060), (480, 300))

    def test_rotation_mirror_and_sar(self):
        for rotation in (0, 90, 180, 270):
            for mx in (True, False):
                for my in (True, False):
                    f = frame(sar=F(4, 3), rotation=rotation, mirror_x=mx, mirror_y=my)
                    m = MediaMapping(f, (800, 600), MediaView("cover", 1.24, (22, -18)))
                    hit = m.hit(*m.project(1910.1, 1000.9))
                    self.assertEqual(hit.pixel, (1910, 1000))
                    self.assertIsNone(m.hit(0, -1))
        self.assertEqual(MediaMapping(frame(rotation=90), (216, 384)).project(100, 160), (200, 10))

    def test_original_dpr_and_invalid(self):
        m = MediaMapping(frame(), (960, 600), MediaView("native"), dpr=2)
        self.assertEqual(m.hit(481, 300).pixel, (1922, 1080))
        m = MediaMapping(frame(), (960, 600), MediaView(transform=(0, 0, 0, 0, 0, 0)))
        self.assertIsNone(m.hit(480, 300))
        with self.assertRaises(ValueError):
            frame(crop=(40, 90, 3801, 1))
        with self.assertRaises(ValueError):
            MediaView(zoom=float("nan"))

    def test_fractional_time(self):
        t = MediaTime.from_frames(30000, F(30000, 1001))
        self.assertEqual(t.seconds, 1001)
        self.assertEqual(t.frame_at(48000), 48048000)
        s = MediaSpan(MediaTime(-1, 1, 60), t)
        self.assertIn(s.start, s)
        self.assertNotIn(t, s)
        self.assertNotIn(MediaTime(0, domain="source"), s)
        self.assertEqual(s.start.frame_at(30), -1)
        with self.assertRaises(ValueError):
            MediaTime.from_frames(10, -2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
