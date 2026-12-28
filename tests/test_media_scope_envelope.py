# -*- coding: utf-8 -*-
"""示波瞬时轮廓只提亮命中桶，独立验证每一源列和冻结帧。"""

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
from InstructionX_UIKit.media._scope_trace import Trace
from demo.manual.examples.media import video_scopes
from _media_wait import until


def pixels(img):
    return np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.width(), 4)[::-1].copy()


class Envelope(unittest.TestCase):
    def test_distinct_channel_extrema_and_empty_columns(self):
        values = np.zeros((3, 256, 5), np.uint32)
        for ch in range(3):
            values[ch, 6+ch, 1:] = 1
            values[ch, 40+ch, 1:] = 420
            values[ch, 98+ch, 1:] = 2
            values[ch, 210-ch, 1:] = 1
        f = Trace.project(values, 256, 0, 255, 5, 256)
        before = pixels(f.texture(1))
        after = pixels(f.texture(1, envelope=True))
        want = np.zeros((256, 15), bool)
        for ch in range(3):
            want[[6+ch, 210-ch], ch*5+1:(ch+1)*5] = True
        np.testing.assert_array_equal(after[..., 3] > before[..., 3], want)
        np.testing.assert_array_equal(after[..., 3] > 0, before[..., 3] > 0)
        overlay = pixels(f.texture(1, envelope=True, overlay=True))
        for ch in range(3):
            self.assertEqual(overlay[6+ch, 2, ch], 255)
            self.assertEqual(int(overlay[6+ch, 2, :3].sum()), 255)
        self.assertTrue(np.all(overlay[:, 0, 3] == 0))
        np.testing.assert_array_equal(f.counts, values)

    def test_range_clipping_cannot_create_spikes(self):
        values = np.zeros((1024, 11), np.uint32)
        values[[1, 63, 941, 1023], :] = 30
        values[400, 6] = 2
        t = Trace.project(values, 1024, 64, 940, 4, 192)
        p = pixels(t.texture(1., envelope=True))
        self.assertEqual(np.count_nonzero(p[..., 3]), 1)
        self.assertEqual(int(t.counts.sum()), 2)
        self.assertGreater(p[..., 3].max(), 150)

    def test_coast_matches_independent_code_counts_and_hold(self):
        w = video_scopes()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(960, 736)
        v = w.scopes
        v.set_mode("luma")
        w.show()
        plot = v.viewport()
        until(lambda: v.scope_frame() is not None and "trace" in plot.images)
        f = v.scope_frame()
        self.assertTrue(v.envelope())
        image = w.image.convertToFormat(QImage.Format_RGBA8888)
        rgb = np.frombuffer(image.constBits(), np.uint8).reshape(540, 960, 4)[..., :3].astype("i4")
        codes = (rgb @ np.array([2126, 7152, 722], np.int32)+5000)//10000
        expected = np.bincount((codes*960+np.arange(960)).ravel(), minlength=960*256).reshape(256, 960)
        np.testing.assert_array_equal(f.waveform, expected)
        for i in range(3):
            n = rgb[..., i]*960 + np.arange(960)
            want = np.bincount(n.ravel(), minlength=960*256).reshape(256, 960)
            np.testing.assert_array_equal(f.rgb[i], want)
        self.assertEqual(int(f.waveform[:, 325].sum()), 540)
        self.assertGreater(int(f.waveform[int(codes[:, 325].max()), 325]), 90)
        active = plot.images["trace"][2]
        events = []
        v.analysis_requested.connect(events.append)
        v.set_hold(True)
        v._settings.click()
        until(lambda: v._popup and v._popup.isVisible())
        self.assertTrue(v._edge_toggle.isChecked())
        v._edge_toggle.click()
        until(lambda: "trace" in plot.images and not plot.images["trace"][0][-2])
        self.assertFalse(v.envelope())
        self.assertNotEqual(active, plot.images["trace"][2])
        v.set_envelope(True)
        until(lambda: v._edge_toggle.isChecked() and plot.images["trace"][0][-2])
        self.assertEqual(active, plot.images["trace"][2])
        self.assertIs(f, v.scope_frame())
        self.assertFalse(events)
        v._popup.hide()


if __name__ == "__main__":
    unittest.main(verbosity=2)
