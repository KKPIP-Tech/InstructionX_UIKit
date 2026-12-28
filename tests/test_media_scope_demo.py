# -*- coding: utf-8 -*-
"""示波器教程只使用程序绘制的插画和校准图，验证局部选择、翻转、切换与冻结。"""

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

    def test_synthetic_coast_and_vertical_flip(self):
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
        w.sources.setCurrentIndex(1)
        self.assertEqual(self.current().count, 960*540)
        self.assertFalse(w.advance.isChecked())

    def test_only_generated_sources_in_manual_and_example(self):
        from demo.manual.examples import lessons
        src = lessons()["video_scopes"].source(runnable=True)
        self.assertEqual(self.w.sources.count(), 3)
        for term in ("QImageReader", "QFileDialog", "sample_data", "get_data_path", "open_file"):
            self.assertNotIn(term, src)
        for index, size in enumerate(((960, 540), (960, 540), (880, 540))):
            self.w.sources.setCurrentIndex(index)
            self.assertEqual(self.current().key.size, size)

    def test_solid_red_patch(self):
        # 纯色测试由进程生成，不读取磁盘文件。
        from demo.manual.examples.media import _scope_planes
        img = QImage(173, 89, QImage.Format_RGB888)
        img.fill(Qt.red)
        values = _scope_planes(img)
        self.assertTrue(np.all(values["luma"] == 54))
        self.assertTrue(np.all(values["rgb"] == [255, 0, 0]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
