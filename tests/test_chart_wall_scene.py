# -*- coding: utf-8 -*-
"""原始负载和混合图墙的同步及多视口实显反例。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_display import group_metrics
from tests.perf.chart_wall_scene import Wall
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class WallTest(unittest.TestCase):
    def open(self,key):
        scene = Wall(key,"both")
        self.addCleanup(scene.window.close)
        scene.probes = {}
        scene.consume(dict(data=5,sample=5,received=5))
        return scene

    def test_complex(self):
        scene = self.open("A02")
        self.assertEqual(len(scene.targets),2)
        self.assertEqual(scene.slider.value(),4)
        self.assertEqual(scene.progress.value(),4)
        for name,chart in scene.targets.items():
            self.assertEqual(len(chart.series_renderers),4)
            vals = scene.inputs[name].values
            for i,s in enumerate(chart.series_renderers):
                self.assertEqual(len(s.data_view()),20000)
                np.testing.assert_equal(s.data_view().raw,np.roll(vals[i],4*17+i))

    def test_synchronous_repaint(self):
        scene = Wall("A02","source")
        self.addCleanup(scene.window.close)
        captured, states = [], {}
        class Probe:
            def __init__(self, name):
                self.name = name

            def mark_data(self, number, sample, received):
                states[self.name] = number, sample, received
        scene.probes = {k:Probe(k) for k in scene.targets}
        scene.progress.valueChanged.connect(lambda _:captured.append(dict(states)))
        for i in range(1,10):
            scene.consume(dict(data=i,sample=i*2,received=i*2+1))
        self.assertEqual(captured[-1],{k:(9,18,19) for k in scene.targets})
        self.assertIn({k:(5,10,11) for k in scene.targets},captured)

    def test_groups(self):
        t = 10**6
        events = [(i*t,i) for i in range(8)]
        rows = [dict(targets={k:dict(data=i,submitted=i*t-1,sample=i*t-2,received=i*t-2)
                             for k in ("a","b")}) for i in range(8)]
        del rows[2]["targets"]["a"]
        rows[3]["targets"]["b"]["stale"] = True
        rows[4]["targets"]["a"]["data"] = 3
        r = group_metrics(events,rows,("a","b"),"data",2*t,7*t)
        self.assertEqual((r["partial"],r["mixed"],r["invalid_group"],r["unique"]),(1,1,1,2))

    def test_wall(self):
        for key in ("C02","C03"):
            scene = self.open(key)
            self.assertEqual(len(scene.targets),16)
            for i,(name,chart) in enumerate(scene.targets.items()):
                source = scene.inputs[name]
                if key=="C02":
                    self.assertEqual(len(source.values),2)
                    for slot,s in enumerate(chart.series_renderers):
                        np.testing.assert_equal(s.data_view().raw,
                                                np.roll(source.values[slot],4+i+slot))
                else:
                    self.assertEqual(source.kind,("rangeArea","rangeBar","histogram","waterfall")[i%4])
                    self.assertEqual(source.count,(2000,80,32,32)[i%4])
                    self.assertEqual(chart.data_status()["revisions"],{0:5})


if __name__ == "__main__":
    unittest.main(verbosity=2)
