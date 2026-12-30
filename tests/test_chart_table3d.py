# -*- coding: utf-8 -*-
"""检查三维原始表格的标定、索引、生命周期与图鉴覆盖。"""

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
from shiboken6 import delete
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_volume_mask_spacing_and_snapshot(self):
        values = np.arange(24.).reshape(2,3,4)
        mask = np.zeros(values.shape,bool)
        mask[1,1,2] = True
        raw = dict(values=values, mask=mask, unit="K", axisUnits=["m"]*3,
                   origin=[10,20,30], spacing=[2,3,5], direction=[[0,-1,0],[1,0,0],[0,0,1]])
        w = self.view(t.single("slice3D",raw,"场"))
        table = w.create_data_table(w,series="场")
        model = table.model()
        self.assertEqual(model.rowCount(),24)
        row = lambda i: [model.index(i,c).data(Qt.AccessibleTextRole) for c in range(4)]
        self.assertEqual(row(18),["场","2, 1, 1","7 m, 24 m, 35 m","—"])
        self.assertEqual(row(19)[3],"19 K")
        snap = w.export_data(series=0)
        self.assertEqual(snap["cameraRevision"],w.camera.revision)
        snap["series"][0]["data"]["values"][1,1,3] = -1
        self.assertEqual(row(19)[3],"19 K")
        self.assertTrue(w.set_series_data("场",dict(raw,values=values+100)))
        self.assertEqual(row(19)[3],"19 K")
        self.assertTrue(table.refresh())
        self.assertEqual(row(19)[3],"119 K")
        self.assertEqual(w.export_data()["series"][0]["revision"],1)
        with self.assertRaises(KeyError):
            w.export_data(series="未知")
        with self.assertRaises(ValueError):
            w.export_data("visible")

    def test_all_spatial(self):
        from demo.chart_lab.atlas.catalog import ENTRIES
        from demo.chart_lab.atlas.player import Player
        for entry in ENTRIES[:24]:
            with self.subTest(key=entry.key):
                p = Player(entry)
                v = p.widget
                try:
                    t1 = v.create_data_table(v)
                    m = t1.model()
                    self.assertTrue(m.rowCount())
                    for end in m.ends:
                        for i in (0,end//2,end-1):
                            for c in range(4):
                                self.assertTrue(m.index(i,c).data(Qt.AccessibleTextRole))
                    self.assertTrue(p.advance())
                    self.assertTrue(p.advance(local=True))
                    self.assertTrue(t1.refresh())
                    self.assertEqual(v.export_data()["camera"],v.camera.snapshot())
                finally:
                    delete(v)

    def test_decreasing_axes_and_mesh(self):
        w = self.view(t.single("surface3D",dict(x=[5.,2.],y=[2.,1.],values=[[1.,2.],[3.,4.]]),
                               exaggeration=4.))
        m = w.create_data_table(w).model()
        self.assertEqual([m.index(0,c).data() for c in (1,2,3)],["0, 0","5, 2","1"])
        w.set_option(t.single("mesh3D",dict(V=[[1,0,0],[0,1,0],[0,0,1]],F=[[0,1,2]],
                                             location="face",values=[6],ids=["F"])))
        table = w.create_data_table(w)
        m = table.model()
        self.assertNotEqual(m.index(0,0).data(),m.index(3,0).data())
        self.assertEqual([m.index(3,c).data() for c in (1,2,3)],["F","0, 1, 2","6"])

    def test_network_and_destroyed(self):
        w = Chart3DWidget()
        w.set_option(t.single("network3D",dict(nodes=[dict(id="A",position=[0,1,2]),
                                                     dict(id="B",position=[2,1,1])],
                                              edges=[dict(source="A",target="B",weight=2)])))
        table = w.create_data_table()
        delete(w)
        self.assertFalse(table.refresh())
        m = table.model()
        self.assertEqual(m.rowCount(),3)
        self.assertEqual(m.index(2,2).data(),"A, B")
        delete(table)


if __name__ == "__main__":
    unittest.main(verbosity=2)
