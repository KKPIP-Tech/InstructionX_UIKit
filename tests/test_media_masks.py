# -*- coding: utf-8 -*-
"""蒙版编辑仲裁与覆盖率。"""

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
import math
from InstructionX_UIKit.media import MediaMask, mask_combine, mask_coverage
from InstructionX_UIKit.components import VideoViewer


class MaskTests(unittest.TestCase):
    def setUp(self):
        self.viewer = v = VideoViewer(controls=False, backend="raster")
        v.resize(640, 360)
        image = QImage(640, 360, QImage.Format_RGBA8888)
        image.fill(QColor("gray"))
        v.set_frame(image)
        self.mask = MediaMask([(320+150*math.cos(i*math.tau/19), 180+150*math.sin(i*math.tau/19))
                               for i in range(19)], id="m", feather_px=6)
        v.set_masks([self.mask], revision=7)
        self.edits, self.clicks, self.cancel = [], [], []
        v.mask_edit_requested.connect(self.edits.append)
        v.pointer_clicked.connect(self.clicks.append)
        v.cancelled.connect(self.cancel.append)
        v.set_tool("mask")
        self.vp = v.viewport()
        v.show()
        QTest.qWait(30)

    def tearDown(self):
        self.viewer.close()
        self.viewer.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def start_drag(self):
        x, y = self.mask.nodes[6].point
        p = QPoint(round(x), round(y))
        QTest.mousePress(self.vp, Qt.LeftButton, Qt.NoModifier, p)
        for i in range(1, 41):
            QTest.mouseMove(self.vp, p+QPoint(i, 0))
        return p

    def test_m02_1_once(self):
        p = self.start_drag()
        QTest.mouseRelease(self.vp, Qt.LeftButton, Qt.NoModifier, p+QPoint(41, 1))
        self.assertEqual(len(self.edits), 1)
        self.assertEqual(self.clicks, [])
        e = self.edits[0]
        self.assertEqual(len(e.after.nodes), 19)
        self.assertAlmostEqual(e.after.nodes[6].point[0]-self.mask.nodes[6].point[0], 41)
        self.assertEqual(self.viewer.masks(), (self.mask,))
        self.assertTrue(self.viewer.set_masks([e.after], revision=8, operation_id=e.operation_id))
        self.assertFalse(self.viewer.set_masks([e.before], revision=9, operation_id=e.operation_id))
        self.viewer.set_masks([e.before], revision=9)
        self.assertEqual(self.viewer.masks(), (self.mask,))

    def test_m02_2_pen(self):
        v = self.viewer
        v.set_tool("pen")
        a = QPoint(201, 101)
        for point in (a, QPoint(390, 200), a):
            QTest.mouseClick(self.vp, Qt.LeftButton, Qt.NoModifier, point)
        self.assertFalse(v.commit_mask())
        self.assertEqual(len(v.mask_draft().nodes), 2)
        for point in (QPoint(430, 90), a):
            QTest.mouseClick(self.vp, Qt.LeftButton, Qt.NoModifier, point)
        self.assertTrue(v.commit_mask())
        self.assertEqual(len(self.edits), 1)
        self.assertTrue(v.reject_edit(self.edits[0].operation_id, "refused"))
        self.assertEqual(v.masks(), (self.mask,))

    def test_m02_3_cancel(self):
        p = self.start_drag()
        self.viewer.set_masks([self.mask], revision=8)
        QTest.mouseRelease(self.vp, Qt.LeftButton, Qt.NoModifier, p+QPoint(26, 0))
        self.assertFalse(self.edits)
        self.assertEqual(len(self.cancel), 1)
        self.assertIsNone(self.viewer.mask_draft())

    def test_m02_4_coverage(self):
        for mode, expected in zip(("add", "subtract", "intersect"), (0.85, 0.60, 0.20)):
            self.assertAlmostEqual(mask_combine(.8, .25, mode), expected)
            a = MediaMask.shape("rectangle", (2, 2), (38, 38), opacity=0.8)
            b = MediaMask.shape("ellipse", (2, 2), (38, 38), opacity=.25, combine=mode)
            pixels = mask_coverage([a, b], (40, 40))
            self.assertAlmostEqual(float(pixels[20, 20]), expected, places=5)
            self.assertEqual(pixels[0, 0], 0)

    def test_insert_retains_curve(self):
        path = MediaMask.shape("ellipse", (120, 40), (510, 300))
        self.viewer.set_masks([path], revision=8)
        original = path.path()
        result = path.insert(0, .5)
        self.assertEqual(len(result.nodes), 5)
        self.assertAlmostEqual(original.length(), result.path().length(), delta=0.2)
        pos = QPoint(*map(round, result.nodes[1].point))
        QTest.mouseDClick(self.vp, Qt.LeftButton, Qt.NoModifier, pos)
        self.assertEqual(len(self.edits), 1)
        self.assertEqual(len(self.edits[0].after.nodes), 5)

    def test_rect_read_only(self):
        v = self.viewer
        v.set_tool("rectangle")
        QTest.mousePress(self.vp, Qt.LeftButton, Qt.NoModifier, QPoint(10, 20))
        QTest.mouseRelease(self.vp, Qt.LeftButton, Qt.NoModifier, QPoint(80, 120))
        self.assertTrue(v.commit_mask())
        self.assertTrue(v.reject_edit(self.edits[-1].operation_id, "read_only"))
        v.set_mask_options(read_only=True)
        self.assertFalse(v.request_mask(replace(self.mask, opacity=.25)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
