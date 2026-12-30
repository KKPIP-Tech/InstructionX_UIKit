# -*- coding: utf-8 -*-
"""验证时间区间、回拨、双对数反演及原子拒收。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtGui import QFontMetricsF
import numpy as np
from InstructionX_UIKit.charts.scales import tick_layout
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class AxisUnits(unittest.TestCase):
    def view(self,data,x,y,**kw):
        w=ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(820,425)
        w.set_option(dict(animation=False,xAxis=x,yAxis=y,tooltip={"trigger":"axis"},
                          series=[dict(type="line",name="s",data=data,showSymbol=False)],**kw))
        w._layout_all()
        from PySide6.QtCore import Qt
        from tests.perf.qt_window_check import wait_for_scene
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        APP.processEvents()
        wait_for_scene(lambda: w.isVisible() and not w._resize_preview.active and (
                       APP.platformName() in ("offscreen","minimal") or w.windowHandle().isExposed()),
                       "图表窗口完成首帧布局")
        return w

    def test_log_zoom(self):
        x=np.geomspace(.001,1000.,9000)
        w=self.view(np.column_stack((x,x*x)),dict(type="log"),dict(type="log"),
                    dataZoom=[dict(type="inside",start=25,end=75)])
        c=w.primary_coord()
        self.assertAlmostEqual(c.invert_x(c.plot.center()),1.)
        self.assertAlmostEqual(c.y_axis.invert(c.plot.center().y(),c.plot.bottom(),c.plot.top()),1.)
        self.assertLess((c.map_point(1.,1.)-c.plot.center()).manhattanLength(),1.e-6)
        self.assertFalse(w._series[0]._fast_map_disabled)
        self.assertTrue(w.set_view_range(.1,100.))
        w._layout_all()
        self.assertAlmostEqual(c.invert_x(c.plot.center()),10.**.5)
        for i,p in zip(w._series[0]._data_indices,w._series[0]._points):
            self.assertLess((p-c.map_point(x[i],x[i]**2)).manhattanLength(),1.e-6)
        self.assertEqual(w.option()["xAxis"],{"type":"log"})
        self.assertLess(len(c.y_axis.ticks()),14)
        self.assertFalse(w.grab().isNull())

    def test_atomic(self):
        w=self.view([[.1,1],[1.,2],[10.,3]],dict(type="log"),dict(type="log"))
        original=w.option()
        for invalid in ([[0.,.4]],[[3.,-.1]],[3,4]):
            with self.assertRaisesRegex(ValueError,"正"):
                w.submit_frame({"s":invalid},sequence=1,timestamp_ns=0)
            self.assertFalse(w.set_stream_data(invalid,"s"))
        with self.assertRaisesRegex(ValueError,"markLine"):
            w.update_series("s",dict(markLine=dict(data=[dict(yAxis=0)])))
        with self.assertRaisesRegex(ValueError,"min"):
            w.update_option(dict(xAxis=dict(min=0)))
        self.assertEqual(w.option(),original)
        self.assertTrue(w.submit_frame({"s":[[.1,2],[2.,6.]]},sequence=1,timestamp_ns=0))

    def test_dst(self):
        start=1730610000000
        w=self.view([[start,1],[start+7200000,9]],dict(type="time",timeZone="America/New_York"),{})
        c=w.primary_coord()
        labels=[c.x_axis.label(k) for k in c.x_axis.ticks()]
        self.assertIn("01:00 -04:00",labels)
        self.assertIn("01:00 -05:00",labels)
        self.assertEqual(len(set(labels)),len(labels))
        self.assertEqual(c.invert_x(c.plot.center()),start+3600000)
        self.assertTrue(w.set_view_range(start,start+2500))
        w._layout_all()
        self.assertTrue(all("." in c.x_axis.label(t) for t in c.x_axis.ticks()))
        boxes=[r for _,r,label in tick_layout(c,QFontMetricsF(c.x_axis.label_font())) if label]
        self.assertGreater(len(boxes),1)
        self.assertFalse(any(l.intersects(r) for l,r in zip(boxes,boxes[1:])))
        with self.assertRaisesRegex(ValueError,"timeZone"):
            w.update_option(dict(xAxis=dict(timeZone="missing/zone")))

    def test_months_and_time_y(self):
        w=self.view([[0,1704067200000],[1,1735689600000]],{},dict(type="time",timeFormat="yyyy-MM"))
        a=w.primary_coord().y_axis
        self.assertIn("2024-04",[a.label(t) for t in a.ticks()])
        self.assertEqual(a.vmin,1704067200000)
        self.assertFalse(w.grab().isNull())


if __name__ == "__main__":
    unittest.main(verbosity=2)
