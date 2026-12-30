# -*- coding: utf-8 -*-
"""输入、旋转和同时更新使用不同内容 ID，冻结每次位置修订的净字节。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from tests.perf.chart_space_scene import SpaceScene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Sample:
    def mark_data(self,n,*args):
        self.data = n

    def mark_view(self,n,*args):
        self.view = n


class Workloads(unittest.TestCase):
    def test_points(self):
        for mode in ("view","both","source","data16","data90"):
            r = SpaceScene("J01",mode,patch=True)
            p = Sample()
            r.probes = {0:p}
            w = r.window
            self.addCleanup(w.close)
            pose = w.camera.pose
            def positions():
                return w._objects[0].batches[0].vertices.copy()
            before = positions()
            for n in (1,5):
                r.consume(dict(data=n,sample=n,received=n))
            self.assertEqual(hasattr(p,"view"),"view" in r.fields)
            self.assertEqual(hasattr(p,"data"),"data" in r.fields)
            self.assertEqual(w.camera.pose!=pose,"view" in r.fields)
            count = np.count_nonzero(positions()!=before)
            self.assertEqual(count*4,12288 if "data" in r.fields else 0)

    def test_queued(self):
        from tests.perf.chart_space_scene import QueuedSurface
        from PySide6.QtCore import QEventLoop, QTimer
        from time import perf_counter_ns
        for case in ("K02","K05"):
            r = QueuedSurface(case,"both")
            w = r.window
            self.addCleanup(w.close)
            p = Sample()
            r.probes = {0:p}
            for n in (1,4,10):
                r.consume(dict(data=n,sample=perf_counter_ns(),received=perf_counter_ns()))
            self.assertEqual(p.view,10)
            self.assertFalse(hasattr(p,"data"))
            loop = QEventLoop()
            timeout = QTimer(loop)
            timeout.setSingleShot(True)
            timeout.timeout.connect(loop.quit)
            timeout.start(8000)
            r.channel.applied.connect(loop.quit)
            loop.exec()
            self.assertEqual(p.data,10)
            self.assertFalse(r.faults)
            self.assertFalse(r.submitted)
            self.assertEqual(w.data_status()["revisions"][0],10)
            np.testing.assert_array_equal(w._objects[0].meta["volume"].values,r.source.snapshot(10)["values"])
            r.channel.close()

    def test_sparse(self):
        r = SpaceScene("K04","data16")
        w = r.window
        self.addCleanup(w.close)
        r.probes = {0:Sample()}
        for n in (1,5):
            r.consume(dict(data=n,sample=n,received=n))
            self.assertEqual(w.data_status()["revisions"][0],n)
            np.testing.assert_array_equal(w._objects[0].meta["volume"].values,r.source.snapshot(n)["values"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
