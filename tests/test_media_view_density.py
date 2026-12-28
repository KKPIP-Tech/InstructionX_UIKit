# -*- coding: utf-8 -*-
"""以虚拟屏幕密度核对原大显示时源中心不漂移，保留宿主的适应与填充参数。"""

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
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, MediaView, MediaMapping
from _media_wait import until


class Density(unittest.TestCase):
    def setUp(self):
        self.viewer = v = VideoViewer(controls=False)
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(768, 480)
        img = QImage(384, 216, QImage.Format_RGBA8888)
        img.fill(Qt.blue)
        self.frame = MediaFrame(img, "a", 17, 0, source_size=(3840, 2160), rotation=90,
                                sar=Fraction(4, 3), mirror_y=True, crop=(600, 310, 2048, 1440))
        v.set_frame(self.frame)
        v.show()
        self.events = []
        v.view_changed.connect(self.events.append)
        v.comparison_view_changed.connect(lambda *args: self.events.append(args))
        until(lambda: v.displayed_frame)
        self.picture = v._picture
        self.picture._screen_ratio = 1.5

    def source(self, view, dpr, viewport):
        m = MediaMapping(self.frame, viewport, view, dpr=dpr)
        return m.source_at(viewport[0]/2, viewport[1]/2)

    def test_native_center_roundtrip(self):
        v = self.viewer
        orig = MediaView("native", 1.375, (128, -48), (1, .25, .5, 1, 25, -16))
        v.set_view(orig)
        center = self.source(orig, 1.5, (768, 480))
        self.picture._sync_density(1.25)
        self.assertEqual(v.view.zoom, orig.zoom)
        for a, b in zip(center, self.source(v.view, 1.25, (1440, 608))):
            self.assertAlmostEqual(a, b, places=8)
        saved = v.view
        self.picture._sync_density(1.25)
        self.assertIs(v.view, saved)
        self.picture._sync_density(1.5)
        for a, b in zip(orig.pan, v.view.pan):
            self.assertAlmostEqual(a, b)
        self.assertFalse(self.events)

    def test_no_remap_for_relative_fit(self):
        for fit in ("contain", "cover"):
            same = MediaView(fit, 1.25, (-37.75, 6.125))
            self.viewer.set_view(same)
            self.picture._sync_density(2.)
            self.assertEqual(self.viewer.view, same)
            self.picture._sync_density(1.5)
        self.assertFalse(self.events)

    def test_pair_lock_and_return_to_single(self):
        v = self.viewer
        v.set_view(fit="native", pan=(64, 14))
        v.set_pair(self.frame, self.frame)
        self.picture._sync_density(2.)
        self.assertEqual(v._compare.views[0].pan, (48, 10.5))
        self.assertEqual(v._compare.views[0], v._compare.views[1])
        v.set_tool("pick")
        self.assertEqual(v.view.pan, (48, 10.5))
        self.assertFalse(self.events)

    def test_independent_pair_offsets(self):
        v = self.viewer
        v.set_view(fit="native", pan=(84, 14))
        v.set_pair(self.frame, self.frame)
        v.set_locks(view=False)
        v._compare._move_view(1, MediaView("native", 2., (-16, -22)))
        self.events.clear()
        v._compare.drag = ("pan",)
        self.picture._sync_density(2.)
        self.assertIsNone(v._compare.drag)
        self.assertEqual([item.pan for item in v._compare.views], [(63, 10.5), (-12, -16.5)])
        self.assertFalse(self.events)

if __name__ == "__main__":
    unittest.main(verbosity=2)
