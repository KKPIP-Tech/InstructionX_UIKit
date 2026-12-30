# -*- coding: utf-8 -*-
"""三维散点和气泡的框选、读值与脚本复制。"""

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
from PySide6.QtTest import QTest
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class ChartSelection(unittest.TestCase):
    def test_brush(self):
        w = AtlasWindow("scatter3D")
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1042,765)
        w.show()
        for key in ("scatter3D","bubble3D"):
            w.select(key)
            APP.processEvents()
            self.assertIn("Alt",w.result.text())
            chart = w.player.widget
            chart.camera.align("+Z",flip=False)
            rect = chart.projection().plot
            chart.item_clicked.emit(dict(series="站点",world=[0,0,0],dataIndex=0))
            self.assertIn("站点",w.result.text())
            a,b = rect.topLeft().toPoint(),rect.bottomRight().toPoint()
            QTest.mousePress(chart,Qt.LeftButton,Qt.AltModifier,a)
            QTest.mouseRelease(chart,Qt.LeftButton,Qt.AltModifier,b)
            self.assertIn("ID",w.result.text())
            self.assertIn(str(len(chart.points_in_rect(rect))),w.result.text())
            self.assertTrue(w.player.play(1/60))
            self.assertEqual(chart.camera.pose.face(),"+Z")
            self.assertFalse(chart._brush_points)
            w.tab.set_current(1,False)
            ns = dict(__name__="example")
            exec(w._code,ns)
            self.addCleanup(ns["chart"].close)
            self.assertTrue(ns["chart"].option()["brush3D"]["enabled"])
            w.tab.set_current(0,False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
