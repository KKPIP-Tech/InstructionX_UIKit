# -*- coding: utf-8 -*-
"""胶片范围、可变帧率末端、掠览与缓存请求的版本隔离。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from _media_wait import until
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from fractions import Fraction
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import Filmstrip
from InstructionX_UIKit.media import MediaAsset
from InstructionX_UIKit.media.assets import range_mime, read_range


class FilmTests(unittest.TestCase):
    def setUp(self):
        self.view = w = Filmstrip()
        self.requests = []
        w.thumbnail_requested.connect(self.requests.append)
        w.resize(932, 380)
        w.set_source(MediaAsset("a", "画面", 960, 60, groups=("s",)))
        w.show()
        until(lambda: bool(self.requests))
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)

    def test_range_and_drop_mime(self):
        w = self.view
        w.set_selection((180, 720))
        events = []
        w.insert_requested.connect(events.append)
        w._insert.click()
        r = events[0]
        self.assertEqual((r.start, r.end, r.end-r.start, r.channels), (180, 720, 540, ("s",)))
        self.assertEqual(read_range(range_mime(r)), r)
        self.assertIn("719", w._status.text())
        self.assertEqual(w._fields[1].text(), "720")

    def test_single_frame(self):
        w = self.view
        self.requests.clear()
        w.set_source(MediaAsset("b", "画面", 480, 60))
        w.set_selection((60, 480))
        events = []
        w.range_requested.connect(events.append)
        v = w.viewport()
        until(lambda: bool(self.requests))
        start = QPoint(round(v.x(60)), 70)
        QTest.mousePress(v, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseRelease(v, Qt.LeftButton, Qt.NoModifier, QPoint(v.width()-1, 70))
        self.assertEqual((events[-1].start, events[-1].end), (479, 480))
        self.assertTrue(self.requests)
        self.assertTrue(all(c.frame < 480 for c in self.requests))
        self.requests.clear()
        w.set_source(MediaAsset("one", "单帧", 1, 60, start=122))
        until(lambda: bool(self.requests))
        self.assertEqual([r.frame for r in self.requests], [122])

    def test_late_image(self):
        w = self.view
        old = self.requests[0]
        w.set_source(MediaAsset("b", "画面", 960, 60, groups=("s",)))
        self.requests.clear()
        until(lambda: bool(self.requests))
        new = self.requests[0]
        image = QImage(*old.size, QImage.Format_RGBA8888)
        image.fill(Qt.red)
        self.assertEqual(old.frame, new.frame)
        self.assertFalse(w.put_thumbnail(old, image))
        self.assertIsNone(w._images.get(new))
        self.assertTrue(w.put_thumbnail(new, image))
        self.assertFalse(w.put_thumbnail(new, image))
        self.assertTrue(w._images.get(new).pixelColor(0, 0).red() > 200)
        w.hide()
        self.assertFalse(w._images.pending)

    def test_skim(self):
        w, v = self.view, self.view.viewport()
        seek, skim = [], []
        w.seek_requested.connect(seek.append)
        w.scrubbed.connect(skim.append)
        for i in range(20):
            local = QPointF(24+i*30, 75)
            APP.sendEvent(v, QMouseEvent(QEvent.MouseMove, local, v.mapToGlobal(local),
                                        Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        for _ in range(50):
            if any(item is not None for item in skim):
                break
            QTest.qWait(20)
        APP.sendEvent(v, QEvent(QEvent.Leave))
        self.assertGreaterEqual(len(skim), 2)
        self.assertEqual(skim[-2], v.at(24+19*30))
        self.assertIsNone(skim[-1])
        self.assertEqual(seek, [])
        self.assertIsNone(w.selection())
        stats = v.render_stats()
        self.assertEqual(stats["backend"], "raster" if APP.platformName() in ("offscreen", "minimal") else "canvas")

    def test_vfr_and_compatibility(self):
        a = MediaAsset("c", "时间戳", 3, 60, start=24, pts=(0, .02, .055), end_pts=.08,
                       groups=("g1", "g2"))
        self.assertEqual(a.at(27)-a.at(25), Fraction(3, 50))
        b = MediaAsset("c", "新源", 3, 60, start=24, pts=(0, .02, .055), end_pts=.08, groups=("g1",))
        self.assertEqual(a.relink_issues(b), (("group", "g2"),))


if __name__ == "__main__":
    unittest.main(verbosity=2)
