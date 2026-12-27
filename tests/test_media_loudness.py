# -*- coding: utf-8 -*-
"""响度历史的独立有效位、区间竞争、复位与缺口。"""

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

from _media_wait import until
from InstructionX_UIKit.components import LoudnessHistory
from InstructionX_UIKit.media import LoudnessMetrics, LoudnessSession, LoudnessSeries, MediaWindow

SESSION = LoudnessSession(7, "BUS", 0, "A", .4, 3)
M = LoudnessMetrics(7, 1, 60, -18, -20.2, -21.6, 6.4, -1.7)


class Loudness(unittest.TestCase):
    def setUp(self):
        self.v = v = LoudnessHistory()
        self.addCleanup(v.close)
        v.set_session(SESSION)
        v.set_target(-23)
        v.set_window(duration=60)
        v.resize(810, 400)
        v.show()

    def test_target_and_validity(self):
        v = self.v
        v.append_metrics(M)
        self.assertAlmostEqual(v.series.latest.deviation(v.target), 1.4)
        self.assertEqual(v.series.latest.reading("max_tp"), -1.7)
        v.set_target(-16)
        self.assertIs(v.series.latest, M)
        v.set_probe(60)
        v.append_metrics(replace(M, serial=2, at=61, integrated=-19))
        self.assertIs(v._probe, M)
        self.assertEqual(v.series.latest.integrated, -19)

    def test_partial_window(self):
        v = self.v
        v.append_metrics(replace(M, at=1, valid=(True, False, False, False, False)))
        until(lambda: "LUFS" in v._values[0].text())
        self.assertNotIn("LUFS", v._values[1].text())
        self.assertIsNone(v.series.latest.deviation(v.target))
        self.assertIsNone(v.series.latest.reading("max_tp"))

    def test_two_measurements(self):
        v = self.v
        v.append_metrics(M)
        a = v.select_interval(0, 30)
        b = v.select_interval(40, 60)
        self.assertTrue(v.set_interval_result(b, replace(M, integrated=-17)))
        self.assertFalse(v.set_interval_result(a, replace(M, at=30, integrated=-26)))
        self.assertEqual(v.interval.interval.duration, 20)
        self.assertEqual(v.interval_result.integrated, -17)
        self.assertIs(v.series.latest, M)

    def test_session_reset(self):
        v = self.v
        v.append_metrics(M)
        requests = []
        v.reset_requested.connect(requests.append)
        r1 = v.confirm_reset(7)
        self.assertIsNone(v.confirm_reset(7))
        self.assertTrue(v.reject_reset(r1.operation_id, "拒绝"))
        self.assertIs(v.series.latest, M)
        v._reset.click()
        APP.processEvents()
        v._dialog._on_ok()
        r2 = requests[-1]
        self.assertNotEqual(r1, r2)
        self.assertFalse(v.set_session(replace(SESSION, id=8), operation_id=r1.operation_id))
        self.assertTrue(v.set_session(replace(SESSION, id=8), operation_id=r2.operation_id))
        self.assertFalse(v.append_metrics(replace(M, serial=99, max_tp=5)))
        self.assertIsNone(v.series.latest)

    def test_gap_and_extrema(self):
        s = LoudnessSeries(SESSION, capacity=8)
        for n, value in enumerate((-20, -10, -30, -19, -16, -18), 1):
            coverage = (MediaWindow(4.5, 5),) if n == 5 else None
            self.assertTrue(s.append(replace(M, serial=n, at=n, momentary=value, coverage=coverage)))
        w = MediaWindow(0, 6)
        self.assertEqual(s.gaps(w), (MediaWindow(4, 4.5),))
        self.assertIsNone(s.nearest(4.25))
        a, b = s.envelope("momentary", w, 1)
        self.assertEqual([v for _, v in a], [-20, -10, -30, -19])
        self.assertFalse(s.append(replace(M, at=6, serial=4)))
        self.assertTrue(s.append(replace(M, at=6, serial=10)))
        self.assertEqual(len(s.times), 6)

    def test_mouse_interval(self):
        v = self.v
        v.append_metrics(M)
        g = v.viewport()
        until(lambda: g.render_stats()["draws"] > 0)
        a = g.area().topLeft().toPoint()+QPoint(16, 20)
        b = g.area().center().toPoint()
        QTest.mousePress(g, Qt.LeftButton, pos=a)
        QTest.mouseRelease(g, Qt.LeftButton, pos=b)
        self.assertEqual(v.interval.interval.end, 30)
        self.assertEqual(v.interval.session.id, 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
