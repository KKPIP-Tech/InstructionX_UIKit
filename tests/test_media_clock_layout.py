# -*- coding: utf-8 -*-
"""播放条保留媒体名称、逐帧与播放状态，触控切换不能卡在上一档宽度。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


from InstructionX_UIKit.components import MediaTransport
from InstructionX_UIKit.density import DensityManager


class TransportLayout(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.addCleanup(set_language, "zh")
        self.t = t = MediaTransport()
        self.density = DensityManager(t)
        self.addCleanup(self.dispose)
        self.commands = []
        t.command_requested.connect(self.commands.append)
        t.setAttribute(Qt.WA_ShowWithoutActivating)
        t.resize(1080, 350)
        t.set_state(length=200, frame_rate=60, position=68, playing=True, name="Coast 01")
        t.show()
        QTest.qWait(45)

    def dispose(self):
        self.t.close()
        self.t.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def check(self, width):
        t = self.t
        t.resize(width, 395)
        QTest.qWait(45)
        self.assertEqual(t.width(), width)
        for child in (t._time, t._seek, t._icons["previous"], t._icons["next"], t._icons["play"]):
            self.assertTrue(child.isVisible())
            self.assertTrue(child.parentWidget().rect().contains(child.geometry()))
        self.assertEqual(t.position(), 68)
        self.assertTrue(t.is_playing())
        self.assertFalse(self.commands)

    def test_touch(self):
        t = self.t
        self.density.apply("touch")
        QTest.qWait(50)
        self.check(480)
        self.assertFalse(t._volume_view.isVisible())
        self.check(965)
        self.assertTrue(t._volume_view.isVisible())
        self.check(320)
        self.assertFalse(t._name.isVisible())
        self.assertGreaterEqual(t._icons["play"].width(), 44)
        self.check(920)
        self.assertEqual(t._name.text(), "Coast 01")
        QTest.mouseClick(t._icons["play"], Qt.LeftButton)
        self.assertEqual([cmd.kind for cmd in self.commands], ["pause"])

    def test_long_source_after_show(self):
        t = self.t
        long_name = "master_01/" + "镜头_01_" * 40 + "sequence.mov"
        t.set_state(length=200, frame_rate=60, position=68, playing=True, name=long_name)
        QTest.qWait(30)
        self.assertEqual(t.width(), 1080)
        for width in (845, 620, 480, 810):
            self.check(width)
            self.assertEqual(t._name.accessibleName(), long_name)
            if t._name.isVisible():
                self.assertTrue(t._name.text().endswith(".mov"))
                self.assertIn("…", t._name.text())
                self.assertLessEqual(t._name.fontMetrics().horizontalAdvance(t._name.text()), t._name.width()+1)
                self.assertEqual(t._name.toolTip(), long_name)
        t.set_state(length=200, frame_rate=60, position=68, playing=True, name="短片")
        self.assertEqual(t._name.text(), "短片")


if __name__ == "__main__":
    unittest.main(verbosity=2)
