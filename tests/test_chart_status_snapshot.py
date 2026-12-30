# -*- coding: utf-8 -*-
"""状态时段的整帧快照只解析一次，验证复制、回退、版本及换源。"""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtWidgets import QApplication
from shiboken6 import delete

from InstructionX_UIKit.charts import ChartWidget, series_events
from InstructionX_UIKit.theme import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def records(count=640):
    return [[i//64, i%64, i%64+1., "乙" if i%4==1 else "甲"] for i in range(count)]


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.w = ChartWidget()
        self.addCleanup(delete, self.w)
        self.w.resize(942, 535)
        self.w.set_option(dict(animation=False,
            yAxis=dict(type="category", data=list(map(str, range(10)))),
            series=[dict(type="statusTimeline", name="状态", now=65, data=[])]))
        self.r = self.w.series_renderers[0]

    def hit(self, row):
        self.w._layout_all()
        return self.w.item_at(self.r.point(row//64, row%64+.5))

    def test_reuse(self):
        data = records()
        expected = list(series_events._lanes({"data":data}))
        with patch.object(series_events, "_lanes", wraps=series_events._lanes) as parse:
            self.assertTrue(self.w.submit_frame({"状态":data}, sequence=4, timestamp_ns=400))
            data[65][3] = "丙"
            data[17][1] = -10000
            data.clear()
            for width in (942, 760):
                self.w.resize(width, 500)
                hit = self.hit(65)
                self.assertEqual((hit["dataIndex"], hit["state"]), (65, "乙"))
            self.assertEqual(self.r.entries, expected)
            self.assertEqual(parse.call_count, 0)
        for rows in (self.r.data(), self.w.option()["series"][0]["data"],
                     self.w.export_data()["series"][0]["data"]):
            self.assertIs(type(rows), list)
            self.assertEqual(rows, records())
            rows[65][3] = "丙"
            self.assertEqual(self.r.data()[65][3], "乙")
            self.assertEqual(self.hit(65)["state"], "乙")

    def test_rejection(self):
        self.assertTrue(self.w.set_series_data(0, tuple(map(tuple, records())), revision=9))
        for bad in ([-1,0,1,"甲"], [0,2,1,"甲"], [0,0,float("nan"),"甲"],
                    [0,0,1], dict(value=[0,0,1,"甲"], id=0)):
            data = records()
            data[-1] = bad
            with self.assertRaisesRegex(ValueError, r"series\[0\]\.statusTimeline data\[639\]"):
                self.w.set_series_data(0, data, revision=10)
            self.assertEqual(self.w.data_status()["revisions"], {0:9})
            self.assertEqual(self.hit(639)["id"], 639)
        self.assertTrue(self.w.patch_series_data(0, dict(start=65, end=66, rows=[[1,1,2,"丙"]]),
                                                 base_revision=9, revision=10))
        self.assertEqual(self.hit(65)["state"], "丙")

    def test_generic(self):
        for v, end, identity in (([9,63,None,"丙"],65,639),
                                 ([np.int64(9),63,64,"丙"],64,639),
                                 (dict(value=[9,63,64,"丙"], id="尾"),64,"尾")):
            data = records()
            data[-1] = v
            self.assertTrue(self.w.set_series_data("状态", data))
            self.assertIs(type(self.r.data_view()), list)
            hit = self.hit(639)
            self.assertEqual((hit["end"], hit["state"], hit["id"]), (end, "丙", identity))
        data = records()
        self.assertTrue(self.w.set_stream_data(data))
        self.assertIs(self.r.data_view(), data)
        data[65][3] = "丙"
        self.assertTrue(self.w.set_stream_data(data))
        self.assertEqual(self.hit(65)["state"], "丙")

    def test_channels(self):
        for series in ("状态", None):
            with self.subTest(series=series):
                q = self.w.data_channel(series)
                data = records()
                payload = data if series else {"状态":data}
                self.assertTrue(q.post(payload, sequence=12))
                APP.processEvents()
                self.assertEqual(self.w.data_status()["revisions"], {0:12})
                self.assertEqual(self.hit(65)["state"], "乙")
                self.assertIsInstance(self.r.data_view(), series_events._StatusRows)
                data[65][3] = "丙"
                self.assertEqual(self.hit(65)["state"], "乙")
                self.w.reset_data_source()
                self.assertFalse(q.post(payload, sequence=13))
                self.assertTrue(self.w.set_series_data(0, records(), revision=1))
                self.assertEqual(self.hit(65)["state"], "乙")


if __name__ == "__main__":
    unittest.main(verbosity=2)
