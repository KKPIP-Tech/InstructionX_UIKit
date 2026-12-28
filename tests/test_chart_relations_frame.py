# -*- coding: utf-8 -*-
"""关系帧完整性、稳定编号与分离旧配置回放。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Relations(unittest.TestCase):
    def test_relations(self):
        nodes=[dict(id=5,name="A"),dict(id=8,name="B"),dict(id=11,name="C")]
        links=[dict(id="x",source=5,target=8,value=2),dict(id="y",source=5,target=11,value=3)]
        for kind in ("sankey","graph","chord"):
            v=ch.ChartWidget()
            self.addCleanup(v.close)
            v.set_option(dict(animation=False,series=[dict(name="a",type=kind,relationFrame=True,
                               data=dict(nodes=nodes,links=links))]))
            v._layout_all(force=True)
            self.assertTrue(v.patch_series_data("a",dict(links={"x":dict(value=11)}),
                                                base_revision=0,revision=1))
            v._layout_all(force=True)
            if kind=="sankey":
                self.assertEqual(v.series_renderers[0]._nodes[0]["value"],14)
            if kind=="graph":
                self.assertEqual(v.series_renderers[0]._edges,[(0,1),(0,2)])
            with self.assertRaises(ValueError):
                v.submit_frame({"a":dict(nodes=nodes[:2],links=links)},sequence=8,timestamp_ns=10)
            self.assertEqual(v.data_status()["revisions"],{0:1})
            self.assertEqual(v.option()["series"][0]["data"]["links"][0]["value"],11)

    def test_old_links(self):
        for kind in ("sankey","graph"):
            v=ch.ChartWidget()
            self.addCleanup(v.close)
            v.set_option(dict(animation=False,series=[dict(type=kind,data=["A","B"],
                         links=[dict(source="A",target="B",value=4)])]))
            v._layout_all(force=True)
            self.assertEqual(len(v.series_renderers[0]._nodes),2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
