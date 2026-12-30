# -*- coding: utf-8 -*-
"""多层修订全部通过后才发布一次"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.charts.three import Chart3DWidget
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class PatchFrame(unittest.TestCase):
    def test_group(self):
        from demo.chart_lab.atlas.fields import fieldOverlay
        v=ch.ChartWidget()
        initial=fieldOverlay(0)
        v.set_option(initial)
        self.assertIn("patch_frame",v.capabilities()["options"])
        def send(changes,base=0,rev=4,seq=3):
            return v.patch_frame(changes,base_revision=base,revision=rev,sequence=seq,timestamp_ns=seq)
        temp=dict(blocks=[dict(start=[2,3],values=[[25.]])])
        vec=dict(blocks=[dict(start=[2,3,0],values=[[[4.,8.]]])])
        self.assertFalse(send({"温度":temp}))
        self.assertEqual(v.data_status()["reason"],"incomplete-group")
        self.assertFalse(send({"等温线":temp}))
        self.assertFalse(send({"温度":temp,"流向":vec},base={"温度":0,"流向":1}))
        with self.assertRaises(ValueError):
            send({"温度":temp,"流向":dict(blocks=[dict(start=[99,9,0],values=[[[1.,0.]]])])})
        self.assertEqual(v.data_status()["revisions"],{})
        np.testing.assert_equal(v.option()["series"][0]["data"]["values"],
                                initial["series"][0]["data"]["values"])
        self.assertTrue(send({"温度":temp,"流向":vec}))
        self.assertEqual(v.data_status()["lastFrame"],(3,3,(0,2)))
        self.assertEqual(v.data_status()["revisions"],{0:4,2:4})
        self.assertFalse(send({"温度":temp,"流向":vec},base=4,rev=5))
        temp["blocks"][0]["values"][0][0]=22.
        self.assertEqual(v.option()["series"][0]["data"]["values"][2,3],25.)
        self.assertTrue(send({"流向":vec,"温度":temp},base={"温度":4,"流向":4},rev=5,seq=4))
        v.close()

    def test_two_rows(self):
        v=Chart3DWidget()
        v.set_option(dict(series=[dict(type="scatter3D",name=k,data=[[i,0.,1.]])
                                  for i,k in enumerate(("a","b"))]))
        self.assertIn("patch_frame",v.capabilities()["options"])
        self.assertTrue(v.set_series_data("a",[[2.,8.,4.]],revision=3))
        def send(row):
            return v.patch_frame({k:dict(start=0,end=1,rows=[data]) for k,data in
                                  (("b",[0.,1.,2.]),("a",row))},base_revision={"a":3,"b":0},
                                  revision=5,sequence=7,timestamp_ns=77)
        with self.assertRaises(ValueError):
            send([1.,2.])
        self.assertEqual(v.data_status()["revisions"],{0:3})
        self.assertTrue(send([1.,2.,3.]))
        self.assertEqual(v.data_status()["revisions"],{0:5,1:5})
        self.assertEqual(v.option()["series"][1]["data"][0],[0.,1.,2.])
        self.assertFalse(v.submit_frame({"a":[[5,4,3]]},sequence=6,timestamp_ns=78))
        v.close()

    def test_append_domain(self):
        v=ch.ChartWidget()
        v.set_option(dict(series=[dict(type="line",name="a",data=[1,2,3])]))
        self.assertTrue(v.append_series_data("a",[4,5],sequence=3,capacity=3))
        self.assertTrue(v.patch_frame({"a":dict(start=1,end=2,rows=[8])},
                                      base_revision=1,revision=2,sequence=1,timestamp_ns=17))
        self.assertTrue(v.append_series_data("a",[6],sequence=4,capacity=3))
        self.assertEqual(v.data_status()["offsets"],{0:3})
        self.assertEqual(v.option()["series"][0]["data"],[8,5,6])
        v.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
