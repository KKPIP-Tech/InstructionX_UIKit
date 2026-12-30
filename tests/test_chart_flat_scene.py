# -*- coding: utf-8 -*-
"""满幅长曲线、监控与工程波形的独立输入、原始下标和断点。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_flat_scene import chart_scene, Waveforms

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Inputs(unittest.TestCase):
    def test_waves(self):
        for key, lanes, bands in (("B06",4,0),("D01",4,2),("E01",8,0)):
            source = Waveforms(key)
            a,b = source.frame(3),source.frame(4)
            self.assertEqual(len(a),lanes+bands)
            for i in range(lanes):
                p = a[f"wave{i}"]
                self.assertEqual(len(p),20000)
                self.assertTrue(np.isnan(p).any())
                self.assertEqual(np.nanmax(p),1.94)
                np.testing.assert_equal(p[500:],b[f"wave{i}"][:-500])
                if i<bands:
                    x,lo,hi = a[f"band{i}"].T
                    np.testing.assert_equal(x,np.arange(20000))
                    np.testing.assert_equal(lo,p-.22)
                    np.testing.assert_equal(hi,p+.22)

    def test_commit(self):
        scene = chart_scene("D01","both")
        w = scene.window
        self.addCleanup(w.close)
        scene.write(5,5)
        self.assertEqual(w.data_status()["revisions"],{i:5 for i in range(6)})
        self.assertFalse(scene.source.send(w,4,4))
        self.assertEqual(w.data_status()["revisions"],{i:5 for i in range(6)})
        scene.move(8)
        self.assertTrue(w._links.cursor>0)

    def test_large(self):
        with self.assertRaises(ValueError):
            chart_scene("B03","data16")
        s = chart_scene("B03","view")
        w = s.window
        self.addCleanup(w.close)
        w.resize(780,460)
        w.show()
        APP.processEvents()
        self.assertTrue(np.isnan(s.source.values[750008]))
        self.assertEqual(s.source.values[750000],1.98)
        for n in (1,72,110,128,235):
            s.move(n)


if __name__ == "__main__":
    unittest.main(verbosity=2)
