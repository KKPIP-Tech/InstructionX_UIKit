# -*- coding: utf-8 -*-
"""整数色标的边界、对称域、负值与自动量程。"""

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


class Ranges(unittest.TestCase):
    def test_extrema(self):
        p = [T("color.primary")]
        for kind in ("uint8","uint16","int16","int32"):
            info = np.iinfo(kind)
            v = np.array([info.min,42,info.max],kind)
            for low, high in ((info.min,info.max), (info.min,info.max-1), (info.min+1,info.max)):
                for m in ([1,1,1],[0,1,0],[0]*3):
                    mask = np.array(m,bool)
                    for scale, prev in ((dict(min=low,max=high),None),({},(low,high)),
                                        (dict(min=low), (info.min,high))):
                        for mode in ("linear","diverging","piecewise"):
                            s = Scale(dict(colorScale=dict(type=mode,levels=[0.,1.],**scale)),v,mask,p,prev)
                            self.assertEqual(s.under, np.any(v[mask]<s.domain[0]))
                            self.assertEqual(s.over, np.any(v[mask]>s.domain[1]))
        self.assertFalse(Scale(dict(colorScale=dict(type="log",min=1,max=255)),
                               np.array([0,1],np.uint8), np.ones(2,bool),p).under)

    def test_auto(self):
        p = [T("color.primary")]
        v = np.array([1,8,255],np.uint8)
        domain = Scale(dict(colorScale=dict(auto=True)),v,np.array([1,1,0],bool),p,(0,255)).domain
        self.assertEqual(domain,(1,8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
