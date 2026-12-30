# -*- coding: utf-8 -*-
"""声源图集的命中、锁定、主题、缩放和牵引中的复用边界。"""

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


from math import cos, sin, tau
from InstructionX_UIKit.components import SpatialAudioPanner
from InstructionX_UIKit.media import SoundObject
from _media_wait import until


def points(n, count=64, locked=False):
    for i in range(count):
        r = .26+.17*(i % 4)
        a = i//4*tau/16+n*.006
        yield SoundObject(str(i), (r*cos(a), r*sin(a), .5), version=n, locked=locked and i == 3)


class PannerSymbols(unittest.TestCase):
    def setUp(self):
        self.win = v = SpatialAudioPanner()
        v.resize(1080, 720)
        v.set_objects(points(1), 1)
        v.select(("25", "7"), "25")
        v.show()
        self.room = v.viewport()
        until(lambda: self.room.render_stats()["draws"] > 0, 10)

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        ThemeManager.instance().set_mode("light")

    def redraw(self):
        before = self.room.render_stats()["draws"]
        self.room.redraw()
        until(lambda: self.room.render_stats()["draws"] > before, 10)

    def test_moving_positions(self):
        v, room = self.win, self.room
        self.redraw()
        icons = room._badges
        for n in (2, 3, 8):
            v.set_objects(points(n), n)
            self.redraw()
            self.assertIs(room._badges, icons)
            for o in v.objects():
                coords = room.to_screen(o.xyz)
                self.assertEqual(room._coordinates[o.id], coords.toTuple())
                self.assertIn(o.id, room.candidates(coords))
        v.select(("2", "12"), "2")
        v.set_projection("perspective", plane="xz")
        self.redraw()
        self.assertIs(room._badges, icons)
        self.assertEqual(v.selection(), (("2", "12"), "2"))
        for o in v.objects():
            self.assertIn(o.id, room.candidates(room.to_screen(o.xyz)))
        if APP.platformName() in ("offscreen", "minimal"):
            self.assertIsNone(icons)
        else:
            img, tiles, side, dpr = icons
            self.assertEqual(len(tiles), 64)
            self.assertLessEqual(img.sizeInBytes(), 4*1024*1024)
            self.assertEqual(dpr, room.devicePixelRatioF())
            self.assertGreaterEqual(side, 26*dpr)
            self.assertEqual(room.render_stats()["texture_bytes"], img.sizeInBytes())

    def test_invalidate(self):
        v, room = self.win, self.room
        self.redraw()
        first = room._badges
        v.set_objects(points(2, locked=True), 2)
        self.redraw()
        self.redraw()
        changed = room._badges
        if first:
            self.assertIsNot(changed, first)
            area = changed[1]["3"].toRect()
            self.assertNotEqual(changed[0].copy(area), first[0].copy(area))
        ThemeManager.instance().set_mode("dark")
        self.redraw()
        self.redraw()
        if first:
            self.assertIsNot(room._badges, changed)
            self.assertNotEqual(room._badges[0], changed[0])
        v.set_objects(points(3, count=257), 3)
        self.redraw()
        self.assertIsNone(room._badges)
        self.assertEqual(len(room._coordinates), 257)
        self.assertEqual(room.render_stats()["backend"], "raster" if APP.platformName() in
                         ("offscreen", "minimal") else "canvas")
        v.set_objects([], 4)
        self.redraw()
        self.assertFalse(room._coordinates)


if __name__ == "__main__":
    unittest.main(verbosity=2)
