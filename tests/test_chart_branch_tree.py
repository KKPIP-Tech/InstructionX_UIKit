# -*- coding: utf-8 -*-
"""树图布局与折叠状态只跟随对应路径。"""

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

    def test_collapse_relayout_and_reuse(self):
        w = self.view_tree("tree")
        r = w.series_renderers[0]
        keep = r._layout_cache[("y",)]
        r.activate_item(r._hits[0][1])
        w._layout_all()
        self.assertEqual(r.closed,{("x",)})
        self.assertNotIn(("x",1),r._layout_cache)
        self.assertIs(r._layout_cache[("y",)],keep)
        w.patch_series_data(0,dict(paths=[dict(path=["x",1],set=dict(symbolSize=31))]),
                            base_revision=0,revision=1)
        w._layout_all()
        self.assertIs(r._layout_cache[("y",)],keep)
        self.assertTrue(r._hits[0][1]["collapsed"])
        w.update_series(0,dict(orient="BT",edge="orthogonal"))
        w._layout_all()
        r = w.series_renderers[0]
        self.assertTrue(r._hits[0][1]["collapsed"])
        r.activate_item(r._hits[0][1])
        w._layout_all()
        self.assertEqual(r.nodes[("x",1)]["size"],31)
        self.assertGreater(r._hits[0][1]["pos"].y(),r._hits[1][1]["pos"].y())

    def test_orient_and_drill(self):
        for orientation in ("LR","RL","TB","BT"):
            w = self.view_tree("tree",orient=orientation)
            r = w.series_renderers[0]
            for shape,info in r._hits:
                self.assertEqual(w.item_at(info["pos"])["path"],list(info["path"]))
            self.assertTrue(w.drill_to(["x"]))
            self.assertFalse(w.export_image(size=(337,234)).isNull())
            w._layout_all()
            self.assertEqual({h["path"][0] for _,h in r._hits if h["kind"]=="node"},{"x"})

    def test_invalid_reference(self):
        w = self.view_tree("tree")
        with self.assertRaises(ValueError):
            w.set_series_data(0,[dict(id=2),dict(id=2)])
        with self.assertRaises(ValueError):
            w.update_series(0,dict(orient="XYZ"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
