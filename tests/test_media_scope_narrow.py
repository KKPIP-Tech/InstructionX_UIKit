# -*- coding: utf-8 -*-
"""示波器分栏切换与窄窗冻结、显示量程、代理复查的行为回归。"""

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


import numpy as np
from InstructionX_UIKit.media import AnalysisKey, MediaFrame, ScopeFrame, SignalRange
from InstructionX_UIKit.components import VideoScopes
from InstructionX_UIKit.density import DensityManager


class NarrowScope(unittest.TestCase):
    def setUp(self):
        set_language("zh")
        self.addCleanup(set_language, "zh")
        self.v = v = VideoScopes()
        self.addCleanup(self.dispose, v)
        self.d = DensityManager(v)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(820, 440)
        v.show()
        img = QImage(80, 40, QImage.Format_RGBA8888)
        img.fill(Qt.gray)
        key = AnalysisKey.for_frame(MediaFrame(img, "abc", 17), SignalRange(8))
        v.set_target(key)
        v.set_scope_frame(ScopeFrame.from_planes(key, np.zeros((40, 80), np.uint8)))
        QTest.qWait(40)

    def dispose(self, v):
        v.close()
        v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def resize(self, width):
        self.v.resize(width, 470)
        QTest.qWait(55)
        self.assertEqual(self.v.width(), width)

    def test_dual_is_restored_only_if_user_did_not_change_mode(self):
        v = self.v
        frame = v.scope_frame()
        changes = []
        v.analysis_requested.connect(changes.append)
        v.set_mode("dual", target=.82)
        self.resize(639)
        self.assertEqual((v._tabs.count(), v._tabs.current()), (4, 0))
        self.assertIn("亮度", v._tabs.current_text())
        self.resize(640)
        self.assertEqual((v._tabs.count(), v._tabs.current()), (5, 0))
        self.assertIn("双窗", v._tabs.current_text())
        self.resize(480)
        QTest.mouseClick(v._tabs, Qt.LeftButton, Qt.NoModifier, v._tabs._choices[3].geometry().center())
        self.assertEqual(v._mode, "scopeHist")
        self.resize(820)
        self.assertEqual(v._tabs.current(), 4)
        self.assertEqual(v._target, .82)
        self.assertIs(v.scope_frame(), frame)
        self.assertFalse(changes)

    def test_wide_to_touch_keeps_hold_range_and_all_choices(self):
        v = self.v
        for language in ("zh", "en"):
            set_language(language)
            self.resize(900)
            self.d.apply("touch")
            QTest.qWait(30)
            self.resize(480)
            for control in (v._tabs, *v._tabs._choices, v._hold, v._full):
                self.assertTrue(control.isVisible())
                self.assertTrue(control.parentWidget().rect().contains(control.geometry()))
                self.assertGreaterEqual(control.width(), control.sizeHint().width())
            flags = []
            v.hold_changed.connect(flags.append)
            QTest.mouseClick(v._hold, Qt.LeftButton)
            self.assertEqual(flags, [True])
            QTest.mouseClick(v._full, Qt.LeftButton)
            self.assertTrue(v._full.isChecked())
            v.set_hold(False)
            v._full.setChecked(False)

    def test_pending_freeze_and_compatible_selectors(self):
        v = self.v
        self.resize(480)
        v.set_hold(True)
        v.set_mode("vector", target=.64)
        set_language("en")
        self.assertEqual(v._tabs.current_text(), "Vector")
        v.set_compact(True)
        self.assertEqual(v._menu.currentIndex(), 2)
        v._menu.activated.emit(1)
        self.assertEqual(v._mode, "scopeRGB")
        v.set_compact(False)
        self.assertTrue(v._hold.isChecked())
        self.assertEqual(v._tabs.current_text(), "RGB")
        self.resize(840)
        self.assertEqual(v._tabs.current(), 2)
        self.assertEqual(v._target, .64)
        self.assertEqual(v.scope_frame().key.frame_id, 17)


if __name__ == "__main__":
    unittest.main(verbosity=2)
