# -*- coding: utf-8 -*-
"""色标量程、无效输入、越界和查表复用。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.intensity import Scale
from InstructionX_UIKit.theme import T

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ColorRanges(unittest.TestCase):
    def test_domain(self):
        palette = [T("color.primary")]
        for dtype in ("uint8","int16","int32","float32","float64"):
            values = np.array([2,70,50,55,100],dtype=dtype)
            for keep in ([0,1,1,1,0],[1]*5,[0]*5,[0,1,0,0,0]):
                mask = np.array(keep,bool)
                a = Scale({},values,mask,palette)
                b = Scale(dict(colorScale=dict(min=51,max=65)),values,mask,palette)
                self.assertEqual(a.domain,{(1,1,1,1,1):(2,100),(0,1,1,1,0):(50,70),
                                           (0,1,0,0,0):(70,71),(0,)*5:(0,1)}[tuple(keep)])
                self.assertEqual((b.under,b.over),(np.any(values[mask]<51),np.any(values[mask]>65)))
                self.assertEqual(a.lut.tobytes(),b.lut.tobytes())
                self.assertFalse(b.lut.flags.writeable)
                self.assertTrue(np.shares_memory(a.lut,b.lut))
        a = np.array([-2,0,1,5,np.nan,1e5])
        mask = np.isfinite(a)
        b = Scale(dict(colorScale=dict(type="log",max=32.)),a,mask,palette)
        self.assertEqual(b.domain,(1.,32.))
        self.assertTrue(b.over)
        self.assertFalse(b.under)

    def test_lut(self):
        colors = [T("color.primary"),T("color.danger")]
        def use():
            return Scale(dict(colorScale=dict(colors=colors)),np.array([.5]),np.array([True]),colors)
        a = use()
        colors.reverse()
        b = use()
        self.assertNotEqual(a.lut.tobytes(),b.lut.tobytes())
        np.testing.assert_array_equal(a.lut[0],b.lut[-1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
