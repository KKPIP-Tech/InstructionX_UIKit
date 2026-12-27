# -*- coding: utf-8 -*-
"""频谱单位、帧缺口、冻结、换代与瀑布增量更新。"""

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
from math import inf

import numpy as np

from _media_wait import until
from InstructionX_UIKit.components import SpectrumAnalyzer
from InstructionX_UIKit.media import SpectrumFormat, SpectrumHistory, SpectrumAxis
from InstructionX_UIKit.media.spectrum import FrequencyColumns


FMT = SpectrumFormat(1, 48000, 4096, "Hann", 1024, reference=1., corrected=True)
SOURCE = np.zeros(2049)
SOURCE[87] = .5


class Spectrum(unittest.TestCase):
    def test_bin_band_and_column_maxima(self):
        self.assertEqual(FMT.size, 2049)
        self.assertEqual(FMT.resolution, 11.71875)
        self.assertEqual(FMT.hz(87), 1019.53125)
        self.assertEqual(FMT.band(0, FMT.hz(87)).indices[-1], 86)
        self.assertEqual(FMT.band(23999, 24000, closed=True).indices, (2048,))
        c = FrequencyColumns(FMT, SpectrumAxis(20, 20000), 68)
        self.assertAlmostEqual(max(c.maxima(FMT.decibels(SOURCE))), -6.0206, places=4)
        with self.assertRaises(ValueError):
            SpectrumAxis(0, 10)

    def test_calibration(self):
        power = replace(FMT, quantity="power")
        self.assertAlmostEqual(FMT.decibels(SOURCE)[87], -6.0206, places=4)
        self.assertEqual(FMT.decibels(SOURCE)[87], power.decibels(SOURCE**2)[87])
        self.assertEqual(FMT.decibels(SOURCE)[0], -inf)
        h = SpectrumHistory(replace(power, corrected=False))
        h.push(SOURCE, version=1, serial=0, sample=0)
        self.assertIsNone(h.probe(1020).db)
        self.assertEqual(h.probe(1020).state, "uncalibrated")

    def test_sparse_history(self):
        h = SpectrumHistory(FMT, history_rows=5)
        h.push(SOURCE, version=1, serial=0, sample=0)
        h.push(SOURCE, version=1, serial=1, sample=3072)
        self.assertEqual([h.at(i).sample if h.at(i) else None for i in range(4)], [3072, None, None, 0])
        self.assertEqual(h.probe(100, 2).state, "gap")
        h.freeze(True)
        for n in range(4, 16):
            h.push(SOURCE, version=1, serial=n, sample=n*1024)
        self.assertEqual(h.at().sample, 3072)
        self.assertIsNone(h.at(2))
        h.freeze(False)
        self.assertEqual(h.at().serial, 15)
        self.assertFalse(h.push(SOURCE, version=1, serial=12, sample=12*1024))

    def test_format_change(self):
        v = SpectrumAnalyzer()
        self.addCleanup(v.close)
        v.set_format(FMT)
        v.set_probe(18000)
        v.set_axis(20, 20000)
        v.push_bins(SOURCE, version=1, serial=0, sample=0)
        v.freeze(True)
        self.assertFalse(v.set_db_range(-40, 5))
        v.set_format(replace(FMT, sample_rate=32000, version=2))
        self.assertFalse(v.history.frozen)
        self.assertEqual(v.axis.high, 16000)
        self.assertEqual(v.probe().state, "outside")
        self.assertIsNone(v.history.peaks)
        self.assertFalse(v.push_bins(SOURCE, version=1, serial=1, sample=1024))

    def test_viewport(self):
        v = SpectrumAnalyzer(history_rows=16)
        self.addCleanup(v.close)
        v.set_format(FMT)
        v.set_mode("waterfall")
        v.set_axis(20, 20000)
        v.set_probe(1020)
        changes, bands = [], []
        v.probe_changed.connect(changes.append)
        v.band_requested.connect(bands.append)
        for i in range(16):
            v.push_bins(SOURCE+.01, version=1, serial=i, sample=i*1024)
        v.resize(816, 428)
        v.show()
        area = v.viewport()
        until(lambda: area.rows.generation == 16)
        self.assertEqual(area.rows.data.shape[0], 16)
        native = APP.platformName() not in ("offscreen", "minimal")
        if native:
            self.assertEqual(area.render_stats()["backend"], "canvas", area.render_stats())
            self.assertGreaterEqual(area.rows.uploaded, 16)
        before = area.rows.uploaded
        v.push_bins(SOURCE, version=1, serial=16, sample=16*1024)
        until(lambda: area.rows.generation == 17)
        if native:
            self.assertEqual(area.rows.uploaded-before, 1)
        a, b = area.area().topLeft().toPoint()+QPoint(10, 12), area.area().center().toPoint()
        QTest.mousePress(area, Qt.LeftButton, pos=a)
        QTest.mouseRelease(area, Qt.LeftButton, pos=b)
        self.assertEqual(len(bands), 1)
        v.set_axis(0, 24000, "linear")
        self.assertEqual(v.band(), bands[0])
        v.set_mode("overlay")
        v.resize(740, 380)
        until(lambda: area.rows.data.shape[1] == area.columns().width)
        until(lambda: len(changes) > 0)
        self.assertEqual(v.probe().index, 87)
        if native:
            self.assertEqual(area.render_stats()["backend"], "canvas")
            img = area._canvas.grabFramebuffer()
            self.assertFalse(img.isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
