# -*- coding: utf-8 -*-
"""验证单行分析保持原始列顺序、切源和框选的一致性。"""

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


from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
import numpy as np
from demo.manual.examples.media import video_scopes
from _media_wait import until


class Scan(unittest.TestCase):
    def setUp(self):
        w = self.w = video_scopes()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(960, 740)
        self.v = w.scopes
        w.show()
        self.frame()

    def frame(self):
        v = self.v
        until(lambda: v.scope_frame() and v.scope_frame().key == v.analysis_key() and self.w.viewer._ready())
        return v.scope_frame()

    def check_row(self, number):
        f = self.frame()
        w = self.w
        width = w.image.width()
        self.assertTrue(w.single.isChecked())
        self.assertTrue(w.line_bar.isVisible())
        self.assertEqual(w.row_slider.value(), number)
        self.assertEqual(w.row_input.value(), number)
        self.assertEqual(f.key.region, (0, number-1, width, 1))
        self.assertEqual(f.count, width)
        np.testing.assert_array_equal(f.waveform.sum(axis=0), np.ones(width))
        np.testing.assert_array_equal(f.waveform.argmax(axis=0), w.planes["luma"][number-1])
        np.testing.assert_array_equal(f.rgb.argmax(axis=1).T, w.planes["rgb"][number-1])
        return f

    def test_single_row_and_flip(self):
        w = self.w
        self.assertFalse(w.line_bar.isVisible())
        w.single.click()
        a = self.check_row(112)
        self.assertEqual(a.waveform[236, 325], 1)
        w.row_slider.setValue(428)
        self.assertEqual(self.check_row(428).waveform[236, 325], 0)
        w.row_input.setValue(1)
        start = self.check_row(1)
        w.advance.click()
        self.check_row(1)
        w.row_slider.setValue(540)
        np.testing.assert_array_equal(start.waveform, self.check_row(540).waveform)
        w.single.click()
        self.assertFalse(w.line_bar.isVisible())
        self.assertEqual(self.frame().count, 518400)

    def test_choose_on_picture_and_reset(self):
        w = self.w
        self.v._region.setChecked(True)
        w.single.click()
        self.assertFalse(self.v._region.isChecked())
        self.check_row(112)
        area = w.viewer.viewport()
        QTest.qWait(65)
        p = QPointF(*w.viewer.map_from_source((320.5, 427.5)))
        for ev in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            APP.sendEvent(area, QMouseEvent(ev, p, area.mapToGlobal(p), Qt.LeftButton,
                          Qt.LeftButton if ev == QEvent.MouseButtonPress else Qt.NoButton, Qt.NoModifier))
        self.check_row(428)
        self.v._reset.click()
        self.assertEqual(self.frame().count, 518400)
        self.assertFalse(w.single.isChecked())
        w.single.click()
        self.check_row(428)
        self.v.set_region((108, 96, 32, 48), notify=True)
        self.assertEqual(self.frame().count, 32*48)
        self.assertFalse(w.line_bar.isVisible())
        self.assertFalse(w.single.isChecked())

    def test_frozen_width_and_source_change(self):
        w = self.w
        w.resize(480, 820)
        w.single.click()
        before = self.check_row(112)
        self.v._hold.click()
        self.assertFalse(w.single.isEnabled())
        self.assertFalse(w.row_input.isEnabled())
        w.sources.setCurrentIndex(2)
        self.assertIs(self.v.scope_frame(), before)
        self.v._hold.click()
        self.assertTrue(w.single.isEnabled())
        self.assertFalse(w.line_bar.isVisible())
        self.assertEqual(self.frame().count, 880*540)
        w.single.click()
        self.check_row(112)
        self.assertEqual(w.width(), 480)


if __name__ == "__main__":
    unittest.main(verbosity=2)
