# -*- coding: utf-8 -*-
"""张量椭圆的原始半轴、顶点、退化标记和拾取。"""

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

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Styled(unittest.TestCase):
    def view(self,opt):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(760,436)
        w.set_option(opt)
        w._layout_all()
        return w

    def test_rotated(self):
        a = np.array([[1,1,4,1,-2],[2,1,3,0,3],[3,1,-1,.65,1.]])
        w = self.view(dict(animation=False,xAxis=dict(type="value",min=0,max=4),yAxis=dict(min=0,max=2),
                 series=[dict(type="tensorField",data=a,scaleMax=4,size=24.)]))
        r = w._series[0]
        index = 0
        for i,row in enumerate(a):
            center = r._coord.map_point(*row[:2])
            hit = w.item_at(center)
            self.assertEqual(hit["rawValue"],row.tolist())
            self.assertEqual(hit["degenerate"],i==1)
            glyph = r._geometry.items[index]
            if i==1:
                self.assertIsNone(hit["axes"])
                index += 1
                continue
            theta = np.arange(36)*np.pi/18
            v = np.array(hit["axes"]).T*np.clip(abs(np.asarray(hit["eigenvalues"]))/4.,0.,1.)*12.
            v[1] *= -1
            xy = (v@np.vstack((np.cos(theta),np.sin(theta)))).T+np.array(center.toTuple())
            curve = glyph.path
            self.assertEqual(curve.elementCount(),37)
            points = [[curve.elementAt(j).x,curve.elementAt(j).y] for j in range(len(xy))]
            np.testing.assert_allclose(points,xy,atol=1.e-9)
            index += 3


if __name__ == "__main__":
    unittest.main(verbosity=2)
