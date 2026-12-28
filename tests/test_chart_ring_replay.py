# -*- coding: utf-8 -*-
"""验证进度环换数后的绘制值、原始值和重复样本来源"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts import templates as t
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Replay(unittest.TestCase):
    def test_ring(self):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        def config(value,target):
            return t.progress_ring([dict(name="产线",value=value,target=target)])
        w.set_option(config(4,8))
        for i,(actual,goal,percent) in enumerate(((14,10,140.),(5,0,None),(2,10,20.)),1):
            data=config(actual,goal)["series"][0]["data"]
            self.assertTrue(w.submit_frame({"产线":data},sequence=i,timestamp_ns=i))
            w._layout_all()
            r=w.series_renderers[0]
            for angle in (25,120,250):
                p=r._pt(angle,(r._r_in+r._r_out)/2)
                hit=w.item_at(p)
                self.assertEqual((hit["rawValue"],hit["target"],hit["percent"]),(actual,goal,percent))
            self.assertEqual(w.option()["series"][0]["progress"]["value"],actual)
        data[0]["value"]=.95
        with self.assertRaises(ValueError):
            w.submit_frame({"产线":data},sequence=4,timestamp_ns=4)
        self.assertEqual(w.data_status()["revisions"],{0:3})

    def test_source(self):
        from InstructionX_UIKit.charts.links import describe
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.set_option(t.ecdf([1,2,3],name="样本"))
        new=t.ecdf([3,2,1,1],name="样本")["series"][0]["data"]
        w.set_series_data(0,new)
        w._layout_all()
        layer=w.series_renderers[0]
        point=w.primary_coord().map_point(1,.5)
        row=describe(w,layer,layer.hit_test(point))
        self.assertEqual(row["sourceIndex"],2)
        self.assertEqual(row["sourceIndices"],[2,3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
