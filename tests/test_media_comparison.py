# -*- coding: utf-8 -*-
"""比较模式、时域与两张纹理的有效采样。"""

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
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import (
    ComparisonFrame, ComparisonMapping, MediaFrame, MediaTransform, NV12, linear_difference,
)


def sample(color, name, width=3840):
    image = QImage(128, 72, QImage.Format_RGBA8888)
    image.fill(color)
    return ComparisonFrame(MediaFrame(image, name, 4, pts=1, source_size=(width, width*9//16)),
                           name, "linear", "common")


class Compare(unittest.TestCase):
    def setUp(self):
        self.a = sample(Qt.red, "a")
        self.b = sample(Qt.blue, "b", 1920)

    def test_exact_mapping(self):
        a = replace(self.a, frame=replace(self.a.frame, source_size=(568, 320), crop=None))
        m = ComparisonMapping((a, self.b), (600, 320), split=.44)
        self.assertAlmostEqual(m.divider, 265.92)
        self.assertEqual(round(m.divider), 266)
        self.assertEqual(ComparisonMapping((a, self.b), (600, 320)).divider, 300)
        m = ComparisonMapping((self.a, self.b), (960, 540), mode="side_by_side")
        self.assertEqual(m.hit(240, 270).pixel, (1920, 1080))
        self.assertEqual(m.hit(720, 270).pixel, (960, 540))
        self.assertEqual(m.hit(240, 270).uv, m.hit(720, 270).uv)
        self.assertEqual(m.hit(720, 270).side, "B")
        self.assertEqual(ComparisonMapping((a, self.b), (600, 320), split=-3).hit(300, 160).side, "B")
        with self.assertRaises(ValueError):
            ComparisonMapping((a, self.b), (600, 320), split=float("nan"))

    def test_diff_guards_and_linear_samples(self):
        def diff(b):
            return ComparisonMapping((self.a, b), (720, 405), mode="difference")
        for b, reason in ((None, "missingPair"), (replace(self.b, transfer=""), "pairTransfer"),
                          (replace(self.b, space=""), "pairSpace"), (replace(self.b, project_time=8), "pairTime"),
                          (replace(self.b, transform=MediaTransform((0, 0, 1920, 1080),
                                                                   (1, 0, 0, 1, 3000, 0))), "pairOverlap")):
            self.assertEqual(diff(b).reason, reason)
            self.assertIsNone(diff(b).hit(360, 202))
        self.assertEqual(diff(self.a).color_at(360, 202), (0, 0, 0))
        self.assertEqual(diff(self.b).color_at(360, 202), (1, 0, 1))
        self.assertEqual(tuple(linear_difference((.125, .125, .125), (.25, .125, .125))), (.125, 0, 0))

    def test_surface_samples_and_pin(self):
        w = VideoViewer(controls=False)
        self.addCleanup(w.close)
        w.resize(640, 360)
        w.set_pair(self.a, self.b)
        w.show()

        def wait():
            for _ in range(200):
                QTest.qWait(12)
                if w._shown and w._shown.revision == w._revision:
                    return
            self.fail(str(w.render_stats()))

        def rgb(x):
            surface = w._picture.surface
            im = surface.grabFramebuffer() if real else surface.grab().toImage()
            return im.pixelColor(int(im.width()*x), im.height()//2).getRgb()[:3]

        real = APP.platformName() not in ("offscreen", "minimal")
        wait()
        if real:
            self.assertEqual(w.render_stats()["backend"], "rhi", w.render_stats())
        self.assertEqual(rgb(.25), (255, 0, 0))
        self.assertEqual(rgb(.75), (0, 0, 255))
        samples, changes, requests = [], [], []
        w.split_changed.connect(changes.append)
        w.sample_requested.connect(lambda side, hits: samples.append((side, hits)))
        w.reference_requested.connect(lambda *args: requests.append(args))
        v = w.viewport()
        QTest.mousePress(v, Qt.LeftButton, pos=QPoint(320, 180))
        QTest.mouseMove(v, QPoint(386, 180))
        QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(432, 180))
        wait()
        self.assertAlmostEqual(changes[-1], 432/640)
        self.assertFalse(samples)
        self.assertEqual(rgb(.6), (255, 0, 0))
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(550, 90))
        self.assertEqual(samples[0][0], "B")
        self.assertEqual(samples[0][1][0].source_id, "b")
        w.set_mode("difference")
        wait()
        self.assertEqual(rgb(.5), (255, 0, 255))
        QTest.mouseClick(v, Qt.LeftButton, pos=QPoint(300, 90))
        self.assertEqual(samples[-1][0], "AB")
        if real:
            self.assertEqual(w.render_stats()["uploads"], 2)
        w.pin_reference()
        w.set_pair(self.b, self.b)
        wait()
        self.assertEqual(rgb(.5), (255, 0, 255))
        self.assertTrue(w.pin_reference(False))
        self.assertEqual(len(requests), 1)
        self.assertFalse(w.set_pair(self.b, self.b, request_id="older"))
        self.assertTrue(w.set_pair(self.b, self.b, request_id=requests[0][0]))
        wait()
        self.assertEqual(rgb(.5), (0, 0, 0))
        w.set_pair(self.a, replace(self.b, transfer=""))
        wait()
        self.assertFalse(w.comparison().valid)
        w.set_mode("side_by_side")
        w.set_pair(None, self.b)
        wait()
        self.assertEqual(rgb(.75), (0, 0, 255))
        nv = NV12(64, 36, bytes([235])*64*36, bytes([128])*64*18)
        w.set_pair(self.a, MediaFrame(nv, "chroma"))
        wait()
        self.assertTrue(all(i >= 253 for i in rgb(.75)))
        if real:
            self.assertEqual(w.render_stats()["backend"], "rhi", w.render_stats())
        w.set_tool("pick")
        self.assertIsNone(w.comparison())



if __name__ == "__main__":
    unittest.main(verbosity=2)
