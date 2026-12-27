# -*- coding: utf-8 -*-
"""嵌入素材库与单行时钟保留独立模式的身份和交互。"""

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

from _media_wait import until
from InstructionX_UIKit.components import MediaBin, MediaTransport
from InstructionX_UIKit.media import MediaAsset


class Embedded(unittest.TestCase):
    def test_compact(self):
        v = MediaBin(compact=True)
        self.addCleanup(v.close)
        v.set_assets([MediaAsset("a", "片段", 180, 60)], revision=1)
        v.set_selection(("a",))
        v.set_asset_range("a", 1, 90)
        v.resize(268, 280)
        v.show()
        until(lambda: bool(v.viewport().hits))
        self.assertLess(v.width(), 300)
        self.assertFalse(v._browse.isVisible())
        v.set_compact(False)
        self.assertTrue(v._browse.isVisible())
        self.assertEqual(v.selection(), ("a",))
        self.assertEqual(v.asset_range("a").end, 91)
        v.set_compact(True)
        self.assertFalse(v._tree.isVisible())

    def test_inline(self):
        v = MediaTransport(inline=True)
        self.addCleanup(v.close)
        v.set_state(frame_rate=60, length=960, position=480)
        v.set_capabilities(["play", "pause", "step", "seek"])
        v.resize(660, 36)
        v.show()
        APP.processEvents()
        self.assertLessEqual(v.height(), 44)
        self.assertFalse(v._first.isVisible())
        self.assertTrue(v._time.isVisible())
        commands = []
        v.command_requested.connect(commands.append)
        v._icons["next"].click()
        c, = commands
        self.assertEqual((c.kind, c.value), ("step", 1))
        self.assertEqual(v.position(), 480)
        v.acknowledge(c, frame=481)
        self.assertEqual(v.position(), 481)


if __name__ == "__main__":
    unittest.main(verbosity=2)
