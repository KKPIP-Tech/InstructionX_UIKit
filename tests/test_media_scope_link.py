# -*- coding: utf-8 -*-
"""海岸插画的源像素与示波器双向定位，核对列区间、取样、冻结和换帧。"""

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
from InstructionX_UIKit.media._scope_trace import Trace
from _media_wait import until


def move(view, point):
    pos = QPointF(*point)
    APP.sendEvent(view, QMouseEvent(QEvent.MouseMove, pos, view.mapToGlobal(pos),
                                   Qt.NoButton, Qt.NoButton, Qt.NoModifier))


class Link(unittest.TestCase):
    def setUp(self):
        w = self.w = video_scopes()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(960, 740)
        w.show()
        self.v = w.scopes
        self.plot = self.v.viewport()
        self.viewer = w.viewer
        self.current()

    def current(self):
        v = self.v
        until(lambda: self.viewer.displayed_frame and v.scope_frame() and v.scope_frame().key == v.analysis_key()
              and self.viewer.displayed_frame.identity == v.analysis_key().identity and self.plot.plots)
        return v.scope_frame().key

    def point(self, x, y):
        pos = self.viewer.map_from_source((x+.5, y+.5))
        move(self.viewer.viewport(), pos)
        until(lambda: self.v._sample and self.v._sample[1] == (x, y))

    def test_source_to_plot_and_exit(self):
        key = self.current()
        v = self.v
        events = []
        v.analysis_requested.connect(events.append)
        for x, y in ((325, 112), (908, 30), (325, 437)):
            self.point(x, y)
            k, pos, ycode, rgb, chroma = v._sample
            self.assertEqual(k, key)
            self.assertEqual(pos, (x, y))
            self.assertEqual(rgb, self.w.image.pixelColor(x, y).getRgb()[:3])
            self.assertEqual(ycode, (sum(c*w for c,w in zip(rgb, (2126,7152,722)))+5000)//10000)
            self.assertIn(f"{100*ycode/255:.1f} IRE", v._info.text())
            self.assertIn(f"Y′ {ycode}", v._info.text())
            self.assertGreater(v.scope_frame().vectorscope[chroma[1], chroma[0]], 0)
            self.assertIsNotNone(self.plot.plots[0][2].locate(x, ycode, 960, 256))
            if y == 112:
                self.assertEqual(ycode, 236)
                self.assertIn("92.5 IRE", v._info.text())
        APP.sendEvent(self.viewer.viewport(), QEvent(QEvent.Leave))
        self.assertIsNone(v._sample)
        self.assertIn("518400", v._info.text())
        self.assertFalse(events)

    def test_probe_matches_same_source_after_nonuniform_binning(self):
        self.v.set_region((301, 71, 61, 129))
        self.current()
        for mode, title in (("luma","scopeLuma"), ("rgb","scopeRGB"), ("rgb_overlay","scopeOverlay")):
            self.v.set_mode(mode)
            until(lambda: self.plot.plots and self.plot.plots[0][0] == title)
            _, area, trace, _, _ = self.plot.plots[0]
            n = 3 if mode == "rgb" else 1
            for part in range(n):
                codes = self.w.planes["rgb"][:, :, part] if mode != "luma" else self.w.planes["luma"]
                level = codes[112, 325]
                x, y = trace.locate(325-301, int(level), 61, 256, part)
                move(self.plot, (area.x()+(x+part)*area.width()/n, area.bottom()-y*area.height()))
                event = self.plot.probe
                self.assertIsNotNone(event)
                x0, x1 = event["columns"]
                low, high = event["codes"]
                self.assertTrue(x0 <= 325 < x1 and low <= level < high)
                data = codes[71:200, x0:x1]
                count = event["counts"][part] if mode == "rgb_overlay" else event["count"]
                self.assertEqual(np.count_nonzero((data >= low) & (data < high)), count)
                if mode == "luma":
                    self.assertIn("IRE", event["domain"])
        APP.sendEvent(self.plot, QEvent(QEvent.Leave))
        self.assertIsNone(self.plot.probe)

    def test_hold_region_and_stale_frame(self):
        k = self.current()
        self.point(325, 112)
        self.v.set_hold(True)
        self.assertIsNone(self.v._sample)
        self.assertFalse(self.v.set_sample(k, (325, 112), 236))
        self.w.advance.click()
        self.v.set_hold(False)
        self.current()
        self.assertFalse(self.v.set_sample(k, (325, 112), 236))
        self.v.set_region((321, 421, 68, 20))
        k2 = self.current()
        self.assertTrue(self.v.set_sample(k2, (325, 428), 236))
        self.assertFalse(self.v.set_sample(k2, (325, 441), 236))
        self.assertIsNone(self.v._sample)
        for kwargs in ({"rgb":(42,)}, {"chroma":(0,256)}, {"chroma":(1.5, 2)}):
            with self.assertRaises(ValueError):
                self.v.set_sample(k2, (325, 428), 236, **kwargs)
        self.assertTrue(self.v.set_sample(k2, (325, 428), 236))
        self.v.set_region(None)
        self.assertIsNone(self.v._sample)

    def test_merged_buckets_round_trip(self):
        raw = np.zeros((1024, 251), np.uint32)
        raw[64:941, :] = 1
        trace = Trace.project(raw, 1024, 64, 940, 127, 211)
        for x in range(0, 1777, 31):
            for code in (63, 64, 65, 163, 502, 923, 940, 941):
                point = trace.locate(x, code, 1777, 1024)
                if code in (63, 941):
                    self.assertIsNone(point)
                else:
                    cols, codes, count = trace.hit(*point, 321, 1777, 1024)
                    self.assertTrue(cols[0] <= x+321 < cols[1])
                    self.assertTrue(codes[0] <= code < codes[1])
                    self.assertGreater(count[0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
