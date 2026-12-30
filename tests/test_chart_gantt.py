# -*- coding: utf-8 -*-
"""甘特任务依赖、里程碑、改名和逾期。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager

from tests.perf.chart_grab import ready_image

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Cases(unittest.TestCase):
    def chart(self, kind, data, *, options=None, **style):
        v = ch.ChartWidget()
        self.addCleanup(v.close)
        v.resize(840, 460)
        v.set_option(dict(animation=False, series=[dict(type=kind, data=data, **style)], **(options or {})))
        v._layout_all()
        self.assertFalse(ready_image(v).isNull())
        return v

    def test_dependencies(self):
        data = [dict(id="a", start=0,end=2, progress=1), dict(id="b", start=2, end=4,
                progress=.5, baseline=[1,3], dependencies=["a"]), dict(id="c", start=6, end=6, dependencies=["b"])]
        v = self.chart("gantt", data, now=5)
        r, = v.series_renderers
        self.assertEqual(v.primary_coord().y_axis.categories, ["a","b","c"])
        self.assertEqual(len(r.routes), 2)
        rows = [r.hit_test(hit["pos"]) for _, hit in r._hits]
        self.assertTrue(rows[-1]["milestone"])
        self.assertTrue(rows[1]["overdue"])
        self.assertFalse(rows[0]["overdue"])
        self.assertEqual((rows[1]["predecessors"], rows[1]["successors"]), (["a"], ["c"]))
        r.activate_item(rows[1])
        v.set_series_data(0, [data[1], dict(data[0], name="x"), data[2]])
        v._layout_all()
        self.assertEqual(v.primary_coord().y_axis.categories, ["b","x","c"])
        self.assertEqual(v.series_renderers[0].active, "b")
        r.activate_item(rows[1])
        self.assertIsNone(r.active)
        with self.assertRaisesRegex(ValueError, "循环"):
            self.chart("gantt", [dict(data[0], dependencies=["c"]),*data[1:]])
        with self.assertRaisesRegex(ValueError, "不存在"):
            self.chart("gantt", data[1:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
