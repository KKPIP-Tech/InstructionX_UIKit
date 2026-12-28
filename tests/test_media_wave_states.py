# -*- coding: utf-8 -*-
"""检查音频波形的等待、缺样和静音反馈，以及异步回填后的实际像素。"""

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

from contextlib import contextmanager
from _media_wait import until
from InstructionX_UIKit.components import AudioWaveform
from InstructionX_UIKit.media import PeakBlock
from InstructionX_UIKit.i18n import tr


class Recorder:
    def __init__(self):
        self.rect = None
        self.labels, self.holes, self.paths = {}, [], []

    @contextmanager
    def clip(self, rect):
        last, self.rect = self.rect, rect
        yield
        self.rect = last

    def box(self, *args):
        pass

    def text(self, rect, text, *args, **kwargs):
        self.labels.setdefault(text, []).append(rect)

    def line(self, *args):
        pass

    def lines(self, lines, color, width):
        if color == "border" and list(lines):
            self.holes.append(self.rect)

    def polygon(self, points, **kwargs):
        self.paths.append(points)


class States(unittest.TestCase):
    def setUp(self):
        w = self.w = AudioWaveform()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(860, 440)
        w.set_source("raw", sample_rate=48000, length=16, channels=("L", "R"))
        self.view = w.viewport()
        self.view.resize(846, 300)
        self.waiting = tr(w, "media.waveLoading")
        self.gap = tr(w, "media.waveGap")

    def draw(self):
        d = Recorder()
        self.view._draw_static(d)
        self.assertNotIn(tr(self.w, "media.loading"), d.labels)
        return d

    def test_unavailable_and_silence(self):
        w = self.w
        d = self.draw()
        self.assertEqual(len(d.labels[self.waiting]), 2)
        self.assertEqual(len(d.holes), 2)
        w.put_peaks("L", PeakBlock(0, [float("nan")]*16))
        w.put_peaks("R", PeakBlock(0, [0.]*16))
        d = self.draw()
        self.assertNotIn(self.waiting, d.labels)
        self.assertEqual(len(d.labels[self.gap]), 1)
        self.assertEqual(d.holes, [])
        self.assertEqual(len(d.paths), 1)
        self.assertEqual(len({y for x, y in d.paths[0]}), 1)
        self.assertIn(tr(w, "media.missingSamples", count=16), w._summary.text())

    def test_partial_band_and_fill(self):
        w = self.w
        w._mode.set_current(2)
        w.put_peaks("L", PeakBlock(0, [.1]*4))
        w.put_peaks("L", PeakBlock(12, [.1]*4))
        d = self.draw()
        self.assertEqual(len(d.holes), 1)
        self.assertAlmostEqual(d.holes[0].left(), self.view.x(4))
        self.assertAlmostEqual(d.holes[0].right(), self.view.x(12))
        self.assertNotIn(self.waiting, d.labels)
        self.assertEqual(len(d.paths), 2)
        w.put_peaks("L", PeakBlock(4, [0.]*8))
        self.assertFalse(self.draw().holes)
        self.assertEqual(len(self.draw().paths), 1)

    def test_overlay_never_stacks_wait_labels(self):
        self.w._mode.set_current(1)
        first, second = self.draw().labels[self.waiting]
        self.assertFalse(first.intersects(second))
        self.w.put_peaks("L", PeakBlock(0, [float("nan")]*16))
        d = self.draw()
        self.assertEqual(d.labels[self.gap], [first])
        self.assertEqual(d.labels[self.waiting], [second])
        self.assertEqual(d.holes, [second])

    def test_localisation_invalidates_labels(self):
        set_language("zh", root=self.w)
        key = self.view._static_key()
        self.assertIn("等待波形", self.draw().labels)
        set_language("en", root=self.w)
        self.assertNotEqual(key, self.view._static_key())
        self.assertIn("Waiting for waveform", self.draw().labels)
        self.w.put_peaks("R", PeakBlock(0, [float("nan")]*16))
        self.assertIn("Missing samples", self.draw().labels)

    def test_real_layer_shading_and_gap(self):
        w, v = self.w, self.view
        w._mode.set_current(2)
        w.show()
        until(lambda: v.render_stats()["draws"] > 0)

        def pixels():
            if APP.platformName() == "windows":
                self.assertEqual(v.render_stats()["backend"], "canvas")
                img = v._canvas.grabFramebuffer()
            else:
                img = v.grab().toImage()
            self.assertFalse(img.isNull())
            dpr, r = v.devicePixelRatioF(), v.field()
            x, y = round((r.left()+24)*dpr), round((r.top()+20)*dpr)
            return {img.pixel(x+i, y) for i in range(100)}

        self.assertGreater(len(pixels()), 1)
        n = v.render_stats()["draws"]
        w.put_peaks("L", PeakBlock(0, [float("nan")]*16))
        until(lambda: v.render_stats()["draws"] > n)
        self.assertEqual(len(pixels()), 1)
        self.assertFalse(w._visible["L"])
        n = v.render_stats()["draws"]
        w.put_peaks("L", PeakBlock(0, [0.]*16))
        until(lambda: v.render_stats()["draws"] > n)
        self.assertEqual(len(pixels()), 1)
        self.assertEqual(len(w._visible["L"]), 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
