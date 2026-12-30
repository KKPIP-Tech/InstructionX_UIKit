# -*- coding: utf-8 -*-
"""连续换数、俯视、透视和暗色下三维标签与完整重画对照。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Notes(unittest.TestCase):
    def test_layout(self):
        from InstructionX_UIKit.charts.three.overlay import _label_area
        p = Player("contour3D")
        w = p.widget
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(960,600)
        w.show()
        APP.processEvents()
        old = w._objects
        p.play(.24)
        region = _label_area(w, old)
        self.assertIsNotNone(region)
        self.assertLess(region.boundingRect().width(),w.width())
        for obj in (old[0],w._objects[0]):
            for pt,text in obj.meta["labels"]:
                xy = w.project(pt)
                if w.projection().plot.contains(xy):
                    self.assertTrue(region.contains(xy.toPoint()), text)
        w.hide()
        self.assertIsNone(_label_area(w,old))

    @unittest.skipUnless(APP.platformName()=="windows","需要实窗")
    def test_window(self):
        from tests.perf.native_screen import read_composed_client
        from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
        from test_chart_composition3d import Watch
        self.enterContext(checked_callbacks())

        def image():
            a = read_composed_client(w).convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(a.constBits(),np.uint8).reshape(a.height(),a.width(),4).copy()

        p = Player("contour3D")
        w = p.widget
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1180,696)
        self.addCleanup(w.close)
        w.show()
        port = w._surface
        wait_for_scene(lambda:port._activity._submitted,"准备目标")
        QTest.qWait(100)
        watch = Watch()
        for v in (w,w._overlay,port,w.navigator):
            v.installEventFilter(watch)
        for k in range(4):
            if k==1:
                w.camera.align("+Z",flip=False)
            if k==2:
                w.resize(997,578)
                w.camera.set_camera({"projection":"perspective","yaw":12,"tilt":72})
            if k==3:
                ThemeManager.instance().set_mode("dark")
            QTest.qWait(150)
            first = image()
            watch.events.clear()
            for n in (1,4,3):
                for _ in range(n):
                    p.play(.36)
                wait_for_scene(lambda: port._activity._submitted and port.stats["dataRevision"] == w._geometry_version, "更新标签")
            QTest.qWait(70)
            areas = [bounds for name,bounds,_ in watch.events if name=="Overlay"]
            self.assertTrue(areas)
            self.assertTrue(all(b[2]<w.width() or b[3]<w.height() for b in areas), areas)
            direct = [d for name,_,d in watch.events if name=="Surface"]
            self.assertEqual(direct,[True]*3,watch.events)
            partial = image()
            self.assertGreater(np.count_nonzero(first!=partial),100)
            previous = port.stats["frames"]
            w._request()
            wait_for_scene(lambda: port._activity._submitted and port.stats["frames"] > previous,
                           "完整重绘并提交")
            full = image()
            self.assertLessEqual(np.count_nonzero(partial!=full),12,k)


if __name__ == "__main__":
    unittest.main(verbosity=2)
