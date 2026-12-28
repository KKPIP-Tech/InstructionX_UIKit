# -*- coding: utf-8 -*-
"""重型场景输入验明原始规模、独立更新及补丁等价。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_space_inputs import SpaceInput
from InstructionX_UIKit.charts.frames import revise
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Inputs(unittest.TestCase):
    def test_j(self):
        for key in ("J01","J02","J03","J04"):
            workload = SpaceInput(key)
            a,b = workload.snapshot(0),workload.snapshot(1)
            if key=="J01":
                self.assertEqual(a["vertices"].shape,(100000,3))
                self.assertEqual(a["ids"].shape,(100000,))
                np.testing.assert_allclose(np.diff(a["vertices"][1:101,0]),.001,atol=1e-9)
                self.assertGreater(np.count_nonzero(a["vertices"]!=b["vertices"]),99000)
            elif key=="J02":
                self.assertEqual(a["Z"].shape,(256,256))
                self.assertNotEqual(a["Z"][100,100],b["Z"][100,100])
            elif key=="J03":
                self.assertEqual(a["F"].shape,(200000,3))
                self.assertEqual(a["F"].max(),len(a["V"])-1)
                np.testing.assert_array_equal(a["F"],b["F"])
            else:
                self.assertEqual(a["U"].shape,(32**3,3))
                self.assertTrue(np.all(a["U"][:,2]!=b["U"][:,2]))

    def test_k(self):
        for key in ("K01","K02","K03"):
            workload = SpaceInput(key)
            self.assertEqual(workload.snapshot(2)["values"].nbytes,128**3*2)
        workload = SpaceInput("K04")
        data = workload.snapshot(0)
        self.assertEqual(data["values"].shape,(256,)*3)
        delta = workload.patches(3)
        blocks = delta["blocks"]
        self.assertEqual(len(blocks),8)
        self.assertEqual(sum(b["values"].nbytes for b in blocks),524288)
        result = revise(data,delta)
        np.testing.assert_array_equal(result["values"],workload.snapshot(3)["values"])
        self.assertFalse(np.array_equal(data["values"],result["values"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
