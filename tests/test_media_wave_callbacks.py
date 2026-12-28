# -*- coding: utf-8 -*-
"""波形回调同步换源、缩放、隐藏和一次回填多个分块时遵循最新订阅。"""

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

from InstructionX_UIKit.media import PeakBlock
from InstructionX_UIKit.components import AudioWaveform
from _media_wait import until


class Delivery(unittest.TestCase):
    def setUp(self):
        w = self.wave = AudioWaveform()
        w.resize(720, 362)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        self.out, self.cancelled = [], []
        w.peaks_requested.connect(self.out.append)
        w.request_cancelled.connect(self.cancelled.append)
        w.show()
        APP.processEvents()
        self.source("a", ("L", "R", "C"))
        w.set_window(0, 200)
        w._timer.stop()

    def source(self, name, channels, length=32768):
        self.wave.set_source(name, sample_rate=48000, length=length, channels=channels)

    def test_switch_during_fetch(self):
        w = self.wave
        def switch(cmd):
            if len(self.out) == 1:
                self.source("b", ("new",), 256)
        w.peaks_requested.connect(switch)
        w._fetch()
        until(lambda: any(c.channel == "new" for c in self.out))
        self.assertEqual([(c.source_id, c.channel) for c in self.out], [("a", "C"), ("b", "new")])
        self.assertEqual(self.cancelled, self.out[:1])
        self.assertEqual(list(w._pending.values()), self.out[1:])

    def test_hide_during_fetch(self):
        w = self.wave
        w.peaks_requested.connect(lambda cmd: w.hide())
        w._fetch()
        self.assertFalse(w._pending)
        self.assertEqual(len(self.out), 1)
        self.assertEqual(self.cancelled, self.out)
        self.assertFalse(w._timer.isActive())

    def test_zoom_during_fetch(self):
        w = self.wave
        def zoom(cmd):
            if len(self.out) == 1:
                w.set_window(24000, 24200)
        w.peaks_requested.connect(zoom)
        w._fetch()
        until(lambda: any(r.start > 0 for r in self.out))
        self.assertEqual(self.cancelled, self.out[:1])
        self.assertEqual(len(w._pending), 3)
        self.assertTrue(all(r.start <= 24000 and r.end >= 24200 for r in self.out[1:]))

    def test_hide_on_first_cancel(self):
        w = self.wave
        w._fetch()
        initial = tuple(self.out)
        self.assertEqual(len(initial), 3)
        w.request_cancelled.connect(lambda _: w.hide())
        w.set_window(24000, 24200)
        w._fetch()
        self.assertFalse(w._pending)
        self.assertCountEqual(self.cancelled, initial)
        self.assertEqual(tuple(self.out), initial)

    def test_newest_source_wins_in_cancellation(self):
        w = self.wave
        w._fetch()
        def on_cancel(cmd):
            if len(self.cancelled) == 1:
                self.source("c", ("mono",), 50)
                w.put_peaks("mono", PeakBlock(0, [.125]*50))
        w.request_cancelled.connect(on_cancel)
        self.source("b", ("stereo",), 128)
        self.assertEqual(w._id, "c")
        self.assertEqual(w._channels, ("mono",))
        self.assertTrue(w._cache)
        self.assertCountEqual(self.cancelled, self.out)
        self.assertFalse(w.put_peaks("C", PeakBlock(0, [0]*2048), request=self.out[0]))

    def test_fulfil_adjacent_blocks_during_first_request(self):
        w = self.wave
        self.source("a", ("L",), 9000)
        w.set_window(1950, 2100)
        w.peaks_requested.connect(lambda r: w.put_peaks("L", PeakBlock(0, [.5]*9000), request=r))
        w._fetch()
        self.assertFalse(w._pending)
        self.assertEqual(len(self.out), 1)
        self.assertFalse(w.put_peaks("L", PeakBlock(0, [0]*9000), request=self.out[0]))

    def test_malformed_request_does_not_consume_block(self):
        w = self.wave
        w._fetch()
        block = PeakBlock(0, [0]*2048)
        self.assertFalse(w.put_peaks("L", block, request="missing"))
        cmd = next(r for r in self.out if r.channel == "L")
        self.assertFalse(w.put_peaks("L", PeakBlock(0, [0]), request=cmd))
        self.assertTrue(w.put_peaks("L", block, request=cmd))

if __name__ == "__main__":
    unittest.main(verbosity=2)
