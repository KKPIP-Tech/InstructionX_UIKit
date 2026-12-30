# -*- coding: utf-8 -*-
"""波形缺样的重试保留有效数据、其他声道的订阅和宿主最近一次输入。"""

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

from InstructionX_UIKit.components import AudioWaveform
from InstructionX_UIKit.media import PeakBlock
from InstructionX_UIKit.i18n import tr
from _media_wait import until


class Retry(unittest.TestCase):
    def setUp(self):
        w = self.w = AudioWaveform()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(900, 460)
        w.show()
        APP.processEvents()
        self.sent, self.stopped = [], []
        w.peaks_requested.connect(self.sent.append)
        w.request_cancelled.connect(self.stopped.append)
        w.set_source("source", sample_rate=48000, length=8192, channels=("L", "R"))
        w.set_window(0, 100)
        w.set_selection((24, 85))
        w._timer.stop()

    def partial(self):
        values = [0.]*8192
        values[16] = values[3012] = float("nan")
        self.w.put_peaks("L", PeakBlock(0, values))

    def retry(self):
        self.w._retry()
        self.w._timer.stop()
        self.w._fetch()

    def test_retry_while_other_channel_loading(self):
        w = self.w
        self.partial()
        w._fetch()
        self.assertEqual([v.channel for v in self.sent], ["R"])
        old = w._bytes
        self.retry()
        self.assertEqual(w._bytes, old)
        self.assertEqual(self.stopped, [])
        self.assertEqual([v.channel for v in self.sent], ["R", "L"])
        cmd = self.sent[-1]
        self.assertEqual((cmd.start, cmd.end, cmd.bucket), (0, 2048, 1))
        self.assertEqual(len(w._columns("L", 0, 100, 800)), 99)
        self.assertEqual(w.selection(), (24, 85))
        self.assertIn(tr(w, "media.missingSamples", count=1), w._summary.text())
        w._fetch()
        self.assertFalse(self.stopped)
        self.assertEqual(len(self.sent), 2)
        self.assertTrue(w.put_peaks("L", PeakBlock(0, [.5]*2048), request=cmd))
        self.assertEqual(w._summary.text().count(tr(w, "media.missingSamples", count=1)), 0)
        self.assertEqual(len(w._columns("L", 0, 100, 800)), 100)
        self.assertEqual(w._columns("L", 3011, 3014, 3)[-1][1], 0.)
        self.assertEqual(len(w._columns("L", 3011, 3014, 3)), 2)
        self.assertFalse(w._repairs)

    def test_retry_with_stalled_requests(self):
        w = self.w
        w._fetch()
        old = tuple(self.sent)
        self.retry()
        self.assertEqual(len(self.sent), 4)
        self.assertCountEqual(old, self.stopped)
        self.assertFalse(w.put_peaks(old[0].channel, PeakBlock(0, [0.]*2048), request=old[0]))

    def test_does_not_drop_offscreen_or_covered_gaps(self):
        w = self.w
        self.partial()
        w.put_peaks("L", PeakBlock(16, [.25]))
        w.put_peaks("R", PeakBlock(0, [.5]*8192))
        w._fields[0].setText("39")
        keys = list(w._cache)
        self.retry()
        self.assertFalse(self.sent)
        self.assertEqual(list(w._cache), keys)
        self.assertEqual(w._fields[0].text(), "39")
        w.set_window(3000, 3030)
        self.retry()
        self.assertEqual([(c.start, c.end) for c in self.sent], [(2048, 4096)])

    def test_cancel_when_leaving_visible_span(self):
        self.partial()
        self.retry()
        w = self.w
        cmd = next(c for c in self.sent if c.channel == "L")
        w.set_window(72, 240)
        w._fetch()
        self.assertIn(cmd, self.stopped)
        self.assertFalse(w._repairs)
        self.assertFalse(w.put_peaks("L", PeakBlock(0, [.1]*2048), request=cmd))
        self.assertTrue(w._cache)

    def test_repair_at_original_resolution_and_synchronous_completion(self):
        w = self.w
        self.partial()
        w.put_peaks("R", PeakBlock(0, [.5]*8192))
        w.set_window(0, 8192)
        self.assertGreater(w.samples_per_pixel(), 2)
        w.peaks_requested.connect(lambda c: w.put_peaks(c.channel, PeakBlock(0, [.1]*8192), request=c))
        self.retry()
        self.assertEqual([c.bucket for c in self.sent], [1])
        self.assertFalse(w._pending)
        self.assertFalse(w._repairs)
        self.assertEqual(len(w._columns("L", 3011, 3014, 3)), 3)

    def test_retry_not_recursive_when_still_missing(self):
        w = self.w
        self.partial()
        w.put_peaks("R", PeakBlock(0, [.5]*8192))
        w.peaks_requested.connect(lambda c: w.put_peaks(c.channel, PeakBlock(c.start,
                                 [float("nan")]*(c.end-c.start)), request=c))
        self.retry()
        w._fetch()
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(w._pending)
        self.assertFalse(w._repairs)

    def test_source_replaced_during_retry(self):
        w = self.w
        self.partial()
        self.retry()
        def replace(cmd):
            if w._id == "source":
                w.set_source("other", sample_rate=1000, length=120, channels=("front",))
                w.put_peaks("front", PeakBlock(0, [.5]*120))
        w.request_cancelled.connect(replace)
        self.retry()
        until(lambda: w._id == "other")
        self.assertFalse(w._repairs)
        self.assertFalse(w._pending)
        self.assertEqual(len(self.sent), 2)
        self.assertCountEqual(self.sent, self.stopped)
        self.assertEqual([k[0] for k in w._cache], ["front"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
