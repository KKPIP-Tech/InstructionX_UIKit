# -*- coding: utf-8 -*-
"""示波器原生统计的版本竞争、休眠与宿主回填路径。"""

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
from unittest.mock import patch

import numpy as np
from InstructionX_UIKit.components import VideoScopes
from InstructionX_UIKit.media import AnalysisKey, SignalRange, ScopeFrame
from _media_wait import until


class Analysis(unittest.TestCase):
    def setUp(self):
        self.win = v = VideoScopes()
        v.resize(812, 390)
        self.frames, self.requests = [], []
        v.scope_frame_changed.connect(self.frames.append)
        v.analysis_requested.connect(self.requests.append)
        self.key = AnalysisKey(("shot", 0, 1, 70, 0), (3840, 2160), 1, 0, None, SignalRange(10, 64, 940, 512), 2)
        self.plane = np.arange(127*279, dtype=np.uint16).reshape(127, 279) % 1024
        self.rgb = np.stack([self.plane, self.plane, self.plane], axis=-1)
        v.set_target(self.key)
        v.show()
        until(lambda: self.requests)

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_planes(self):
        v = self.win
        k = self.key.with_region((3376, 2131, -1940, -877))
        v.set_target(k)
        self.assertFalse(v.set_planes(self.key, []))
        self.assertFalse(v.set_planes(self.key, self.plane))
        self.assertTrue(v.set_planes(k, self.plane, cb=self.plane, cr=self.plane, rgb=self.rgb))
        ref = ScopeFrame.from_planes(k, self.plane, cb=self.plane, cr=self.plane, rgb=self.rgb)
        self.plane[:] = 0
        self.rgb[:] = 0
        until(lambda: self.frames)
        self.assertEqual(len(self.frames), 1)
        for name in ("histogram", "waveform", "vectorscope", "rgb"):
            np.testing.assert_array_equal(getattr(self.frames[0], name), getattr(ref, name))
        self.assertEqual(self.frames[0].proxy_size, (279, 127))
        s = v.analysis_stats()
        path = "cpu" if APP.platformName() in ("offscreen", "minimal") else "compute"
        self.assertEqual((s["path"], s[path], s["pending"]), (path, 1, False), s)
        v.resize(650, 420)
        v.set_mode("vector")
        v.set_mode("histogram")
        QTest.qWait(45)
        self.assertEqual(v.analysis_stats(), s)

    def test_lifecycle(self):
        v, k = self.win, self.key
        v.set_planes(k, self.plane)
        v.set_hold(True)
        self.assertFalse(v.set_planes(k, self.plane))
        latest = replace(k, grade_version=4)
        v.set_target(latest)
        v.set_hold(False)
        self.assertEqual(self.requests[-1], latest)
        v.set_planes(latest, self.plane)
        v.on_ui_deactivated()
        self.assertFalse(v.set_planes(latest, self.plane))
        v.set_target(k)
        v.on_ui_activated()
        self.assertEqual(self.requests[-1], k)
        v.set_planes(k, self.plane)
        v.hide()
        self.assertFalse(v.set_planes(k, self.plane))
        v.set_target(latest)
        v.show()
        self.assertEqual(self.requests[-1], latest)
        self.assertFalse(v.analysis_stats()["pending"])
        v.set_planes(latest, self.plane)
        alternate = ScopeFrame.from_planes(latest, self.plane[::-1], bins=12)
        self.assertTrue(v.set_scope_frame(alternate))
        QTest.qWait(55)
        self.assertIs(v.scope_frame(), alternate)
        self.assertEqual(v.analysis_stats()["path"], "host")
        v.set_target(None)
        self.assertFalse(v.set_planes(latest, self.plane))
        self.assertIsNone(v.scope_frame())

    def test_newest(self):
        v, k = self.win, self.key
        for n in range(1, 10):
            k = replace(k, region_version=n)
            v.set_target(k)
            v.set_planes(k, self.plane)
        until(lambda: self.frames and self.frames[-1].key == k)
        if v.analysis_stats()["path"] == "compute":
            self.assertEqual(v.analysis_stats()["cancelled"], 8)
            self.assertEqual(len(self.frames), 1)
        v.set_planes(k, self.plane)
        v.set_planes(k, self.plane[::-1, ::-1])
        until(lambda: not v.analysis_stats()["pending"])
        expected = ScopeFrame.from_planes(k, self.plane[::-1, ::-1])
        np.testing.assert_array_equal(v.scope_frame().waveform, expected.waveform)

    def test_recover(self):
        v = self.win
        with patch("InstructionX_UIKit.media._scope_compute.ScopeCompute.supported", return_value=False):
            v.set_planes(self.key, self.plane)
            until(lambda: self.frames)
        self.assertEqual(v.analysis_stats()["path"], "cpu")
        self.assertIn(v.analysis_stats()["reason"], ("raster", "unsupported"))
        self.assertEqual(self.frames[0].count, self.plane[::2, ::2].size)


if __name__ == "__main__":
    unittest.main(verbosity=2)
