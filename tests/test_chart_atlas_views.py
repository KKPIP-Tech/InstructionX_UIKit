# -*- coding: utf-8 -*-
"""覆盖图鉴中全部三维视图的标准方向、默认方向、投影与取景。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
from InstructionX_UIKit.charts.three.grid import axis_layout
from InstructionX_UIKit.charts.three.camera import FACES
from InstructionX_UIKit.charts.axes import chart_font
from InstructionX_UIKit.theme import T
from PySide6.QtGui import QFontMetricsF
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class SpatialEntries(unittest.TestCase):
    def test_frames(self):
        fm = QFontMetricsF(chart_font(T("font.xs")))
        for e in ENTRIES[:24]:
            p=Player(e)
            w=p.widget
            try:
                for width,height in ((812,395),(588,280)):
                    w.resize(width,height)
                    w._layout_children()
                    for lens in ("orthographic","perspective"):
                        for key in [None,*FACES]:
                            with self.subTest(key=e.key,size=width,projection=lens,face=key):
                                if key:
                                    w.camera.align(key,flip=False)
                                else:
                                    w.camera.set_camera(dict(yaw=.63,tilt=.43))
                                w.camera.set_camera(dict(projection=lens))
                                q=w.projection()
                                lab,_=axis_layout(w,q,fm)
                                actual={a for a,n,t,r in lab if n}
                                expected={0,1,2}-({"XYZ".index(key[-1])} if key else set())
                                self.assertEqual(actual,expected)
                                vertices=np.vstack([b.vertices.reshape(-1,3)
                                                    for k,b in w._draw_batches() if k[0]<0])
                                screen=q.project(vertices)
                                self.assertGreaterEqual(screen[:,1].min(),q.plot.top()-1.)
                                self.assertLessEqual(screen[:,1].max(),q.plot.bottom()+1.)
                                self.assertGreaterEqual(screen[:,0].min(),q.plot.left()-1.)
                                self.assertLessEqual(screen[:,0].max(),q.plot.right()+1.)
            finally:
                delete(w)


if __name__ == "__main__":
    unittest.main(verbosity=2)
