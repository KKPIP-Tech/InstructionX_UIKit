# -*- coding: utf-8 -*-
"""连续广播位置不得清空声对象列表或覆盖采样精度。"""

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


from dataclasses import replace
from InstructionX_UIKit.components import SpatialAudioPanner
from InstructionX_UIKit.media import SoundObject


class MovingObjects(unittest.TestCase):
    def test_move_without_reset(self):
        v = SpatialAudioPanner()
        self.addCleanup(v.close)
        a = SoundObject("a", (0., .1, .2), "A")
        b = SoundObject("b", (0., .27, .37), "B")
        changes, resets, emitted = [], [], []
        v.set_objects((a, b), 1)
        v.select(("a", "b"), "b")
        v._list.model().rowsRemoved.connect(lambda *args: resets.append(True))
        v.selection_changed.connect(lambda *args: changes.append(args))
        v.position_requested.connect(emitted.append)
        for n in range(2, 62):
            moved = replace(b, xyz=(n*.00131, .27, .37), version=n)
            self.assertTrue(v.set_objects((a, moved), n))
            self.assertEqual(v.objects()[1].xyz, moved.xyz)
            self.assertAlmostEqual(v._fields[0].value(), moved.xyz[0], delta=.00501)
        self.assertEqual((resets, changes, emitted), ([], [], []))
        self.assertEqual(v._list.currentData(), "b")
        self.assertEqual(v.selection(), (("a", "b"), "b"))
        self.assertTrue(v.set_objects((replace(moved, name="C"), a), 62))
        self.assertTrue(v._list.itemText(0).endswith("C"))
        self.assertEqual(v._list.currentData(), "b")
        self.assertTrue(v.set_objects((a,), 63))
        self.assertEqual(v.selection(), (("a",), "a"))
        self.assertEqual(len(changes), 1)
        self.assertTrue(v.set_objects((a,), 1, reset=True))
        self.assertEqual(v._list.currentIndex(), -1)
        self.assertEqual(v.selection(), ((), None))



if __name__ == "__main__":
    unittest.main(verbosity=2)
