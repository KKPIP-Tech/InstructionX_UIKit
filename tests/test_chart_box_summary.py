# -*- coding: utf-8 -*-
"""区分须线、五数、异常点、原始样本量和近似分位数。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor
from InstructionX_UIKit.charts.cartesian_style import enabled, geometry
from InstructionX_UIKit.charts.primitives import Shape,Label
from InstructionX_UIKit.charts.canvas_map import _CanvasStyled
from InstructionX_UIKit.charts.templates import percent_bar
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

    def test_samples(self):
        row = dict(value=[1,2,4,5,6],outliers=[-20,26],count=120,approximate=True)
        o = dict(type="boxplot",data=[row,None,[2,3,5,7,9]],medianLineStyle=dict(width=4.),
                 whiskerStyle=dict(width=1.),outlierStyle=dict(symbol="diamond"))
        cfg = dict(series=[o],xAxis=dict(type="category",data=["甲","乙","丙"]),animation=False)
        legacy = self.view(cfg)
        self.assertEqual(legacy.series_renderers[0].value_at_index(0)["value"],4)
        self.assertLess(legacy.primary_coord().y_axis.vmax,26)
        w = self.view(dict(cfg,chartStyle=dict(preset="analysis")))
        r, = w.series_renderers
        c = w.primary_coord()
        self.assertLessEqual(c.y_axis.vmin,-20)
        self.assertGreaterEqual(c.y_axis.vmax,26)
        self.assertEqual(len(r._items),2)
        self.assertIsNone(r.value_at_index(1))
        hit = r.hit_test(c.map_point(0,26))
        self.assertEqual((hit["kind"],hit["value"],hit["outlierIndex"]),("outlier",26,1))
        self.assertEqual(hit["summary"],row["value"])
        self.assertEqual(r.value_at_index(0)["value"],row["value"])
        text = value_text(w,r,r.value_at_index(0))
        self.assertIn("≈",text)
        self.assertIn("n=120",text)
        g = geometry(r,1.)
        self.assertEqual(sum(x.width==4. for x in g.items),2)
        self.assertTrue(g.canvas().commands)
        self.assertFalse(w.export_image().isNull())
        w.set_view_range(1,2)
        w._layout_all()
        self.assertEqual([it["index"] for it in r._items],[2])
        self.assertEqual(r.value_at_index(1)["value"],[2.,3.,5.,7.,9.])

    def test_atomic(self):
        row = dict(value=[1.,2.,4.,5.,6.],outliers=[9.],count=30)
        w = self.view(dict(chartStyle=dict(preset="analysis"),animation=False,
                           series=[dict(type="boxplot",data=[row])]))
        for bad in [dict(value=[5,1,2,3,4]),dict(outliers=[float("nan")]),
                    dict(approximate=1),dict(count=1.7)]:
            with self.assertRaises(ValueError):
                w.set_series_data(0,[dict(row,**bad)])
        self.assertEqual(w.option()["series"][0]["data"],[row])
        with self.assertRaisesRegex(ValueError,"正值"):
            w.set_option(dict(chartStyle=dict(preset="analysis"),yAxis=dict(type="log"),
                              series=[dict(type="boxplot",data=[dict(row,outliers=[-1.])])]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
