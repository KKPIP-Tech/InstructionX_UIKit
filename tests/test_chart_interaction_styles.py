# -*- coding: utf-8 -*-
"""图表系列的交互态、图例、恢复和导出。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Interaction(unittest.TestCase):
    def setUp(self):
        self.w = w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(680,432)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.config = dict(animation=False,chartStyle=dict(preset="analysis"),series=[
            dict(type="line",name="a",data=[[1,1],[2,2],[3,3]],emphasis={"lineStyle":{"width":4,"color":"gold"}},
                 select={"lineStyle":{"width":0,"color":"red"},"showSymbol":False},blur={"lineStyle":{"width":1}}),
            dict(type="rangeArea",name="b",data=[[1,4,6],[2,5,7],[3,4,7]],emphasis={"areaStyle":{"opacity":.5}},
                 select={"areaStyle":{"opacity":.8}},blur={"areaStyle":{"opacity":.02}})])
        w.set_option(self.config)
        w.show()
        APP.processEvents()

    def test_priority_and_leave(self):
        w = self.w
        a,b = w.series_renderers
        p = w.primary_coord().map_point(2,2)
        q = w.primary_coord().map_point(2,6)
        w._hover_extensions(p)
        self.assertEqual(a.opt["lineStyle"]["width"],4)
        self.assertEqual(b.opt["areaStyle"]["opacity"],.02)
        self.assertEqual(w.legend._item_color("a"),QColor("gold"))
        w._hover_extensions(None)
        self.assertEqual(b.opt["areaStyle"]["opacity"],.25)
        self.assertNotIn("color",a.opt["lineStyle"])
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,p.toPoint())
        self.assertTrue(w.is_series_selected("a"))
        w._hover_extensions(q)
        self.assertFalse(a.opt["showSymbol"])
        self.assertEqual(a.opt["lineStyle"]["width"],0)
        self.assertEqual(b.opt["areaStyle"]["opacity"],.5)
        w._hover_extensions(None)
        self.assertEqual(w.option(),self.config)
        self.assertTrue(w.is_series_selected(0))
        self.assertEqual(a.color(),QColor("red"))
        self.assertEqual(b.opt["areaStyle"]["opacity"],.02)
        w.set_series_visible("a",False)
        self.assertEqual(b.opt["areaStyle"]["opacity"],.25)
        w.set_series_visible("a",True)
        self.assertEqual(b.opt["areaStyle"]["opacity"],.02)
        self.assertTrue(w.set_series_selected(0,None))
        self.assertFalse(w.is_series_selected(0))
        self.assertEqual(a.opt["showSymbol"],"auto")

    def test_input_and_export(self):
        w = self.w
        img = w.export_image()
        self.assertTrue(w.set_series_selected("b"))
        self.assertNotEqual(w.export_image(),img)
        self.assertTrue(w.set_series_data("b",[[1,5,7],[2,4,6],[3,2,4]],revision=5))
        self.assertTrue(w.is_series_selected("b"))
        w.set_series_selected(1,False)
        self.assertEqual(w.option()["series"][1]["data"][0],[1,5,7])
        self.assertEqual(w.data_status()["revisions"][1],5)
        w.set_series_selected(0)
        w.update_series(0,{"select":{"lineStyle":{"width":3}}})
        self.assertEqual(w.series_renderers[0].opt["lineStyle"]["width"],3)
        w.update_option({"title":{"text":"图"}})
        self.assertTrue(w.is_series_selected("a"))
        w.update_option({"series":self.config["series"]})
        self.assertFalse(w.is_series_selected("a"))
        self.assertFalse(w.set_series_selected(-1))
        self.assertFalse(w.set_series_selected("a",0))

    def test_legacy(self):
        w = self.w
        w.set_option(dict(series=self.config["series"][:1],animation=False))
        self.assertFalse(w.set_series_selected(0))
        w._hover_extensions(w.primary_coord().map_point(2,2))
        self.assertNotIn("lineStyle",w.series_renderers[0].opt)
        self.assertTrue(w.is_series_visible("a"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
