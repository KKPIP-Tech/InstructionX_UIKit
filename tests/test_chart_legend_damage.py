# -*- coding: utf-8 -*-
"""动态页脚和变动色标仅更新标注所在区域，合成结果与全量绘制一致。"""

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
from test_chart_composition3d import Watch
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Regions(unittest.TestCase):
    @unittest.skipUnless(APP.platformName()=="windows","需要实窗")
    def test_window(self):
        from tests.perf.native_screen import read_composed_client
        from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
        self.enterContext(checked_callbacks())

        def image():
            a = read_composed_client(w).convertToFormat(QImage.Format_RGBA8888)
            return np.frombuffer(a.constBits(),np.uint8).reshape(a.height(),a.width(),4).copy()

        for key in ("streamtube3D","line3D","deformation3D","tensor3D","uncertainty3D"):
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
            overlays = [bounds for name,bounds,_ in h.events if name=="Overlay"]
            self.assertTrue(overlays)
            for x,y,width,height in overlays:
                self.assertTrue(width<=88 or height<=36,(key,overlays))
            draws = [direct for name,_,direct in h.events if name=="Surface"]
            self.assertEqual(draws,[True]*4,(key,h.events))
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
