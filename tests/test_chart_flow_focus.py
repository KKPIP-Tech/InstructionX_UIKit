# -*- coding: utf-8 -*-
"""桑基图流带收支和关联更新。"""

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

    def network(self,kind="sankey",**options):
        nodes = [dict(id=i,name=str(i)) for i in range(5)]
        links = [dict(id=k,source=a,target=b,value=v)
                 for k,(a,b,v) in enumerate(((0,2,4),(1,2,8),(2,3,6),(2,4,5)))]
        data = dict(nodes=nodes,links=links)
        rule = dict(type=kind,name="T",chartMode="network",relationFrame=True,data=data,**options)
        return self.view(dict(series=[rule],keyboardNavigation=True,animation=False))

    def test_trace_and_focus(self):
        w = self.network()
        r = w.series_renderers[0]
        for shape,hit in r._hits:
            self.assertEqual(list(hit["id"]),w.item_at(hit["pos"])["id"])
            self.assertTrue(shape.contains(hit["pos"]))
        node = r._hits[6][1]
        self.assertEqual((node["incoming"],node["outgoing"],node["balance"]),(12,11,1))
        first = r._hits[0][1]
        self.assertAlmostEqual(first["targetShare"],1/3)
        self.assertEqual(first["sourceShare"],1.)
        r.hover_item(first["pos"])
        self.assertEqual(r._focus(),({0,2,3,4},{0,2,3}))
        r.hover_item(None)
        self.assertEqual(r._focus(),(None,None))
        r.activate_item(node)
        self.assertEqual(r._focus(),(set(range(5)),set(range(4))))
        self.assertFalse(w.export_image().isNull())
        w.update_option(dict(chartStyle=dict(preset="monitor")))
        w._layout_all()
        self.assertEqual(w.series_renderers[0].active,("node",2))

    def test_topology_and_cascade_removal(self):
        w = self.network()
        r = w.series_renderers[0]
        prior = r.columns
        w.patch_series_data(0,dict(links={0:dict(value=6)}),base_revision=0,revision=1)
        w._layout_all()
        self.assertIs(prior,r.columns)
        self.assertEqual(r.income[2],14)
        self.assertTrue(w.patch_series_data(0,dict(removeNodes=[0],addNodes=[dict(id=8,name="D")],
                        addLinks=[dict(id=8,source=8,target=2,value=5)]),base_revision=1,revision=2))
        w._layout_all()
        self.assertNotIn(0,r._keys)
        self.assertNotIn(0,r._edges)
        self.assertEqual(r.income[r._keys.index(2)],13)
        before = w.option()
        with self.assertRaises(ValueError):
            w.patch_series_data(0,dict(addLinks=[dict(id=19,source=3,target=8)]),base_revision=2,revision=3)
        self.assertEqual(w.option(),before)
        with self.assertRaises(ValueError):
            w.patch_series_data(0,dict(removeNodes=[-1]),base_revision=2,revision=3)
        self.assertEqual(w.option(),before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
