# -*- coding: utf-8 -*-
"""三维移动读数和选中、导出、相机、版本互不污染。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.charts.three import Chart3DWidget
from PySide6.QtGui import QColor

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def move(w, pos):
    APP.sendEvent(w, QMouseEvent(QEvent.MouseMove, pos, pos, Qt.NoButton, Qt.NoButton, Qt.NoModifier))


class Hover(unittest.TestCase):
    def view(self, **option):
        w = Chart3DWidget()
        self.addCleanup(w.close)
        w.resize(884, 508)
        option["animation"] = False
        w.set_option(option)
        return w

    def test_occlusion_and_export(self):
        w = self.view(grid3D=dict(labels=["东", "北", "高"], unit="m"),
                      series=[dict(name=name,type="scatter3D",symbolSize=24,color=color,
                                   data=[[0,0,z]]) for z,name,color in [(-1,"低","blue"),(1,"高","red")]])
        for mode in ("orthographic", "perspective"):
            w.camera.set_camera(dict(projection=mode))
            w.camera.align("+Z",flip=False)
            pos = w.project([0,0,1])
            before = w.export_image()
            revision = w._geometry_version
            move(w, pos)
            APP.processEvents()
            self.assertIn("高", w.tooltip._lines[0])
            self.assertEqual(w.tooltip._lines[0][0],QColor("red"))
            self.assertEqual([row[1] for row in w.tooltip._lines[1:]],["东","北","高"])
            self.assertEqual(w.tooltip._lines[-1][2],"1 m")
            self.assertEqual(w.export_image(),before)
            self.assertIsNone(w.selected_item())
            self.assertEqual(w._geometry_version,revision)
            w.camera.align("-Z",flip=False)
            APP.processEvents()
            self.assertEqual(w.tooltip._lines[0][0],QColor("blue"))
            self.assertIn("低",w.tooltip._lines[0])
            self.assertEqual(w.tooltip._lines[-1][2],"-1 m")
            self.assertNotIn("color",w.item_at(pos))
            w._begin(pos, Qt.NoModifier)
            self.assertFalse(w.tooltip.active)
            w.cancel_gesture()

    def test_live(self):
        w = self.view(grid3D=dict(bounds=[[-1]*3,[1]*3]),
                      tooltip=dict(valueFormat=dict(precision=3,unit="Pa")),
                      series=[dict(name="甲",type="scatter3D",symbolSize=23,
                                   data=dict(points=[[0,0,0]],values=[1.5],ids=["A"],labels=["探头"]))])
        pos = w.project([0,0,0])
        for _ in range(24):
            move(w, pos)
        APP.processEvents()
        self.assertIn("探头", w.tooltip._lines[0][1])
        self.assertEqual(w.tooltip._lines[0][2],"1.500 Pa")
        self.assertTrue(w.set_series_data(0,[[0,0,0,2.5]],revision=1))
        APP.processEvents()
        self.assertEqual(w.tooltip._lines[0][2],"2.500 Pa")
        w.update_option(dict(tooltip=dict(show=False)))
        self.assertFalse(w.tooltip.active)
        w.update_option(dict(tooltip=dict(show=True)))
        move(w,pos)
        APP.sendEvent(w,QEvent(QEvent.Leave))
        APP.processEvents()
        self.assertFalse(w.tooltip.active)
        move(w,pos)
        w.on_ui_deactivated()
        APP.processEvents()
        self.assertFalse(w.tooltip.active)
        self.assertFalse(w.tooltip.timer.isActive())
        w.on_ui_activated()
        move(w,pos)
        APP.processEvents()
        self.assertTrue(w.tooltip.active)
        move(w,QPointF(w.navigator.geometry().center()))
        self.assertFalse(w.tooltip.active)


if __name__ == "__main__":
    unittest.main(verbosity=2)
