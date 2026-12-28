# -*- coding: utf-8 -*-
"""树节点尺寸由宿主给出，统一 Canvas、命中与导出。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt,QPointF
from InstructionX_UIKit.charts.canvas_relations import CanvasTreeView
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

    def test_sizes(self):
        data = [dict(name="树",children=[dict(name="甲",symbolSize=38.),dict(name="乙",symbolSize=0.)])]
        s = dict(name="树图",type="tree",data=data)
        w = self.view(dict(chartStyle=dict(preset="monitor"),animation=False,series=[s]))
        r = w.series_renderers[0]
        self.assertEqual([n.symbol_size for n,_ in r._nodes],[8,38,0])
        self.assertEqual(r.hit_test(r._nodes[1][1]-QPointF(18.,0.))["name"],"甲")
        view=CanvasTreeView(r,None)
        view.set_geometry(r,1)
        self.assertEqual(len(view._dots),2)
        self.assertFalse(w.export_image().isNull())
        old=self.view(dict(animation=False,series=[s]))
        self.assertEqual([n.symbol_size for n,_ in old.series_renderers[0]._nodes],[8,8,8])


if __name__ == "__main__":
    unittest.main(verbosity=2)
