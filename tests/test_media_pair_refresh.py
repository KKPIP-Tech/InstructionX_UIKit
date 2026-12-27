# -*- coding: utf-8 -*-
"""帧来源或世代不符合当前单帧要求时，不能改变正在观察的比较对。"""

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
from InstructionX_UIKit.media import MediaFrame


class PairRestore(unittest.TestCase):
    def setUp(self):
        self.w = w = VideoViewer(controls=False)
        self.addCleanup(w.close)
        w.resize(640, 360)
        self.image = QImage(320, 180, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkCyan)
        self.base = MediaFrame(self.image, "camera", 400, epoch=4)
        self.a = MediaFrame(self.image, "left", 31)
        self.b = MediaFrame(self.image, "right", 32)
        w.show()

    def test_stale_does_not_leave_wipe(self):
        w = self.w
        w.set_source("camera", 4)
        self.assertTrue(w.set_frame(self.base))
        until(lambda: w.displayed_frame is self.base)
        self.assertTrue(w.set_pair(self.a, self.b))
        w.set_split(.27)
        w.pin_reference()
        until(lambda: w.displayed_frame is self.a)
        for key, epoch in (("camera", 3), ("other", 4)):
            self.assertFalse(w.set_frame(self.image, source_id=key, frame_id=1200, epoch=epoch))
            self.assertEqual(w.tool, "compare")
            self.assertEqual(w.split(), .27)
            self.assertIs(w.displayed_frame, self.a)
            self.assertIsNotNone(w.comparison())
        self.assertTrue(w.set_frame(self.image, source_id="camera", frame_id=401, epoch=4))
        until(lambda: w.displayed_frame and w.displayed_frame.frame_id == 401)
        self.assertEqual(w.tool, "pick")
        self.assertIsNone(w.comparison())

    def test_epoch_compares_to_original(self):
        w = self.w
        w.set_frame(self.base)
        w.set_pair(self.a, self.b)
        self.assertFalse(w.set_frame(self.image, source_id="camera", epoch=2))
        self.assertEqual(w.tool, "compare")
        w.set_tool("pick")
        until(lambda: w.displayed_frame is self.base)
        self.assertTrue(w.set_pair(self.a, self.b))
        self.assertTrue(w.set_frame(self.image, source_id="camera", epoch=5))
        self.assertIsNone(w.comparison())

    def test_late_reference_no_restore_slot(self):
        w = self.w
        w.set_frame(self.base)
        self.assertFalse(w.set_pair(self.a, self.b, request_id="closed"))
        self.assertEqual(w.tool, "pick")
        self.assertIsNone(w._single)
        self.assertTrue(w.set_pair(self.a, self.b))
        w.clear()
        self.assertIsNone(w.comparison())
        self.assertIsNone(w.displayed_frame)
        self.assertIsNone(w._single)


if __name__ == "__main__":
    unittest.main(verbosity=2)
