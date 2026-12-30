# -*- coding: utf-8 -*-
"""只读数据表读数、语言作用域和快照生命周期。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit import set_language
from PySide6.QtCore import Qt
from shiboken6 import delete
from demo.chart_lab.atlas.catalog import ENTRIES
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Table(unittest.TestCase):
    def test_readable(self):
        w = ch.ChartWidget()
        w.set_option(dict(xAxis=dict(type="category",data=["一","二","三"]),title=dict(text="曲线"),
                          animation=False,series=[dict(type="line",valueFormat=dict(unit="m",precision=2,
                                                    missingText="NA"),name="a",data=[0,None,2])]))
        tab = w.create_data_table()
        self.addCleanup(tab.close)
        m = tab.model()
        self.assertEqual(tab.accessibleName(),"曲线")
        self.assertEqual((m.rowCount(),m.columnCount()),(3,4))
        self.assertFalse(m.flags(m.index(0,0)) & Qt.ItemIsEditable)
        self.assertEqual(m.index(1,3).data(Qt.AccessibleTextRole),"NA")
        self.assertEqual(m.index(2,2).data(),"三")
        self.assertEqual(m.index(2,3).data(),"2.00 m")
        set_language("en",root=tab)
        self.assertEqual(m.headerData(1,Qt.Horizontal),"Source index")
        w.set_series_data("a",[0,1,5])
        self.assertEqual(m.index(2,3).data(),"2.00 m")
        self.assertTrue(tab.refresh())
        self.assertEqual(m.index(2,3).data(),"5.00 m")
        delete(w)
        self.assertFalse(tab.refresh())
        self.assertEqual(m.index(2,3).data(),"5.00 m")

    def test_matrix(self):
        w = ch.ChartWidget()
        w.set_option(dict(animation=False,xAxis=dict(type="value"),series=[
            dict(type="scalarField",data=dict(x=[4,2,1],y=[0,1],values=[[0,1,2],[3,4,5]],mask=[[1,0,0],[0,0,0]]))]))
        for scope in ("visible","raw"):
            table=w.create_data_table(w,scope=scope,headers=["S","I","X","V"])
            m=table.model()
            self.assertEqual(m.rowCount(),6)
            self.assertEqual(m.index(0,1).data(),"0, 0")
            self.assertEqual(m.index(0,3).data(),"—")
            self.assertEqual(m.index(5,3).data(),"5")
            self.assertEqual(m.headerData(3,Qt.Horizontal),"V")
        delete(w)

    def test_all(self):
        for e in ENTRIES[24:]:
            with self.subTest(entry=e.key):
                p = Player(e)
                try:
                    for c in p.views:
                        c.resize(873,463)
                        for scope in ("raw","visible","summary"):
                            m = c.create_data_table(c,scope=scope).model()
                            for j in (0,m.rowCount()//2,m.rowCount()-1):
                                if j>=0 and m.rowCount():
                                    for k in range(4):
                                        self.assertIsInstance(m.index(j,k).data(Qt.AccessibleTextRole),str)
                finally:
                    delete(p.widget)


if __name__ == "__main__":
    unittest.main(verbosity=2)
