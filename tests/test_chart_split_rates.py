# -*- coding: utf-8 -*-
"""核对两速回放的源时间、静止区间和相机版本。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.run_chart_rates import Rates, Schedule, NS
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Independent(unittest.TestCase):
    def test_schedule(self):
        timeline = Schedule(5)
        rows = [dict(data=i,sample=i*NS//90,received=i*NS//90+1)
                for i in range(1,timeline.high_stop+91)]
        source,views = timeline.channels(rows, set(range(1,2000))-{19})
        self.assertEqual([s["data"] for s in source],list(range(1,len(source)+1)))
        self.assertEqual([s["data"] for s in source if s["merged"]],[19])
        self.assertEqual(views[-1]["data"],timeline.low_stop)
        self.assertEqual(timeline.versions(timeline.switch+1),(timeline.low_stop//9+1,None))
        for phase,expected in [("low",(50,450)),("high",(450,0)),("idle",(0,0))]:
            a,b = timeline.windows(0)[phase]
            self.assertEqual(tuple(sum(a<=v["sample"]<b for v in values) for values in (source,views)),expected)

    def test_late_camera(self):
        scene = Rates(2)
        self.addCleanup(scene.window.close)
        scene.probes = {}
        scene.samples = [dict(data=i,sample=i*NS//90,received=i*NS//90+1)
                         for i in range(1,scene.timeline.high_stop+2)]
        # 相机跳过第九帧，随后仍须使用第九帧携带的源时钟。
        scene.consume(scene.samples[9])
        self.assertEqual(scene.window.data_status()["lastFrame"][:2],(1,NS//10))
        camera = scene.window.camera.revision
        scene.consume(scene.samples[10])
        self.assertEqual(scene.base,1)
        self.assertGreater(scene.window.camera.revision,camera)
        for t in (scene.timeline.low_stop,scene.timeline.low_stop+20,scene.timeline.switch):
            scene.consume(scene.samples[t-1])
        self.assertEqual(scene.base,scene.timeline.low_stop//9)
        camera = scene.window.camera.revision
        scene.consume(scene.samples[scene.timeline.switch])
        self.assertEqual(scene.base,scene.timeline.low_stop//9+1)
        self.assertEqual(camera,scene.window.camera.revision)
        scene.timer.scene = None


if __name__ == "__main__":
    unittest.main(verbosity=2)
