# -*- coding: utf-8 -*-
"""八块修订在缺块和换色期间保持上一版，乱序补齐后跨边界插值。"""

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


    def test_volume(self):
        values = np.zeros((16,)*3,np.uint16)
        source = dict(values=values,mask=np.zeros_like(values,bool))
        w = self.view(t.single("slice3D",source,name="s",colorScale=dict(min=0,max=100)))
        obj = lambda: w._objects[0].meta["volume"]
        starts = [(k,j,i) for k in (2,8) for j in (2,8) for i in (2,8)]
        layout = [dict(start=p,shape=[6]*3) for p in starts]
        blocks = [dict(start=p,values=np.full((6,)*3,n+1,np.uint16)) for n,p in enumerate(starts)]
        def send(rows):
            return w.patch_frame({"s":dict(blockLayout=layout,blocks=rows)},
                                 base_revision=0,revision=4,sequence=9,timestamp_ns=40)
        self.assertFalse(send(blocks[:3]+blocks[4:]))
        self.assertEqual(w.data_status()["reason"],"incomplete-blocks")
        self.assertIsNone(w.data_status()["lastFrame"])
        self.assertTrue(w.update_series("s",{"colorScale":{"max":10}}))
        self.assertEqual(w.option()["series"][0]["colorScale"]["max"],10)
        for change in (dict(blocks[3],start=[2,3,4]),blocks[0],
                       dict(blocks[3],values=blocks[3]["values"][:4])):
            with self.assertRaises(ValueError):
                send(blocks[:3]+[change]+blocks[4:])
            np.testing.assert_equal(obj().values,values)
        self.assertEqual(w.data_status()["revisions"],{})
        before = obj()
        self.assertTrue(send(list(reversed(blocks))))
        self.assertEqual(w.data_status()["revisions"],{0:4})
        self.assertFalse(send(blocks))
        for n,(k,j,i) in enumerate(starts):
            values[k:k+6,j:j+6,i:i+6] = n+1
            blocks[n]["values"][:] = 0
        np.testing.assert_equal(obj().values,values)
        np.testing.assert_equal(before.values,0)
        self.assertEqual(w.option()["series"][0]["colorScale"]["max"],10)
        for x in (7,7.25,7.5,7.99,8):
            self.assertAlmostEqual(float(obj().sample([x,3,3])),x-6)
        mask = dict(field="mask",start=[2]*3,values=np.ones((2,)*3,bool))
        box = dict(field="mask",start=[2]*3,shape=[2]*3)
        fields = dict(blockLayout=layout+[box],blocks=blocks)
        update = lambda: w.patch_series_data(0,fields,base_revision=4,revision=5)
        self.assertFalse(update())
        self.assertTrue(obj().valid[2,2,2])
        fields["blocks"] = [mask,*blocks]
        self.assertTrue(update())
        self.assertFalse(obj().valid[2,2,2])
        self.assertEqual(w.data_status()["revisions"],{0:5})

    def test_plane(self):
        w = ch.ChartWidget()
        self.addCleanup(w.close)
        w.set_option(dict(series=[dict(type="scalarField",name="t",
            data=dict(x=[0,1],y=[0,1],values=[[1.,2.],[3.,4.]]))]))
        cell = dict(start=[0,1],shape=[1,1])
        block = dict(start=[0,1],values=[[99.]])
        def set_part(layout,rows):
            return w.patch_series_data(0,dict(blocks=rows,blockLayout=layout),
                                       base_revision=0,revision=1)
        self.assertFalse(set_part([cell],[]))
        for layout in ([],[cell,cell],[dict(cell,shape=[0,1])],[dict(cell,shape=[1])]):
            with self.assertRaises(ValueError):
                set_part(layout,[block])
        self.assertTrue(set_part([cell],[block]))
        self.assertEqual(w.probe(1.,0.,series="t")["value"],99.)
        self.assertNotIn("blockLayout",w.option()["series"][0])
        channel = w.data_channel(0,mode="patch")
        self.assertTrue(channel.post(dict(base_revision=1,revision=2,
                          patch=dict(blockLayout=[cell],blocks=[])),sequence=7))
        APP.processEvents()
        self.assertEqual(channel.status()["problem"],"incomplete-blocks")
        self.assertTrue(channel.status()["resync"])
        self.assertEqual(w.data_status()["revisions"],{0:1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
