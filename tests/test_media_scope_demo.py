# -*- coding: utf-8 -*-
"""示波器教程使用公开照片或自制校准图，局部选择与输入由示例负责。"""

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

from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from demo.manual.examples.media import video_scopes
from _media_wait import until


class Monitor(unittest.TestCase):
    def setUp(self):
        w = self.w = video_scopes()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(960, 740)
        w.show()
        self.current()

    def current(self):
        v = self.w.scopes
        until(lambda: v.scope_frame() and v.analysis_key() == v.scope_frame().key)
        return v.scope_frame()

    def test_real_input_and_vertical_flip(self):
        w = self.w
        data = self.current()
        self.assertEqual(data.count, w.image.width()*w.image.height())
        original = w.image
        w.advance.click()
        new = self.current()
        self.assertGreater(new.key.frame_id, data.key.frame_id)
        self.assertEqual(w.image, original.flipped(Qt.Vertical))
        for mode in ("waveform", "histogram", "vectorscope", "rgb"):
            np.testing.assert_array_equal(getattr(data, mode), getattr(new, mode))
        w.advance.click()
        self.assertEqual(w.image, original)

    def test_bars(self):
        self.w.sources.setCurrentIndex(1)
        f = self.current()
        self.assertEqual(f.waveform.shape, (256, 960))
        np.testing.assert_array_equal(np.argmax(f.waveform, axis=0)[::120], [255,237,201,182,73,54,18,0])
        self.assertEqual(f.count, 960*540)
        self.assertEqual(np.max(f.rgb), 540)

    def test_stairs_neutral_with_hold(self):
        w = self.w
        frozen = self.current()
        w.scopes.set_hold(True)
        w.sources.setCurrentIndex(2)
        self.assertIs(w.scopes.scope_frame(), frozen)
        w.scopes.set_hold(False)
        f = self.current()
        for values in f.rgb:
            np.testing.assert_array_equal(values, f.waveform)
        self.assertEqual(np.count_nonzero(f.histogram), 11)
        self.assertEqual(f.vectorscope[128, 128], f.count)
        self.assertFalse(w.advance.isChecked())

    def test_same_input_keeps_region_new_input_resets(self):
        w = self.w
        w.scopes.set_region((14, 0, 20, 24))
        self.assertEqual(self.current().count, 480)
        w.advance.click()
        self.assertEqual(self.current().count, 480)
        w.sources.setCurrentIndex(3)
        self.assertEqual(self.current().count, 960*540)
        self.assertFalse(w.advance.isChecked())

    def test_missing_photo_falls_back_to_local_bars(self):
        with TemporaryDirectory() as path, patch("matplotlib.get_data_path", return_value=path):
            self.w.choose(0)
            self.assertEqual(self.w.sources.currentIndex(), 1)
            self.assertEqual(self.current().count, 960*540)
            self.assertFalse(self.w.notice.isHidden())

    def test_local_image_and_failed_replacement(self):
        w = self.w
        with TemporaryDirectory() as path:
            img = QImage(173, 89, QImage.Format_RGB888)
            img.fill(Qt.red)
            name = str(Path(path)/"本地图片.png")
            self.assertTrue(img.save(name))
            self.assertTrue(w.read_image(name))
            f = self.current()
            self.assertEqual(f.histogram[54], 173*89)
            self.assertEqual(w.sources.currentIndex(), 4)
            self.assertFalse(w.read_image(str(Path(path)/"missing.png")))
            self.assertIs(f, self.current())
            w.sources.setCurrentIndex(2)
            w.sources.setCurrentIndex(4)
            self.assertEqual(self.current().histogram[54], 173*89)


if __name__ == "__main__":
    unittest.main(verbosity=2)
