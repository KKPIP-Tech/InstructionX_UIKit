# -*- coding: utf-8 -*-
"""验证监控交接样例和读数格式，含缺测、错位采样、无效输入与窄窗口。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPointF,QRectF
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Readout(unittest.TestCase):
    def setUp(self):
        self.w=ch.ChartWidget()
        self.addCleanup(self.w.close)
        self.w.resize(620,410)
        self.w.set_option(dict(schema_version=1,chartStyle={"preset":"monitor"},animation=False,
             legend=dict(show=True,overflow="wrap"),tooltip=dict(trigger="axis"),
             xAxis=dict(type="value",name="秒"),yAxis=dict(type="value",name="kPa"),
             series=[dict(type="rangeArea",name="正常范围",areaStyle=dict(opacity=.18),
                          data=[[0,40,55],[1,42,56],[2,43,57]]),
                     dict(type="line",name="实测",showSymbol=False,data=[[0,46],[1,51],[2,59]])]))

    def read(self,x):
        self.w._layout_all()
        c=self.w.primary_coord()
        p=c.map_point(x,51.)
        self.w._tooltip_axis(p)
        return [v for _,_,v in self.w.tooltip._lines]

    def test_legacy_tooltip(self):
        calls = []

        class HostTooltip(ch.Tooltip):
            def show_at(self, pos, lines, marker_pos=None):
                calls.append(marker_pos)
                super().show_at(pos, lines, marker_pos)

        tip = HostTooltip(self.w, dict(trigger="axis"))
        self.w.tooltip = tip
        self.assertEqual(self.read(1), ["42–56 kPa", "51 kPa"])
        self.assertIsNotNone(calls[-1])
        self.assertIsNotNone(tip.focus_dot())
        tip.show_at(QPointF(20, 40), [(None, "序号", "1")])
        self.assertIsNone(tip.focus_dot())
        self.assertTrue(tip._crosshair)

    def test_example(self):
        w=self.w
        w.update_series("实测", {"lineStyle":{"width":2}})
        self.assertEqual(self.read(2),["43–57 kPa","59 kPa"])
        w.set_series_visible("实测",False)
        self.assertEqual(self.read(2),["43–57 kPa"])
        w.set_series_visible("实测",True)
        w.update_option({"tooltip":{"valueFormat":{"missingText":"NA"}}})
        w.set_series_data(0,[[0,40,55],[1,None,None],[2,43,97]])
        self.assertEqual(self.read(1),["NA","51 kPa"])
        self.assertEqual(len(w._series[0]._runs),2)
        self.assertGreaterEqual(w.primary_coord().y_axis.vmax,97.)
        self.assertEqual(self.read(2),["43–97 kPa","59 kPa"])
        w.set_series_data(1,[[0,45],[2,61]])
        self.assertEqual(self.read(1),["NA"])

    def test_precision(self):
        w=self.w
        w.update_series("实测", {"data":[[0,.5],[1,.52],[2,.5994]],
                            "valueFormat":{"precision":1,"percent":True,"unit":"%"}})
        self.assertEqual(self.read(2),["43–57 kPa","59.9%"])
        with self.assertRaisesRegex(ValueError,"precision"):
            w.update_series(1,dict(valueFormat=dict(precision=True)))
        with self.assertRaisesRegex(ValueError,"percent"):
            w.update_option({"tooltip":{"valueFormat":{"percent":1}}})
        self.assertEqual(self.read(2),["43–57 kPa","59.9%"])

    def test_bounds(self):
        w=self.w
        w.resize(228,160)
        w.tooltip.show_at(QPointF(222,151),[(w._series[0].color(),"片段"*44,"874.0 kPa")]*25)
        box,_,_,lines=w.tooltip._layout()
        self.assertTrue(QRectF(w.rect()).contains(box))
        self.assertLess(len(lines),25)
        self.assertEqual(len(w.tooltip._lines),25)
        self.assertIn("874.0 kPa",lines[0][2])
        self.assertIn("…",lines[-1][2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
