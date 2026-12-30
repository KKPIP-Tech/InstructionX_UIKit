# -*- coding: utf-8 -*-
"""切面同点同值、遮挡、体纹理增量与资源复用。"""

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
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import Chart3DWidget
from InstructionX_UIKit.charts.three.geometry import build_object
from InstructionX_UIKit.charts.three import templates as t
from InstructionX_UIKit.charts.three.volume_data import Volume
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def calibrated(n=10):
    k,j,i=np.indices((n,n,n))
    data={"spacing":[.5,1.5,2.],"origin":[4.,5.,-2.],
          "direction":[[0,-1,0],[1,0,0],[0,0,1]],"unit":"K",
          "axisUnits":["mm"]*3}
    data["values"]=(4.-j*1.5)+2*(5.+.5*i)+3*(-2.+k*2.)
    data["mask"]=np.zeros_like(i,dtype=bool)
    return data

class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_plane(self):
        o=t.single("slice3D",calibrated(),"a",planes=["i","j","k",{"normal":[1,1,1],"id":"tilt"}])
        o["series"].append(dict(type="slice3D",name="b",fieldRef="a",planes=["i"]))
        w=self.view(o)
        center = np.array([-2.75,7.25,7.])
        for plane in ("i","j","k","tilt"):
            s=w.volume_section(plane,shape=(11,11))
            self.assertAlmostEqual(s["values"][5,5],32.75)
            self.assertEqual(s["revision"],0)
        hit=w.item_at(w.project(center))
        self.assertAlmostEqual(hit["value"],32.75)
        self.assertEqual(hit["voxel"],[5,5,5])
        self.assertIs(w._objects[0].meta["volume"],w._objects[1].meta["volume"])
        original=w._objects[0].meta["volume"]
        self.assertTrue(w.set_slice_cursor([2.,4.,6.]))
        self.assertIs(original,w._objects[0].meta["volume"])
        self.assertTrue(w.set_slice_cursor(center,world=True))
        with self.assertRaises(ValueError):
            w.set_slice_cursor([-1.,0.,1.])
        self.assertFalse(w.export_image().isNull())
        self.assertTrue(w.patch_series_data("a",{"blocks":[{"field":"mask","start":[4,4,4],
                       "values":np.ones((1,1,1),bool)}]},base_revision=0,revision=1))
        self.assertIsNone(w.volume_probe(center,series="b"))
        self.assertIsNone(w.item_at(w.project(center)))
        self.assertEqual(w.volume_section("i",shape=(5,5),series="b")["revision"],1)

    @unittest.skipIf(APP.platformName() in ("minimal","offscreen"),"无原生设备")
    def test_windows(self):
        import os
        data=calibrated(64)
        data["values"]=np.arange(64**3,dtype=np.uint16).reshape((64,)*3)
        w=self.view(t.single("slice3D",data,"a",colorScale=dict(min=0,max=65535)))
        w.show()
        QTest.qWait(220)
        img=w.export_image()
        print(w.diagnostics(),flush=True)
        self.assertTrue(w.capabilities()["deviceActive"])
        self.assertEqual(w.diagnostics()["volumeBytes"],64**3*2)
        img.save(str(Path(os.environ.get("IX_CHART_EVIDENCE","temp"))/"slice.png"))
        w.set_slice_cursor([12,24,0])
        w.export_image()
        self.assertEqual(w.diagnostics()["volumeBytes"],64**3*2)
        w.patch_series_data(0,{"blocks":[{"start":[0,0,0],"values":np.ones((8,5,6),np.uint16)}]},
                            base_revision=0, revision=1)
        w.export_image()
        self.assertEqual(w.diagnostics()["volumeBytes"],(64**3+32**3)*2)
        w.update_series(0,dict(planes=["k"],cursor=[10,10,5]))
        w.camera.align("+Z")
        img=w.export_image()
        pt=w.project(w._objects[0].meta["volume"].world([10.,10.,5.]))
        v=w.item_at(pt)
        self.assertAlmostEqual(v["value"],21130.)
        col=img.pixelColor(int(pt.x()*img.devicePixelRatio()),int(pt.y()*img.devicePixelRatio()))
        expected=w._objects[0].scale.color(v["value"])
        print(col,expected)
        self.assertLess(np.max(abs(np.array(col.getRgb())-expected.getRgb())),10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
