# -*- coding: utf-8 -*-
"""关系图的拖动、后台迭代、代次和生命周期。"""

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
from PySide6.QtCore import QPoint
from InstructionX_UIKit.charts.force import relax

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

    @staticmethod
    def node(r,key):
        return next(info for _,info in r._hits if info.get("nodeId")==key)

    def test_drag_and_outdated_result(self):
        w = self.network("graph",layout="force",force=dict(iterations=32,seed=26))
        r = w.series_renderers[0]
        w.show()
        APP.processEvents()
        w._layout_all()
        first = self.node(r,0)["pos"].toPoint()
        target = first+QPoint(-32,35)
        generation = r._epoch
        events = []
        w.selection_changed.connect(events.append)
        QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,first)
        self.assertFalse(r._timer.isActive())
        QTest.mouseMove(w,target)
        QTest.mouseRelease(w,Qt.LeftButton,Qt.NoModifier,target)
        w._layout_all()
        self.assertEqual(events[-1]["kind"],"fixed")
        self.assertFalse(r._accept((generation,32,((.5,.5),)*5)))
        self.assertEqual(r._rejected,1)
        self.assertIn(0,r._pinned)
        pin = r._pinned[0]
        self.assertTrue(self.node(r,0)["pinned"])
        w.patch_series_data("T",dict(nodes={0:dict(symbolSize=31)}),base_revision=0,revision=1)
        w._layout_all()
        self.assertEqual(r._positions[0],pin)
        before = self.node(r,0)["pos"].toPoint()
        QTest.mousePress(w,Qt.LeftButton,Qt.NoModifier,before)
        QTest.mouseMove(w,before+QPoint(30,20))
        QTest.keyClick(w,Qt.Key_Escape)
        self.assertEqual(r._positions[0],pin)
        self.assertIsNone(r._drag)
        w.hide()
        self.assertFalse(r._timer.isActive())

    def test_links_and_deletion(self):
        w = self.network("graph",layout="circular",curveness=.16,draggable=True)
        r = w.series_renderers[0]
        node = self.node(r,0)
        events = []
        w.item_clicked.connect(events.append)
        QTest.mouseClick(w,Qt.LeftButton,Qt.NoModifier,node["pos"].toPoint())
        self.assertEqual(events[-1]["nodeId"],0)
        self.assertEqual(r._focus(),({0,2},{0}))
        self.assertIn("edgeId",w.item_at(r._hits[1][1]["pos"]))
        w.patch_series_data("T",dict(removeNodes=[0]),base_revision=0,revision=1)
        w._layout_all()
        self.assertNotIn(0,r._positions)
        self.assertNotIn(0,r._edges)
        self.assertIsNone(r.active)

    def test_worker_pause_settle_and_print(self):
        force = dict(seed=28,iterations=13,iterationsPerFrame=3)
        w = self.network("graph",layout="force",force=force,fixedPositions={0:[.27,.52]})
        r = w.series_renderers[0]
        w.show()
        QTest.qWait(55)
        w.on_ui_deactivated()
        paused = r._iteration
        QTest.qWait(56)
        self.assertEqual(paused,r._iteration)
        w.on_ui_activated()
        for _ in range(100):
            if r._iteration==13:
                break
            QTest.qWait(16)
        self.assertEqual(r._iteration,13)
        self.assertFalse(r._timer.isActive())
        self.assertEqual(r._positions[0],(.27,.52))
        positions = dict(r._positions)
        self.assertFalse(w.export_image(dpr=1.25).isNull())
        self.assertEqual(positions,r._positions)
        w.update_option(dict(chartStyle=dict(preset="report")))
        w._layout_all()
        self.assertEqual(positions,w.series_renderers[0]._positions)
        self.assertFalse(w.series_renderers[0]._timer.isActive())
        w.update_series(0,dict(layout="circular"))
        self.assertIsNone(w.series_renderers[0]._timer)

    def test_deterministic_and_bounded(self):
        args = (4,((.1,.2),(.8,.2),(.4,.3)),((0,1),(0,2)),(True,False,False),2,0,3,51)
        result = relax(*args)
        self.assertEqual(result[:2],(4,3))
        self.assertEqual(result,relax(*args))
        self.assertEqual(result[-1][0],(.1,.2))
        with self.assertRaises(ValueError):
            self.network("graph",layout="force",force=dict(iterationsPerFrame=100))


if __name__ == "__main__":
    unittest.main(verbosity=2)
