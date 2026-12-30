# -*- coding: utf-8 -*-
"""超大坐标虚线穿越视口时保留相位，远端不会产生海量线段。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPointF,QRectF
from InstructionX_UIKit.charts.primitives import _dash_path
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Dashes(unittest.TestCase):
    def test_far_outside(self):
        plot = QRectF(0,0,98,60)
        for x in [1.e6,1.e12,1.e30]:
            for reverse in (True,False):
                a,b = QPointF(-x,24),QPointF(x,24)
                path = _dash_path([b,a] if reverse else [a,b],plot,1.,"dashed")
                self.assertTrue(26<=path.elementCount()<=32)
                self.assertTrue(plot.adjusted(-2,-2,2,2).contains(path.pointAtPercent(.5)))
                for y in (-10.,1000.):
                    path = _dash_path([QPointF(-x,y),QPointF(x,y)],plot,.00001,"dotted")
                    self.assertTrue(path.isEmpty())

    def test_phase(self):
        p = _dash_path([QPointF(-14,0),QPointF(2,0),QPointF(2,11)],QRectF(0,0,98,60),1.,"dashed")
        coords = [(p.elementAt(i).x,p.elementAt(i).y) for i in range(p.elementCount())]
        self.assertEqual(coords,[(0.,0.),(2.,0.),(2.,2.),(2.,5.),(2.,9.)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
