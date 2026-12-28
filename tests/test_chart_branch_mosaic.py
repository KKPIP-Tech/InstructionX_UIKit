# -*- coding: utf-8 -*-
"""矩形树图目录点击、窄屏标签和版式变动。"""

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

    def test_folder_and_empty(self):
        w = self.view_tree("treemap",breadcrumb=dict(show=True,rootLabel="目录"))
        r = w.series_renderers[0]
        for rect,hit in r._hits:
            self.assertEqual(w.item_at(hit["pos"])["path"],list(hit["path"]))
        r.activate_item(r._hits[0][1])
        w._layout_all()
        self.assertEqual(r.current_path,("x",))
        self.assertEqual([h["name"] for _,h in r._hits if h["kind"]=="breadcrumb"],["目录","X"])
        self.assertTrue(w.patch_series_data(0,dict(paths=[dict(path=["x",1],remove=True),
                                                        dict(path=["x",2],remove=True)]),
                                            base_revision=0,revision=1))
        w._layout_all()
        self.assertEqual(r.nodes[("x",)]["value"],0)
        self.assertEqual([h["kind"] for _,h in r._hits],["breadcrumb"]*2)
        r.activate_item(w.item_at(r._hits[0][0].center()))
        self.assertEqual(r.current_path,())
        w._layout_all()
        self.assertTrue(all(h["path"][0]=="y" for _,h in r._hits))

    def test_resize_and_selection(self):
        w = self.view_tree("treemap",gap=0,minLabelArea=800)
        r = w.series_renderers[0]
        for rect,hit in r._hits:
            if hit["path"]==("x",1):
                r.activate_item(hit)
        w.resize(292,255)
        w.set_series_data(0,self.data()[::-1])
        w._layout_all()
        self.assertEqual([h["path"] for _,h in r._hits if h["selected"]],[("x",1)])
        self.assertFalse(w.export_image(size=(268,365)).isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
