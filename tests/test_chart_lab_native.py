# -*- coding: utf-8 -*-
"""只检查本测试窗口的 Windows 合成内容及直接后端，记录不作为 PresentMon 证据。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from datetime import datetime
from PySide6.QtCore import QEvent
from tests.perf.qt_window_check import checked_callbacks
from demo.chart_lab.window import LabWindow, SCENES
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class NativeLab(unittest.TestCase):
    @unittest.skipIf(APP.platformName() in ("minimal", "offscreen"), "无实际图形设备")
    def test_sessions(self):
        from InstructionX_UIKit.charts.three import Chart3DWidget
        from tests.perf.native_screen import read_window_client
        out = ROOT / "temp" / "IXCharts" / "native" / datetime.now().strftime("%m%d-%H%M%S")
        out.mkdir(parents=True)
        print(out, flush=True)
        with checked_callbacks():
            w = LabWindow()
            w.setAttribute(Qt.WA_ShowWithoutActivating)
            w.resize(1180, 710)
            w.show()
            from shiboken6 import isValid
            self.addCleanup(lambda: w.close() if isValid(w) else None)
            for key in SCENES:
                w.select(key)
                page = w.current
                page.set_paused(True)
                for theme in ("light", "dark"):
                    ThemeManager.instance().set_mode(theme)
                    page.advance()
                    QTest.qWait(200)
                    charts = page.findChildren(ch.ChartWidget)
                    for v in charts:
                        info = v.capabilities()
                        self.assertTrue(info["canvasActive"], (key, info["fallbackReason"], info["backend"]))
                    for v in page.findChildren(Chart3DWidget):
                        self.assertTrue(v.capabilities()["deviceActive"], v.diagnostics())
                    frame = read_window_client(w)
                    self.assertTrue(frame.save(str(out / f"{key}-{theme}.png")))
                    a = np.frombuffer(frame.bits(), np.uint8).reshape(frame.height(), frame.width(), 4)
                    colored = np.ptp(a[:, :, :3], axis=-1) > 38
                    print(key, theme, [c.capabilities()["graphicsApi"] for c in charts],
                          frame.size(), int(colored.sum()), flush=True)
                    self.assertGreater(colored.sum(), 1600)
                    self.assertEqual(a[:40, :40, :3].mean() < 127, theme == "dark")
                self.assertFalse(page.clock.isActive())
            w.close()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    unittest.main(verbosity=2)
