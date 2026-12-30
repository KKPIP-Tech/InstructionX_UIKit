# -*- coding: utf-8 -*-
"""媒体组合工作台在每个展示帧更新分析目标，暂停、冻结和循环不沿用上一段统计。"""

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

from demo.media_workbench import MediaWorkbench
from _media_wait import until


class TimelineScopes(unittest.TestCase):
    def setUp(self):
        v = self.v = MediaWorkbench()
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.resize(1328, 840)
        v.show()
        self.visible(480)
        self.reported = []
        v.scopes.analysis_requested.connect(lambda key: self.reported.append(key.identity))
        v.tools.setCurrentIndex(0)
        v.transport.request("play")
        v._alarm.setInterval(600000)

    def visible(self, index, *, held=False):
        v = self.v
        until(lambda: v.video.displayed_frame and v.video.displayed_frame.frame_id == index, 15)
        identity = v.video.displayed_frame.identity
        until(lambda: v.scopes.analysis_key() and v.scopes.analysis_key().identity == identity, 15)
        if not held:
            until(lambda: v.scopes.scope_frame() and v.scopes.scope_frame().key.identity == identity, 15)

    def show(self, index, **options):
        self.v.project.seek(index)
        self.v.show_frame()
        self.visible(index, **options)

    def test_each_frame_and_pause(self):
        self.assertTrue(self.v._alarm.isActive())
        for i in (481, 482, 485, 486):
            self.show(i)
        self.v.pause()
        self.visible(486)
        self.assertEqual([row[3] for row in self.reported], [481, 482, 485, 486])
        self.assertEqual(self.v.scopes.scope_frame().proxy_size, (240, 135))

    def test_hold_release_between_old_intervals(self):
        self.show(481)
        v = self.v
        frozen = v.scopes.scope_frame()
        v.scopes.set_hold(True)
        for index in (482, 483, 487):
            self.show(index, held=True)
        self.assertIs(v.scopes.scope_frame(), frozen)
        self.assertEqual([row[3] for row in self.reported], [481])
        v.scopes.set_hold(False)
        self.visible(487)
        self.assertEqual([row[3] for row in self.reported], [481, 487])

    def test_large_seek_and_hide_sidebar(self):
        self.show(489)
        v = self.v
        v.side.set_current(1)
        self.show(58, held=True)
        self.show(186, held=True)
        self.assertEqual([row[3] for row in self.reported], [489])
        v.side.set_current(0)
        self.visible(186)
        self.assertEqual([row[3] for row in self.reported], [489, 186])

    def test_coalesce_changes_before_paint(self):
        v = self.v
        for frame in [61, 66, 192, 653, 496]:
            v.project.seek(frame)
            v.show_frame()
        self.visible(496)
        self.assertEqual([row[3] for row in self.reported], [496])


if __name__ == "__main__":
    unittest.main(verbosity=2)
