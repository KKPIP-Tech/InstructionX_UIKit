# -*- coding: utf-8 -*-
"""节点路径、叶子汇总、空目录和父级总量约束。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.primitives import Label
from InstructionX_UIKit.charts.readout import value_text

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

    def data(self):
        return [dict(id="x",name="X",value=80,children=[dict(id=1,name="A",value=20),
                                                      dict(id=2,name="B",value=30)]),
                dict(id="y",name="Y",children=[dict(id=1,name="A",value=50)])]

    def view_tree(self,kind="sunburst",**options):
        rule = dict(type=kind,name="T",chartMode="branches",data=self.data())
        return self.view(dict(series=[{**rule,**options}],keyboardNavigation=True,animation=False))

    def test_ancestors_and_return(self):
        w = self.view_tree()
        r = w.series_renderers[0]
        self.assertEqual(r._hits[0][1]["value"],50)
        self.assertEqual(r._hits[0][1]["percent"],50.)
        for _,h in r._hits:
            self.assertEqual(w.item_at(h["pos"])["path"],list(h["path"]))
        r.activate_item(r._hits[0][1])
        w._layout_all()
        self.assertEqual(r.current_path,("x",))
        self.assertTrue(w.patch_series_data(0,dict(paths=[
            dict(path=["x",1],set=dict(name="C",value=60)),dict(path=["x",2],remove=True),
            dict(path=["x"],append=dict(id=3,name="D",value=15))]),base_revision=0,revision=1))
        w.update_option(dict(chartStyle=dict(preset="monitor")))
        w._layout_all()
        r = w.series_renderers[0]
        self.assertEqual(r.current_path,("x",))
        self.assertEqual(r._hits[-1][1]["value"],75)
        self.assertEqual(r._hits[0][1]["name"],"C")
        self.assertFalse(w.drill_to(["x",2]))
        self.assertEqual(r.current_path,("x",))
        self.assertFalse(w.export_image(dpr=1.25).isNull())
        r.activate_item(w.item_at(r._geometry.plot.center()))
        self.assertEqual(r.current_path,())

    def test_focus_keeps_full_path(self):
        w = self.view_tree()
        QTest.keyClick(w,Qt.Key_End)
        self.assertEqual(w.focused_item()["path"],["y",1])
        new = self.data()[::-1]
        new[0]["children"][0]["name"] = "D"
        w.set_series_data(0,new)
        w._layout_all()
        self.assertEqual(w.focused_item()["path"],["y",1])
        self.assertEqual(w.focused_item()["name"],"D")
        w.drill_to(["y"])
        w.set_series_data(0,new[1:])
        w._layout_all()
        self.assertEqual(w.series_renderers[0].current_path,())

    def test_totals_and_rejected_updates(self):
        w = self.view_tree(valueMode="total")
        self.assertEqual(w.series_renderers[0]._hits[0][1]["value"],80)
        old = w.option()
        with self.assertRaises(ValueError):
            w.patch_series_data("T",dict(paths=[dict(path=["x",1],set=dict(value=200))]),
                                base_revision=0,revision=1)
        self.assertEqual(w.option(),old)
        x = dict(id="cycle")
        x["children"] = [x]
        with self.assertRaises(ValueError):
            w.set_option(dict(series=[dict(type="sunburst",chartMode="branches",data=[x])]))
        self.assertEqual(w.option(),old)
        with self.assertRaises(ValueError):
            w.patch_series_data(0,dict(paths=[dict(path=["z"],remove=True)]),base_revision=0,revision=1)
        self.assertEqual(w.option(),old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
