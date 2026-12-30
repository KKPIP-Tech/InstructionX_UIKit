# -*- coding: utf-8 -*-
"""三维实窗仅写入几何，保留轴标，视角变动和跨尺寸时重算。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
import numpy as np
from PySide6.QtCore import QEvent,QObject,Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from demo.chart_lab.atlas.player import Player
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Watch(QObject):
    def __init__(self):
        super().__init__()
        self.events = []

    def eventFilter(self, obj, event):
        if event.type()==QEvent.Paint:
            self.events.append((type(obj).__name__,event.rect().getRect(),
                                getattr(getattr(obj,"_activity",None),"_dispatching",False)))
        return False


class Composition(unittest.TestCase):
    def test_dependencies(self):
        from InstructionX_UIKit.charts.three.overlay import stable_annotations
        p = Player("scatter3D")
        w = p.widget
        self.addCleanup(w.close)
        before = w._objects
        p.play(.4)
        self.assertTrue(stable_annotations(w,before))
        for field in ("areaLegend","legend","axisTransform","labels"):
            before[0].meta[field] = "变更"
            self.assertFalse(stable_annotations(w,before))
            del before[0].meta[field]
        p = Player("surface3D")
        w = p.widget
        self.addCleanup(w.close)
        before = w._objects
        p.play(.4)
        self.assertTrue(stable_annotations(w,before))
        before[0].scale.unit = "测量"
        self.assertFalse(stable_annotations(w,before))

    @unittest.skipUnless(APP.platformName()=="windows","需要实窗")
    def test_window(self):
        from tests.perf.native_screen import read_composed_client
        from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
        self.enterContext(checked_callbacks())

        def image():
            a = read_composed_client(w).convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(a.constBits(),np.uint8).reshape(a.height(),a.width(),4).copy()

        for key in ("scatter3D","surface3D","isosurface3D"):
            p = Player(key)
            w = p.widget
            w.setAttribute(Qt.WA_ShowWithoutActivating)
            w.resize(918,566)
            self.addCleanup(w.close)
            w.show()
            port = w._surface
            wait_for_scene(lambda:port._activity._submitted,"准备目标")
            QTest.qWait(100)
            base = image()
            h = Watch()
            for v in (w,w._overlay,port,w.navigator):
                v.installEventFilter(h)
            for i in range(4):
                p.play(.6)
                wait_for_scene(lambda: port._activity._submitted and port.stats["dataRevision"] == w._geometry_version, "绘制数据")
            self.assertEqual(len(h.events),4,(key,h.events))
            self.assertTrue(all(name=="Surface" and direct for name,_,direct in h.events),h.events)
            latest = image()
            self.assertGreater(np.count_nonzero(base!=latest),800,key)
            previous = port.stats["frames"]
            w._request()
            wait_for_scene(lambda: port._activity._submitted and port.stats["frames"] > previous,
                           "完整重绘并提交")
            full = image()
            self.assertLessEqual(np.count_nonzero(latest!=full),12,key)
            h.events.clear()
            p.play(.02)
            w.camera.align("+Z",flip=False)
            w.resize(842,537)
            QTest.qWait(170)
            self.assertIn("Overlay",[r[0] for r in h.events])
            self.assertEqual(port.stats["cameraRevision"],w.camera.revision)
            self.assertEqual(port.stats["dataRevision"],w._geometry_version)
            self.assertEqual(port.renderTarget().pixelSize(),w.size()*w.devicePixelRatioF())
            w.hide()
            count = port.stats["frames"]
            p.play(.7)
            QTest.qWait(60)
            self.assertEqual(count,port.stats["frames"])
            w.show()
            wait_for_scene(lambda: port._activity._submitted and port.stats["dataRevision"] == w._geometry_version, "恢复最新数据")
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
