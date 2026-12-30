# -*- coding: utf-8 -*-
"""热力、分区的有效性、可见范围与颜色块缓存。"""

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
from InstructionX_UIKit.charts import anchors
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

    def test_heat(self):
        rows = [dict(value=[0,0,None],id=50),[1,0,0],[2,0,-3],[3,0,7]]
        config = dict(type="diverging",show=True,filter=[-5,3])
        w = self.view(dict(animation=False,chartStyle=dict(preset="analysis"),
                           xAxis=dict(type="category",data=list("甲乙丙丁")),
                           yAxis=dict(type="category",data=["气温"]),
                           series=[dict(type="heatmap",data=rows,colorScale=config,label=dict(show=True))]))
        r, = w.series_renderers
        self.assertEqual(r._cell_scale.domain,(-7,7))
        self.assertEqual(r._cell_rows,[0,1,2])
        self.assertNotEqual(r._cells[0]["color"],r._cells[1]["color"])
        for i in range(3):
            info = anchors.point(r,i)
            hit = w.item_at(info["pos"])
            self.assertEqual(hit["missing"],i==0)
            self.assertEqual(hit["value"],[None,0,-3][i])
            self.assertEqual(hit["dataIndex"],i)
        self.assertEqual(w.export_data("visible")["series"][0]["sourceIndices"],[0,1,2])
        self.assertTrue(geometry(r,1.).margin.canvas().commands)
        self.assertIsNone(w.item_at(w.primary_coord().map_point(3,0)))
        for invalid in [dict(filter=[4,3]),dict(type="diverging",center=float("nan")),dict(missingColor="!")]:
            with self.assertRaises(ValueError):
                w.update_series(0,dict(colorScale=invalid))

    def test_cached_tile(self):
        n = 64
        labels = [str(i) for i in range(n)]
        data = [[i,j,float((i+j)%10)] for j in range(n) for i in range(n)]
        opt = dict(chartStyle=dict(preset="analysis"),animation=False,
                   xAxis=dict(type="category",data=labels),yAxis=dict(type="category",data=labels),
                   series=[dict(type="heatmap",gap=0.,data=data,colorScale=dict(min=0.,max=10.))])
        w = self.view(opt)
        r, = w.series_renderers
        self.assertEqual(len(geometry(r,1.).items),4)
        before = {key:item[1].cacheKey() for key,item in r._tile_cache.items()}
        self.assertTrue(w.patch_series_data(0,dict(start=6,end=7,rows=[[6,0,9.]]),
                                            base_revision=0,revision=1))
        image = w.export_image()
        # 导出在独立布局上进行；显式推动当前视口的下一次几何同步。
        w._layout_all()
        self.assertEqual(len(geometry(r,1.).items),4)
        changed = [key for key,item in r._tile_cache.items() if before[key]!=item[1].cacheKey()]
        self.assertEqual(changed,[(0,1)])
        for i in (0,6,31,62,880,1246,3051,4095):
            cell = r._cells[i]
            center = cell["rect"].center()
            self.assertEqual(r.hit_test(center)["dataIndex"],i)
            self.assertEqual(image.pixelColor((center*image.devicePixelRatio()).toPoint()).rgb(),
                             cell["color"].rgb())

    def test_map_reuse(self):
        shape = [[0,0],[4,0],[4,1],[1,1],[1,3],[4,3],[4,4],[0,4]]
        opt = dict(chartStyle=dict(preset="report"),animation=False,
                   geo=dict(regions={"港":shape,"站":[[5,0],[6,0],[5,1]]}),
                   series=[dict(type="map",data=[dict(name="港",id="p",value=0.)],
                                colorScale=dict(type="piecewise",levels=[4],min=0,max=8))])
        w = self.view(opt)
        r, = w.series_renderers
        self.assertTrue(enabled(r))
        before = r._boundaries
        hit = r.hit_test(anchors.point(r,0)["pos"])
        self.assertEqual((hit["value"],hit["id"]),(0.,"p"))
        self.assertIsNone(r.hit_test(before[0][1].boundingRect().center()))
        self.assertTrue(anchors.point(r,1)["missing"])
        self.assertTrue(w.set_series_data(0,[dict(name="港",id="p",value=6.)]))
        w._layout_all()
        self.assertIs(r._boundaries,before)
        self.assertEqual(r.hit_test(hit["pos"])["value"],6.)
        self.assertFalse(w.export_image().isNull())
        self.assertTrue(geometry(r,1.).canvas().commands)


if __name__ == "__main__":
    unittest.main(verbosity=2)
