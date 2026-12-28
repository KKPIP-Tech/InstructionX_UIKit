# -*- coding: utf-8 -*-
"""表格共享、整表更新、独立流覆盖、无效列和模型原子性。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class DataSet(unittest.TestCase):
    def setUp(self):
        self.a=np.arange(40.,dtype=float).reshape(10,4)
        self.opt=dict(dataset=dict(dimensions=["t","actual","lo","hi"],source=self.a),
                      xAxis=dict(type="value"),animation=False,
                      series=[dict(type="line",name="m",encode=dict(x="t",y="actual")),
                              dict(type="rangeArea",name="b",encode=dict(x=0,y=[2,3])),
                              dict(type="scatter",name="s",encode=[0,2])])

    def view(self,model=None):
        w=ch.ChartWidget()
        w.resize(730,370)
        self.addCleanup(w.close)
        if model is not None:
            w.set_option_model(model)
        else:
            w.set_option(self.opt)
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

    def test_shared(self):
        w=self.view()
        line,band,dots=w._series
        self.assertTrue(np.shares_memory(line.data_view(),dots.data_view()))
        self.assertFalse(line.data_view().flags.writeable)
        self.assertTrue(self.a.flags.writeable)
        self.a[:]=42.
        self.assertEqual(line.data()[1],[4.,5.])
        self.assertEqual(band.data()[0],[0.,2.,3.])
        self.assertNotIn("data",w.option()["series"][0])
        w.update_series("m",{"encode":{"y":"hi"}})
        self.assertEqual(w._series[0].data()[1],[4.,7.])
        self.assertIs(band.data_view(),w._option["series"][1]["data"])
        w.update_option(dict(dataset=dict(source=self.a)))
        self.a[:]=12.
        self.assertEqual(w._series[0].data()[1],[42.,42.])
        self.assertFalse(w.grab().isNull())

    def test_empty_explicit(self):
        self.opt["series"][0].update(data=np.empty((0,2)),encode={"y":"absent"})
        self.opt["series"][1].update(data=[])
        w=self.view()
        self.assertEqual(w._series[0].data(),[])
        self.assertEqual(w._series[1].data(),[])
        w.update_series("s",dict(data=[]))
        w.update_option(dict(dataset=dict(source=self.a+3.)))
        self.assertEqual(w._series[2].data(),[])
        self.assertEqual(w._mapped_columns,set())

    def test_invalid(self):
        m=ch.ChartOptionModel(self.opt)
        w=self.view(m)
        version=m.revision
        for bad in ({"datasetIndex":1},{"encode":{"y":"bad"}},{"encode":{"x":True}},
                    {"encode":{"x":-2}}):
            with self.assertRaisesRegex(ValueError,"series"):
                w.update_series("m",bad)
        with self.assertRaisesRegex(ValueError,"dataset"):
            m.update_option({"dataset":{"dimensions":["x","y","y","z"]}})
        with self.assertRaisesRegex(ValueError,"series"):
            w.update_option({"dataset":{"source":self.a[:,::-1]}})
        self.assertEqual(m.revision,version)
        self.assertEqual(w._series[0].data()[1],[4.,5.])

    def test_bound(self):
        m=ch.ChartOptionModel(self.opt)
        w=self.view(m)
        q=self.view(m)
        self.assertTrue(w.set_stream_data([3.,5.],"m"))
        self.assertTrue(q.submit_frame({"s":[[2.,7.]]},sequence=7,timestamp_ns=1))
        w.update_series("m",dict(encode=dict(y="hi")))
        self.assertEqual(w._series[0].data(),[3.,5.])
        self.assertEqual(q._series[0].data()[0],[0.,3.])
        self.assertEqual(q._series[2].data(),[[2.,7.]])
        self.assertNotIn("data",m.option()["series"][0])
        self.assertIn("data",w.option()["series"][0])

    def test_rows_columns_mixed(self):
        self.opt=dict(animation=False,xAxis=dict(type="category",data=["a","b"]),
                      dataset=[dict(source=[dict(k="a",v=3),dict(k="b",v=4)]),
                               dict(source=dict(k=["a","b"],v=[6,7]))],
                      series=[dict(type="bar",name=str(i),encode=dict(x="k",y="v"),datasetIndex=i)
                              for i in range(2)])
        w=self.view()
        self.assertEqual(w._series[0].data(),[["a",3],["b",4]])
        self.assertEqual(w._series[1].data(),[["a",6],["b",7]])
        self.assertEqual([len(r._bars) for r in w._series],[2,2])
        self.assertEqual(w.option(),self.opt)
        w.update_option({"series":[dict(type="line",name="m",data=[1.,3.])]})
        self.assertEqual(len(w._series),1)
        self.assertFalse(w._mapped_columns)


if __name__ == "__main__":
    unittest.main(verbosity=2)
