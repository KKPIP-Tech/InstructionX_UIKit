# -*- coding: utf-8 -*-
"""窄栏内校验帧标识、模式选择和冻结状态。"""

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


class ScopeLayout(unittest.TestCase):
    def test_compact(self):
        v = VideoScopes(compact=True)
        self.addCleanup(v.close)
        v.resize(246, 276)
        v.show()
        img = QImage(48, 28, QImage.Format_RGBA8888)
        img.fill(Qt.gray)
        key = AnalysisKey.for_frame(MediaFrame(img, "abc", 17), SignalRange(8))
        v.set_target(key)
        v.set_scope_frame(ScopeFrame.from_planes(key, np.zeros((28, 48), np.uint8)))
        v._menu.activated.emit(3)
        APP.processEvents()
        self.assertLessEqual(v.width(), 246)
        self.assertEqual(v._mode, "scopeHist")
        self.assertIn("17", v._info.text())
        self.assertNotIn("1344", v._info.text())
        self.assertIn("1344", v._info.toolTip())
        v.set_hold(True)
        v.set_compact(False)
        self.assertTrue(v._tabs.isVisible())
        self.assertFalse(v._menu.isVisible())
        self.assertTrue(v._hold.isChecked())
        self.assertIn("1344", v._info.text())
        v.set_mode("rgb")
        v.set_compact(True)
        self.assertEqual(v._menu.currentIndex(), 1)
        self.assertEqual(v.scope_frame().key, key)


if __name__ == "__main__":
    unittest.main(verbosity=2)
