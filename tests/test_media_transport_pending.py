# -*- coding: utf-8 -*-
"""播放、暂停和定位中的目标与宿主确认帧分开显示。"""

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


class PendingTransport(unittest.TestCase):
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

    def test_pending_seek_is_visible_and_rejection_restores_clock(self):
        t = self.make()
        t.set_state(frame_rate=60, length=900, position=30)
        cmd = t.request("seek", 420)
        self.assertEqual(t._seek.value(), 420)
        self.assertEqual(t._time.text(), "00:00:00:30")
        self.assertIn("00:00:07:00", t._note.text())
        self.assertTrue(t.set_position(50))
        self.assertEqual(t._seek.value(), 420)
        self.assertEqual(t.position(), 50)
        self.assertTrue(t.acknowledge(cmd, error="未加载"))
        self.assertEqual(t._seek.value(), 50)
        self.assertEqual(t._note.text(), "未加载")

    def test_step_target_is_fixed_through_external_updates(self):
        t = self.make()
        t.set_state(frame_rate=60, length=900, position=30)
        cmd = t.request("step", -1)
        self.assertEqual(t._seek.value(), 29)
        t.set_position(40)
        self.assertEqual(t._seek.value(), 29)
        self.assertEqual(t.position(), 40)
        self.assertTrue(t.acknowledge(cmd, frame=28))
        self.assertEqual(t._seek.value(), 28)

    def test_inline_rejection_and_play_only(self):
        t = self.make(inline=True)
        t.set_state(frame_rate=60, length=900, position=30)
        t.set_capabilities({"play", "seek"})
        cmd = t.request("play")
        self.assertFalse(t._icons["play"].isEnabled())
        self.assertTrue(t.acknowledge(cmd, error="缓冲失败"))
        self.assertTrue(t._icons["play"].isEnabled())
        self.assertEqual(t._seek.accessibleDescription(), "缓冲失败")
        t.request("seek", 300)
        self.assertIn("00:00:05:00", t._seek.toolTip())

    def test_stale_position_does_not_mask_latest_confirmation(self):
        t = self.make()
        t.set_state(frame_rate=60, length=900, position=30)
        stale = t.request("seek", 170)
        recent = t.request("seek", 450)
        self.assertFalse(t.acknowledge(stale, frame=172))
        self.assertEqual(t._seek.value(), 450)
        self.assertTrue(t.acknowledge(recent, frame=431))
        self.assertEqual(t._seek.value(), 431)
        self.assertEqual(t.position(), 431)

    def test_pause_can_preempt_pending_play(self):
        t = self.make()
        t.set_state(frame_rate=60, length=900, position=30)
        commands = []
        t.command_requested.connect(commands.append)
        t._icons["play"].click()
        self.assertIn("播放", t._note.text())
        self.assertIn("暂停", t._icons["play"].accessibleName())
        self.assertFalse(t.is_playing())
        t._icons["play"].click()
        self.assertEqual([c.kind for c in commands], ["play", "pause"])
        self.assertIn("暂停", t._note.text())
        self.assertTrue(t.acknowledge(commands[-1], playing=False))
        self.assertFalse(t.acknowledge(commands[0], playing=True))
        self.assertFalse(t.is_playing())


if __name__ == "__main__":
    unittest.main(verbosity=2)
