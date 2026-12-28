# -*- coding: utf-8 -*-
"""素材缩略图和工作台底景等比例取景，取样原帧不受卡片形状影响。"""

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


import numpy as np
from InstructionX_UIKit import LIGHT
from demo.manual.examples import lessons, media
from demo.media_workbench import _coast
from PySide6.QtGui import QPainter


class Coast(unittest.TestCase):
    def test_disc_width_and_height(self):
        sun = QColor(LIGHT["color.warning"]).lighter(196).getRgb()
        for w, h in ((640, 360), (480, 180), (300, 240), (205, 94), (157, 94)):
            with self.subTest(w=w, h=h):
                image = media._media_still((w, h), 756, 12)
                pixels = np.frombuffer(image.constBits(), np.uint8).reshape(h, w, 4)
                self.assertTrue((pixels[:, :, 3] == 255).all())
                y, x = np.where((pixels == sun).all(axis=-1))
                self.assertGreater(len(x), 100)
                self.assertLessEqual(abs(int(np.ptp(x))-int(np.ptp(y))), 1)

    def test_workbench_and_runnable_lesson_share_transform(self):
        ns = {"__name__": "example"}
        exec(compile(lessons()["media_workbench"].source(runnable=True), "工作台", "exec"), ns)
        for size in ((960, 540), (172, 96), (277, 94), (156, 156)):
            with self.subTest(size=size):
                self.assertEqual(ns["_coast"](size, 112, "C2"), _coast(size, 112, "C2"))
                image = QImage(*size, QImage.Format_RGBA8888)
                p = QPainter(image)
                media._fit_coast(p, size)
                t = p.transform()
                p.end()
                self.assertAlmostEqual(t.m11(), t.m22())
                self.assertAlmostEqual(t.dx()+t.m11()*160, size[0]/2)
                self.assertLessEqual(t.dy(), 0.)
                self.assertGreaterEqual(t.dy()+t.m22()*10, 0.)
                self.assertGreaterEqual(t.dy()+t.m22()*180, size[1])



if __name__ == "__main__":
    unittest.main(verbosity=2)
