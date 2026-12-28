# -*- coding: utf-8 -*-
"""导航器的六向按钮、点击阈值、回写与键盘归属。"""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import charts as ch
from InstructionX_UIKit.theme import ThemeManager
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from InstructionX_UIKit.charts.three import ChartCamera, ChartViewNavigator
from InstructionX_UIKit.charts.three.camera import FACES, opposite
APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


class Navigation(unittest.TestCase):
    def setUp(self):
        self.camera = ChartCamera()
        self.n = ChartViewNavigator(camera=self.camera)
        self.addCleanup(self.n.close)
        self.n.setAttribute(Qt.WA_ShowWithoutActivating)
        self.n.resize(self.n.sizeHint())
        self.n.show()
        APP.processEvents()

    def test_axes(self):
        for face in FACES:
            self.camera.reset()
            button = self.n._buttons[face]
            QTest.mouseClick(button, Qt.LeftButton)
            self.assertEqual(self.camera.pose.face(), face)
            self.assertTrue(self.n._buttons[opposite(face)].isHidden())
            QTest.mouseClick(button, Qt.LeftButton)
            self.assertEqual(self.camera.pose.face(), opposite(face))
            self.assertTrue(button.isHidden())
        QTest.mouseClick(self.n._toggle, Qt.LeftButton)
        self.assertEqual(self.camera.pose.projection, "perspective")
        self.n.configure(show_projection=False)
        self.assertTrue(self.n._toggle.isHidden())

    def test_drag(self):
        before = self.camera.snapshot()
        self.n.begin(QPointF(40, 60), "+Z")
        self.n.move_gesture(QPointF(43, 60))
        self.assertEqual(self.camera.snapshot(), before)
        self.n.move_gesture(QPointF(44, 60))
        self.assertNotEqual(self.camera.snapshot(), before)
        self.n.cancel()
        self.assertEqual(self.camera.snapshot(), before)
        self.n.begin(QPointF(), "+Z")
        self.n.finish(QPointF(20, 50))
        self.assertIsNone(self.camera.pose.face())
        self.camera.reset()
        self.n.begin(QPointF(), "+Z")
        self.n.move_gesture(QPointF(30, 50))
        self.n.hide()
        self.assertEqual(self.camera.snapshot(), before)

    def test_keyboard(self):
        QTest.keyClick(self.n, Qt.Key_3, Qt.KeypadModifier)
        self.assertEqual(self.camera.pose.face(), "+X")
        QTest.keyClick(self.n, Qt.Key_7, Qt.ControlModifier | Qt.KeypadModifier)
        self.assertEqual(self.camera.pose.face(), "-Z")
        QTest.keyClick(self.n, Qt.Key_5, Qt.KeypadModifier)
        mode = self.camera.pose.projection
        self.assertEqual(mode, "perspective")
        QTest.keyClick(self.n, Qt.Key_Home)
        self.assertEqual(self.camera.pose.projection, mode)
        changes = []
        self.n.action.connect(changes.append)
        old = self.camera
        other = ChartCamera()
        self.n.bind_camera(other)
        old.align("+Y")
        self.assertIsNone(other.pose.face())
        self.assertFalse(changes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
