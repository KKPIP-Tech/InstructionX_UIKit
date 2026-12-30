# -*- coding: utf-8 -*-
"""图鉴灵敏度、视角和导航器的脚本复现及极窄宽度工具栏。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import Qt
from demo.chart_lab.atlas.window import AtlasWindow
from PySide6.QtCore import QPointF
import math
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Navigation(unittest.TestCase):
    def test_angles_and_copy(self):
        w = AtlasWindow("scatter3D")
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        APP.processEvents()
        v = w.player.widget
        w.plane.setCurrentIndex(2)
        self.assertEqual(w.turn.currentIndex(),1)
        for i,rate in enumerate((.2,.4,.6,.8)):
            before = v.camera.snapshot()
            revision = v.diagnostics()["geometryRevision"]
            w.turn.setCurrentIndex(i)
            self.assertEqual(v.camera.sensitivity,rate)
            self.assertEqual(v.camera.snapshot(),before)
            self.assertEqual(v.diagnostics()["geometryRevision"],revision)
            v.navigator.begin(QPointF(42,60))
            v.navigator.finish(QPointF(62,60))
            self.assertAlmostEqual(abs(v.camera.pose.yaw-before["yaw"]),math.radians(rate*20))
        w._navigator()
        w.tab.set_current(1,False)
        ns = dict(__name__="usage")
        exec(w._code,ns)
        self.addCleanup(ns["chart"].close)
        self.assertEqual(ns["chart"].camera.sensitivity,.8)
        self.assertEqual(ns["chart"].camera.pose,v.camera.pose)
        self.assertTrue(ns["chart"].navigator.isHidden())
        w.tab.set_current(0,False)
        w.reset.click()
        self.assertEqual(w.turn.currentIndex(),1)
        self.assertEqual(w.player.widget.camera.sensitivity,.4)
        w.select("line")
        self.assertTrue(w.turn.isHidden())

    def test_wrap(self):
        w = AtlasWindow("line3D",embedded=True)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        for key in ("line3D","pie","rangeArea","mesh3D","bode"):
            w.select(key)
            for width in (1180,542,436,332,1180):
                w.resize(width,720)
                APP.processEvents()
                controls = [b for group in w._tool_groups for b in group if b.isVisible()]
                self.assertLessEqual(len(w._tool_rows),5)
                for i,b in enumerate(controls):
                    self.assertGreaterEqual(b.width(),b.minimumSizeHint().width())
                    self.assertTrue(w.preview.rect().contains(b.geometry()))
                    self.assertFalse(any(b.geometry().intersects(c.geometry()) for c in controls[:i]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
