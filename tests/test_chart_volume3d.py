# -*- coding: utf-8 -*-
"""体渲染近端遮挡、采样精度及实窗增量。"""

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


class Three(unittest.TestCase):
    def view(self, opt):
        w = Chart3DWidget()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(820, 540)
        self.addCleanup(w.close)
        w.set_option(opt)
        return w

    def test_occlusion(self):
        opt=t.single("volume3D",dict(values=np.full((17,17,17),3,np.uint16)),
                     step=.5,transfer=[[0.,0.],[3.,.1]],colorScale=dict(colors=["red","red"]))
        opt.update(grid3D=dict(show=False),viewNavigator=dict(show=False),colorScale=dict(show=False))
        opt["series"].append(dict(type="mesh3D",data=dict(vertices=[[0,0,8],[16,0,8],[8,16,8]],
                                     faces=[[0,1,2]]),shading=False,color="blue"))
        w=self.view(opt)
        w.resize(380,280)
        w.camera.align("+Z")
        active=APP.platformName() not in ("minimal","offscreen")
        if active:
            w.show()
            QTest.qWait(250)
            print(w.diagnostics(),flush=True)
            self.assertTrue(w.capabilities()["deviceActive"])
        for mode in ("orthographic","perspective"):
            w.camera.set_camera({"projection":mode})
            pt=w.project([8.,8.,8.])
            hit=w.item_at(pt)
            self.assertEqual(hit["rule"],"maxContribution")
            self.assertAlmostEqual(hit["opacity"],1-np.exp(-.8))
            img=w.export_image()
            self.assertTrue(img.text("volume"))
            px=img.pixelColor(int(pt.x()*img.devicePixelRatio()),int(pt.y()*img.devicePixelRatio()))
            print(mode,px.getRgb(),flush=True)
            self.assertLess(abs(px.red()-140),4)
            self.assertLess(abs(px.blue()-115),4)
        w.update_series(0,dict(clipBox=[[0,0,0],[16,16,7]]))
        self.assertEqual(w.item_at(pt)["seriesIndex"],1)
        img=w.export_image()
        px=img.pixelColor(int(pt.x()*img.devicePixelRatio()),int(pt.y()*img.devicePixelRatio()))
        self.assertGreater(px.blue(),250)
        if active:
            self.assertEqual(w.diagnostics()["volumeBytes"],17**3*2)
            w.resize(473,387)
            w.export_image()
            self.assertTrue(w.capabilities()["deviceActive"])
        w.update_series(0,dict(visible=False))
        w.export_image()
        if active:
            self.assertEqual(w.diagnostics()["volumeAllocated"],0)

    @unittest.skipIf(APP.platformName() in ("minimal","offscreen"),"需要原生设备")
    def test_dynamic(self):
        import os
        z,y,x=np.mgrid[-1:1:64j,-1:1:64j,-1:1:64j]
        a=np.exp(-8*((x-.3)**2+(y+.2)**2+(z-.3)**2))+.7*np.exp(-10*((x+.4)**2+y*y+(z+.4)**2))
        opt=t.single("volume3D",dict(values=a.astype(np.float32)),name="source",step=.6,
                     transfer=[[0,0],[.02,0],[.65,.07],[1.,.25]],colorScale=dict(min=0,max=1))
        w=self.view(opt)
        w.show()
        QTest.qWait(200)
        img=w.export_image()
        print(w.diagnostics(),flush=True)
        self.assertTrue(w.capabilities()["deviceActive"])
        img.save(str(Path(os.environ.get("IX_CHART_EVIDENCE","temp"))/"volume.png"))
        w.update_series(0,dict(mode="mip"))
        w.export_image()
        self.assertEqual(w.diagnostics()["volumeBytes"],64**3*4)
        w.patch_series_data("source",{"blocks":[{"start":[32,32,32],"values":np.ones((4,4,4))}]},
                            base_revision=0,revision=1)
        img=w.export_image()
        self.assertEqual(w.diagnostics()["volumeBytes"],(64**3+32**3)*4)
        self.assertEqual(w.item_at(w.project([34.,34.,34.]))["rule"],"maximum")
        img.save(str(Path(os.environ.get("IX_CHART_EVIDENCE","temp"))/"mip.png"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
