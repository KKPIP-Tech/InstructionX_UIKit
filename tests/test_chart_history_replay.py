# -*- coding: utf-8 -*-
"""验证四路历史窗口和真实采集程序共同使用的参考答案。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.run_chart_history import post, setup, source, verify
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class History(unittest.TestCase):
    def test_ring(self):
        a = source()
        view, feeds = setup(a)
        self.addCleanup(view.close)
        view.on_ui_activated()
        initial = verify(view,a,0)
        for q in feeds:
            q.set_paused(True)
        for i in range(1,501):
            post(feeds,a,i,i*10_000_000)
            if i%16==0:
                APP.processEvents()
        self.assertEqual(verify(view,a,0),initial)
        for q in feeds:
            q.set_paused(False)
            self.assertEqual(q.status()["retired_rows"],250_000)
            self.assertEqual(q.status()["commits"],1)
        result = verify(view,a,250_000)
        self.assertEqual(result[0]["hit"],261999)
        self.assertEqual(result[3]["gaps"],[254503])


if __name__ == "__main__":
    unittest.main(verbosity=2)
