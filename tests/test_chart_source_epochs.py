# -*- coding: utf-8 -*-
"""切换通道时保留旧画面的来源，第一批追加不得串源。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt, QPointF
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three import templates as t

import json
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w


    def test_fresh_source(self):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.resize(560,330)
        w.set_option(dict(animation=False,xAxis=dict(type="value"),series=[
            dict(type="line",name=k,data=[[0,0],[1,1]]) for k in ("a","b")]))
        self.assertTrue(w.submit_frame({"a":[[0,1],[1,2]],"b":[[0,3],[1,4]]},
                                       sequence=52,timestamp_ns=60))
        old = w.data_status()["generation"]
        q = w.data_channel(0)
        q.post([[7,7],[8,8]],sequence=53)
        w.reset_data_source()
        new = w.reset_data_source()
        APP.processEvents()
        self.assertTrue(q.status()["closed"])
        self.assertFalse(q.post([[10,10]],sequence=54))
        self.assertEqual(w.data_status()["retainedSources"],{0:old,1:old})
        for method in ("raw","visible","summary"):
            snap = w.export_data(method)
            self.assertEqual((snap["generation"],snap["lastFrame"]),(old,(52,60,(0,1))))
            self.assertEqual([s["revision"] for s in snap["series"]],[52,52])
        self.assertFalse(w.patch_series_data(0,dict(start=0,end=1,rows=[[0,4]]),
                                             base_revision=0,revision=1))
        self.assertEqual(w.data_status()["reason"],"snapshot-required")
        self.assertFalse(w.patch_frame({"a":dict(start=0,end=1,rows=[[0,4]])},
                                       base_revision=0,revision=1,sequence=1,timestamp_ns=1))
        hint = w.item_at(w.primary_coord().map_point(1,4))
        self.assertEqual((hint["revision"],hint["sourceGeneration"]),(52,old))
        self.assertTrue(w.append_series_data(0,[[0,100],[1,101]],sequence=1,capacity=8))
        a,b = w.export_data()["series"]
        self.assertEqual(a["data"],[[0,100],[1,101]])
        self.assertEqual(a["sourceGeneration"],new)
        self.assertEqual(b["sourceGeneration"],old)
        self.assertEqual(b["revision"],52)
        im = w.export_image()
        self.assertEqual(json.loads(im.text("retainedSources")),{"1":old})
        self.assertEqual(json.loads(im.text("dataRevisions")),{"0":1,"1":52})
        q = w.data_channel("b",mode="append",capacity=8)
        q.post([[3,1],[4,2]],sequence=1)
        APP.processEvents()
        self.assertEqual(w.option()["series"][1]["data"],[[3,1],[4,2]])
        self.assertFalse(w.data_status()["retainedSources"])

    def test_volume(self):
        sample = dict(values=np.ones((8,8,8)))
        w = self.view(t.single("slice3D",sample,name="s"))
        w.set_series_data(0,sample,revision=92)
        old = w.data_status()["generation"]
        new = w.reset_data_source()
        w.update_option(dict(grid3D=dict(show=True)))
        s = w.volume_probe([3,3,3])
        self.assertEqual((s["sourceGeneration"],s["revision"]),(old,92))
        self.assertEqual(w.export_data()["generation"],old)
        self.assertEqual(w.export_image().text("sourceGeneration"),str(old))
        channel = w.data_channel(0,mode="patch")
        channel.post(dict(base_revision=0,revision=1,
                     patch=dict(blocks=[dict(start=[0]*3,values=[[[4.]]])])),sequence=1)
        APP.processEvents()
        self.assertTrue(channel.status()["resync"])
        self.assertEqual(channel.status()["problem"],"snapshot-required")
        channel.close()
        self.assertTrue(w.set_series_data(0,sample,revision=0))
        self.assertEqual(w.volume_probe([3,3,3])["sourceGeneration"],new)
        self.assertFalse(w.data_status()["retainedSources"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
