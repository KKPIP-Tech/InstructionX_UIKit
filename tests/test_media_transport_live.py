# -*- coding: utf-8 -*-
"""切换直播、回看和普通媒体时的定位能力与时间读数。"""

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


class LiveTransport(unittest.TestCase):
    def setUp(self):
        set_language("zh")
        self.addCleanup(set_language, "zh")

    def make(self, **kwargs):
        t = MediaTransport(**kwargs)
        self.addCleanup(self.dispose, t)
        t.setAttribute(Qt.WA_ShowWithoutActivating)
        t.set_state(frame_rate=60, length=None, live=True, playing=True, position=90)
        t.resize(810, 46 if kwargs.get("inline") else 340)
        t.show()
        QTest.qWait(35)
        return t

    @staticmethod
    def dispose(t):
        t.close()
        t.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_live_without_seek(self):
        t = self.make()
        self.assertEqual(t._count.text(), "直播")
        self.assertFalse(t._seek.isVisible())
        self.assertFalse(t._duration.isVisible())
        self.assertFalse(t._modes_view.isVisible())
        self.assertFalse(t._icons["previous"].isVisible())
        self.assertFalse(t._icons["next"].isVisible())
        self.assertTrue(t._icons["play"].isVisible())
        self.assertIsNone(t.request("mode", "repeat"))
        self.assertIsNone(t.request("seek", 70))
        t.resize(420, 362)
        t.resize(822, 362)
        self.assertFalse(t._modes_view.isVisible())
        set_language("en")
        self.assertEqual(t._count.text(), "Live")
        self.assertTrue(t.set_state(frame_rate=60, length=200, live=False))
        self.assertTrue(t._seek.isVisible())
        self.assertTrue(t._duration.isVisible())
        self.assertTrue(t._modes_view.isVisible())
        self.assertTrue(t._icons["next"].isVisible())

    def test_inline_live(self):
        t = self.make(inline=True)
        self.assertTrue(t._duration.isVisible())
        self.assertEqual(t._duration.text(), "直播")
        self.assertFalse(t._seek.isVisible())
        self.assertTrue(t.set_position(1560))
        self.assertEqual(t._time.text(), "00:00:26:00")
        t.set_state(frame_rate=60, length=60)
        self.assertEqual(t._duration.text(), "00:00:01:00")
        self.assertTrue(t._seek.isVisible())
        self.assertFalse(t._modes_view.isVisible())

    def test_dvr_capabilities(self):
        t = self.make()
        t.set_state(frame_rate=60, live=True, length=300, position=153, playing=True)
        self.assertIn("直播", t._count.text())
        self.assertIn("300", t._count.text())
        self.assertTrue(t._seek.isVisible())
        t.set_capabilities({"pause"})
        self.assertFalse(t._seek.isVisible())
        self.assertEqual(t._count.text(), "直播")
        self.assertTrue(t._icons["play"].isEnabled())
        t.set_capabilities({"pause", "seek", "step"})
        self.assertTrue(t._seek.isVisible())
        self.assertTrue(t._icons["previous"].isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
