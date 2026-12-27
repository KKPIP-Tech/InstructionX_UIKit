# -*- coding: utf-8 -*-
"""单侧纹理丢失时保留另一侧视频、命中及原分隔位置。差值须等两侧都可用。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import ComparisonFrame, MediaFrame, VideoTexture

REAL = APP.platformName() not in ("offscreen", "minimal")


def sample(name, red, missing=False):
    img = QImage(144, 80, QImage.Format_RGBA8888)
    img.fill(QColor(red, 41, 14))
    photo = VideoTexture(144, 80, lambda *_: None) if missing else img
    return ComparisonFrame(MediaFrame(photo, name, red), transfer="linear", space="rgb")


class Partial(unittest.TestCase):
    def setUp(self):
        self.v = v = VideoViewer(controls=False)
        self.calls, self.drawn = [], []
        v.resize(640, 420)
        v.texture_requested.connect(lambda *args: self.calls.append(args[:2]))
        v.frame_drawn.connect(self.drawn.append)
        v.show()

    def tearDown(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def check(self, side, visible, red):
        x = .25 if side == "A" else .75
        v = self.v
        if REAL:
            self.assertEqual(v.render_stats()["backend"], "rhi", v.render_stats())
            pixels = v._picture.surface.grabFramebuffer().copy()
        else:
            pixels = v._picture.surface.grab().toImage()
        self.assertFalse(pixels.isNull())
        px = pixels.pixelColor(round(x*pixels.width()), pixels.height()//2)
        p = (v.viewport().width()*x, v.viewport().height()/2)
        hit = v.map_to_source(p)
        if visible:
            self.assertEqual(hit.side, side)
            self.assertEqual(hit.frame_id, red)
            self.assertLessEqual(abs(px.red()-red), 2)
            self.assertLessEqual(abs(px.green()-41), 2)
        else:
            self.assertIsNone(hit)
            self.assertGreater(abs(px.green()-41), 10)

    def test_missing_a_wipe(self):
        v = self.v
        a = sample("left", 142, True)
        b = sample("right", 109)
        v.set_pair(a, b)
        v.pin_reference()
        v.set_split(.42)
        until(lambda: self.calls)
        self.assertIs(v.displayed_frame, b.frame)
        self.assertIsNone(v.comparison().pair[0])
        self.check("A", False, 142)
        self.check("B", True, 109)
        other = sample("right", 83)
        v.set_pair(None, other)
        until(lambda: v.displayed_frame is other.frame)
        self.assertEqual(self.calls, [("A", a.frame)])
        self.check("B", True, 83)
        self.assertTrue(v.supply_texture("A", a.frame, sample("left", 142).frame.image))
        until(lambda: not v.render_stats()["unavailable"] and v._ready())
        self.check("A", True, 142)
        self.check("B", True, 83)
        self.assertTrue(v._compare.pinned)
        self.assertEqual(v.split(), .42)

    def test_missing_b_after_both_visible(self):
        a, b = sample("left", 135), sample("right", 187)
        v = self.v
        v.set_pair(a, b)
        v.set_mode("side_by_side")
        until(lambda: v._ready())
        self.check("B", True, 187)
        b = sample("right", 102, True)
        v.set_pair(a, b)
        until(lambda: self.calls)
        self.check("A", True, 135)
        self.check("B", False, 102)
        self.assertIs(v.displayed_frame, a.frame)
        self.assertTrue(v.supply_texture("B", b.frame, sample("right", 102).frame.image))
        until(lambda: v._ready())
        self.check("B", True, 102)

    def test_difference_waits_for_both(self):
        a, b = sample("left", 117), sample("right", 149, True)
        v = self.v
        v.set_pair(a, b)
        v.set_mode("difference")
        until(lambda: self.calls)
        self.assertIsNone(v.displayed_frame)
        self.assertIsNone(v.comparison())
        self.assertIsNone(v.map_to_source((320, 210)))
        self.assertEqual(self.calls, [("B", b.frame)])
        self.assertTrue(v.supply_texture("B", b.frame, sample("right", 149).frame.image))
        until(lambda: v._ready())
        pair = v.comparison()
        self.assertEqual([pt.side for pt in pair.hits(320, 210)], ["A", "B"])
        self.assertAlmostEqual(pair.color_at(320, 210)[0], 32/255, places=4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
