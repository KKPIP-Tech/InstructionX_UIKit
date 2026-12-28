# -*- coding: utf-8 -*-
"""验证联动工作台的输入规模、剖面和暂停恢复。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from InstructionX_UIKit.components import Statistic
from tests.perf.chart_flat_scene import chart_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class LaboratoryTests(unittest.TestCase):
    def setUp(self):
        self.scene = chart_scene("L01","both")
        self.addCleanup(self.scene.window.deleteLater)
        self.addCleanup(self.scene.window.close)

    def test_frozen_workload(self):
        lab = self.scene
        self.assertEqual(len(lab.targets), 3)
        self.assertEqual(len(lab.window.findChildren(Statistic)), 2)
        self.assertEqual(lab.settings["triangles"],130050)
        for n in (1,8,167):
            lab.update(n,1000+n,n)
            cube,plane,trace = [v.export_data()["series"] for v in lab.targets.values()]
            z = cube[0]["data"]["values"]
            self.assertEqual(z.shape,(256,256))
            np.testing.assert_array_equal(z,plane[0]["data"]["values"])
            path = plane[1]["data"]
            s = lab.surface.surface_section(path,step=2/19999)
            data = trace[0]["data"]
            self.assertEqual(data.shape,(20000,2))
            np.testing.assert_allclose(s["distance"],data[:,0],atol=1.e-12)
            np.testing.assert_allclose(s["values"],data[:,1],atol=1.e-10)
            for j in (0,5012,10123,19999):
                hit = lab.plan.probe(*s["points"][j],series="温度")
                self.assertAlmostEqual(hit["value"],float(data[j,1]),places=8)
            self.assertAlmostEqual(lab.readings[0].widget.value(),z.max())
            self.assertAlmostEqual(lab.readings[1].widget.value(),data[:,1].max())
            for chart in lab.targets.values():
                self.assertEqual(chart.data_status()["lastFrame"][:2],(lab.counter,1000+n))

    def test_camera_section_and_pause(self):
        lab = self.scene
        lab.update(1,30,None)
        before = lab.matrix
        angle = lab.surface.camera.pose
        y = lab.endpoints[0,1]
        lab.set_paused(True)
        lab.update(2,32,3)
        self.assertEqual(lab.counter,1)
        lab.set_paused(False)
        lab.update(None,34,4)
        self.assertIs(lab.matrix,before)
        self.assertNotEqual(angle,lab.surface.camera.pose)
        self.assertNotEqual(y,lab.endpoints[0,1])
        self.assertGreater(lab.profile.primary_coord().x_axis.vmin,0)
        lab.update(7,40,7)
        self.assertEqual((lab.counter,lab.data,lab.view),(3,7,7))
        self.assertIsNot(lab.matrix,before)
        for chart in lab.targets.values():
            self.assertEqual(chart.data_status()["lastFrame"][:2],(3,40))


if __name__ == "__main__":
    unittest.main(verbosity=2)
