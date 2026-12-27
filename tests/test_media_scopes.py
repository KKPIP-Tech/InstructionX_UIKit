# -*- coding: utf-8 -*-
"""亮度与矢量桶、区域请求和冻结。"""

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
from InstructionX_UIKit.media import AnalysisKey, MediaFrame, ScopeFrame, SignalRange, scope_region
from InstructionX_UIKit.components import VideoScopes, VideoViewer

RANGE = SignalRange(10, 64, 940, 512, "bt709", "sdr", 896)


def sample(index=756):
    image = QImage(64, 32, QImage.Format_RGBA8888)
    image.fill(Qt.gray)
    return MediaFrame(image, "q", index)


def result(key):
    gray = np.full((32, 64), 512, np.uint16)
    return ScopeFrame.from_planes(key, gray, cb=gray, cr=gray, rgb=np.stack([gray]*3, -1))


class Scopes(unittest.TestCase):
    def test_ire_and_vector(self):
        self.assertEqual([RANGE.ire(x) for x in (64, 502, 940)], [0, 50, 100])
        self.assertIsNone(SignalRange(10).ire(502))
        key = AnalysisKey.for_frame(sample(), RANGE)
        f = result(key)
        self.assertEqual(f.count, 2048)
        self.assertEqual(f.vectorscope[128, 128], 2048)
        with self.assertRaises(ValueError):
            f.histogram.flags.writeable = True
        luma = np.full((32, 64), 502, np.uint16)
        luma[0, 0] = 63
        luma[0, 1] = 942
        self.assertEqual(ScopeFrame.from_planes(key, luma).outside, (1, 1))
        with self.assertRaises(ValueError):
            ScopeFrame(key, f.histogram, np.zeros((32, 32), np.uint32))
        self.assertEqual(scope_region((40, 20, -36, -18), (64, 32)), (4, 2, 36, 18))
        with self.assertRaises(ValueError):
            scope_region((70, 10, 8, 2), (64, 32))

    def test_stale_hold_resume(self):
        w = VideoScopes()
        self.addCleanup(w.close)
        w.resize(832, 424)
        w.show()
        requests = []
        w.analysis_requested.connect(requests.append)
        key = AnalysisKey.for_frame(sample(), RANGE, region_version=8, region=(0, 0, 32, 20))
        w.set_target(key)
        w.set_region((8, 8, 40, 16))
        latest = requests[-1]
        self.assertEqual(latest.region_version, 9)
        self.assertTrue(w.set_scope_frame(result(latest)))
        self.assertFalse(w.set_scope_frame(result(key)))
        self.assertEqual(w.scope_frame().count, 640)
        w.set_hold(True)
        requests.clear()
        for i in range(757, 817):
            w.set_target(AnalysisKey.for_frame(sample(i), RANGE))
        self.assertEqual(w.scope_frame().key.frame_id, 756)
        self.assertFalse(requests)
        w.set_hold(False)
        self.assertEqual([e.frame_id for e in requests], [816])
        w.set_scope_frame(result(requests[-1]))
        for mode in ("luma", "rgb", "histogram", "vector", "dual"):
            w.set_mode(mode)
            QTest.qWait(44)
            w.grab()
        if APP.platformName() not in ("minimal", "offscreen"):
            self.assertEqual(w.viewport().render_stats()["backend"], "canvas", w.viewport().render_stats())
        self.assertEqual(w.scope_frame().key.frame_id, 816)
        self.assertTrue(w.viewport().plots)
        w.hide()
        w.set_target(key)
        self.assertEqual(len(requests), 1)
        w.show()
        APP.processEvents()
        self.assertEqual(requests[-1], key)

    def test_roi_no_accidental_sample(self):
        w, viewer = VideoScopes(), VideoViewer(controls=False)
        self.addCleanup(viewer.close)
        f = sample()
        w.attach(viewer)
        viewer.resize(640, 320)
        viewer.set_frame(f)
        viewer.show()
        w.set_target(AnalysisKey.for_frame(f, RANGE))
        w.show()
        for _ in range(200):
            QTest.qWait(10)
            if viewer._ready():
                break
        regions, samples = [], []
        viewer.pointer_clicked.connect(samples.append)
        w.region_requested.connect(regions.append)
        w._region.setChecked(True)
        v = viewer.viewport()
        QTest.mousePress(v, Qt.LeftButton, pos=QPoint(440, 240))
        QTest.mouseMove(v, QPoint(120, 80))
        QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(120, 80))
        self.assertEqual([e.region for e in regions], [(12, 8, 32, 16)])
        self.assertFalse(samples)
        w.attach(None)
        self.assertFalse(viewer._layers)
        w.attach(viewer)
        w.close()
        w.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertFalse(viewer._layers)


if __name__ == "__main__":
    unittest.main(verbosity=2)
