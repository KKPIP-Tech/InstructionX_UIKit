# -*- coding: utf-8 -*-
"""五个工作台的实时节拍、复制脚本、暂停和相同时间的数据等价。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
import numpy as np
from shiboken6 import delete
from demo.chart_lab.window import LabWindow, create_session, SCENES, script
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class LabRates(unittest.TestCase):
    def test_window_and_copy(self):
        w = LabWindow()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.addCleanup(w.close)
        w.show()
        self.assertEqual(w.current.clock.rate,60)
        w.current.rate.setCurrentIndex(1)
        for key in SCENES:
            with self.subTest(key=key):
                w.select(key)
                v = w.current
                self.assertEqual(v.clock.rate,30)
                self.assertTrue(v.clock.isActive())
                v.set_paused(True)
                v.rate.setCurrentIndex(0)
                self.assertEqual(v.clock.rate,60)
                self.assertFalse(v.clock.isActive())
                v.rate.setCurrentIndex(1)
                before = v.sequence
                v._tick(.2)
                self.assertEqual(v.sequence,before)
                source = script(key,30)
                self.assertIn("view.rate.setCurrentIndex(1)",source)
                self.assertNotIn("from .",source)
                ns = dict(__name__="preview")
                exec(compile(source,"工作台","exec"),ns)
                demo = ns[key.title()]()
                try:
                    demo.advance(.01)
                    self.assertAlmostEqual(demo.phase,1.+10./demo.cadence)
                finally:
                    delete(demo)
        w.hide()
        w.current.set_paused(False)
        self.assertFalse(w.current.clock.isActive())
        w.show()
        self.assertTrue(w.current.clock.isActive())
        w.current.on_ui_deactivated()
        self.assertFalse(w.current.clock.isActive())
        with self.assertRaises(ValueError):
            script("monitor",75)

    def test_equivalent_time(self):
        def state(v,k):
            if k=="monitor":
                return v.y
            if k=="engineering":
                return v.intensity
            if k=="business":
                return v.budget.option()["series"][0]["data"][-2]["value"]
            if k=="finance":
                return v.bars[0]
            return v.values["values"]
        for k in SCENES:
            with self.subTest(key=k):
                slow,fast = create_session(k,None),create_session(k,None)
                try:
                    initial = state(slow,k)
                    slow.advance(1/30)
                    fast.advance(1/60)
                    self.assertFalse(np.allclose(initial,state(fast,k),equal_nan=True))
                    fast.advance(1/60)
                    self.assertEqual((slow.sequence,fast.sequence),(2,3))
                    self.assertAlmostEqual(slow.phase,fast.phase)
                    np.testing.assert_allclose(state(slow,k),state(fast,k),atol=1.e-10)
                    if k=="monitor":
                        slow.readout(slow.x[24])
                        self.assertIn(f"{slow.y[24]:.2f}",slow.status.text())
                        self.assertEqual(slow.timeline._links.bounds,(slow.x[-100],slow.x[-1]))
                    if k=="engineering":
                        self.assertTrue(np.isnan(slow.intensity[15]).all())
                finally:
                    delete(slow)
                    delete(fast)


if __name__ == "__main__":
    unittest.main(verbosity=2)
