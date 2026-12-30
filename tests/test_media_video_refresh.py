# -*- coding: utf-8 -*-
"""GPU 视频换帧时不重复上传空交互层。带内容的叠层和十字线仍同步更新。"""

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

from _media_wait import until
from InstructionX_UIKit.components import VideoViewer


class Refresh(unittest.TestCase):
    def setUp(self):
        self.w = w = VideoViewer(controls=False)
        self.addCleanup(w.close)
        self.image = QImage(640, 360, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkGreen)
        w.resize(640, 400)
        w.set_frame(self.image)
        w.show()
        until(lambda: w.displayed_frame)
        self.updates = []
        self.overlay = w.viewport()
        old = self.overlay.update
        def watch(*args):
            self.updates.append(1)
            old(*args)
        self.overlay.update = watch
        self.addCleanup(delattr, self.overlay, "update")

    def submit(self, number):
        self.image.fill(Qt.cyan if number % 2 else Qt.darkGreen)
        self.w.set_frame(self.image, frame_id=number)
        until(lambda: self.w.displayed_frame and self.w.displayed_frame.frame_id == number)

    def test_no_overlay(self):
        self.submit(1)
        self.submit(2)
        self.assertEqual(self.updates, [])
        hit = []
        self.w.pointer_clicked.connect(hit.append)
        QTest.mouseClick(self.overlay, Qt.LeftButton, pos=QPoint(320, 200))
        self.assertEqual(hit[0].pixel, (320, 180))
        self.assertTrue(self.updates)
        self.updates.clear()
        self.submit(3)
        self.assertIsNone(self.w._hit)
        self.assertTrue(self.updates)
        self.updates.clear()
        self.submit(4)
        self.assertFalse(self.updates)

    def test_custom_then_waiting(self):
        paint = []
        def layer(p, mapping):
            paint.append(mapping.frame.frame_id)
            p.fillRect(0, 0, 80, 80, Qt.red)
        self.w.add_layer(layer)
        self.submit(2)
        until(lambda: 2 in paint)
        self.w.remove_layer(layer)
        self.w.set_state("offline")
        self.updates.clear()
        self.submit(3)
        self.assertTrue(self.updates)
        self.assertFalse(self.w._message())
        self.assertNotIn(3, paint)


if __name__ == "__main__":
    unittest.main(verbosity=2)
