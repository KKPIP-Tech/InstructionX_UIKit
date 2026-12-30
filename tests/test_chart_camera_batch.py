# -*- coding: utf-8 -*-
"""实时数据和相机同轮变动只能提交一次，不遗漏最后的状态。"""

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
from tests.perf.qt_window_check import wait_for_scene
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


@unittest.skipUnless(APP.platformName()=="windows","需要实窗")
class Combined(unittest.TestCase):
    def test_both(self):
        p = Player("scatter3D")
        w = p.widget
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(932,608)
        w.show()
        port = w._surface
        wait_for_scene(lambda:port._activity._submitted,"窗口就绪")
        QTest.qWait(120)
        for face in ("+Z","-Y","+X","-Z"):
            before = port.stats["frames"]
            p.play(.3)
            w.camera.align(face,flip=False)
            p.play(.4)
            wait_for_scene(lambda:port.stats["dataRevision"]==w._geometry_version,"提交")
            QTest.qWait(42)
            self.assertEqual(port.stats["frames"],before+1)
            self.assertGreater(port.stats["lastGeometryBytes"],0)
            self.assertEqual(port.stats["cameraRevision"],w.camera.revision)
            self.assertFalse(port._activity._pending)


if __name__ == "__main__":
    unittest.main(verbosity=2)
