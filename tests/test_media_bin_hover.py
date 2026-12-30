# -*- coding: utf-8 -*-
"""素材卡片按显示时间取帧，结束预览不得遗留宿主画面或旧点击。"""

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

from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent, QWheelEvent
from InstructionX_UIKit.components import MediaBin
from InstructionX_UIKit.media import MediaAsset
from _media_wait import until


class Library(unittest.TestCase):
    def setUp(self):
        b = self.bin = MediaBin()
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        b.setAttribute(Qt.WA_ShowWithoutActivating)
        b.resize(760, 432)
        self.changed = []
        b.preview_requested.connect(self.changed.append)
        self.clip = MediaAsset("first", "预览测试", 4, 30, start=94, revision=5,
                               pts=(2, 2.8, 2.9, 2.95), end_pts=3)
        self.more = tuple(MediaAsset(str(n), str(n), 24, 24) for n in range(24))
        self.images = []
        b.thumbnail_requested.connect(self.images.append)
        b.set_assets((self.clip, *self.more), revision=1)
        b.show()
        self.view = b.viewport()
        until(lambda: bool(self.view.hits))
        self.hero = self.view.hits[0][1]

    def move(self, percent):
        p = QPointF(self.hero.left()+self.hero.width()*percent/100, self.hero.center().y())
        APP.sendEvent(self.view, QMouseEvent(QEvent.MouseMove, p, self.view.mapToGlobal(p),
                                           Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        return p

    def start(self):
        self.changed.clear()
        point = self.move(6)
        until(lambda: self.changed)
        self.assertEqual(self.changed, [("first", 94)])
        return point

    def stopped(self):
        self.assertEqual(self.changed, [("first", 94), None])
        self.assertFalse(self.view.timer.isActive())
        self.assertIsNone(self.view.hover)
        self.assertEqual(self.view.toolTip(), "")
        APP.sendEvent(self.view, QEvent(QEvent.Leave))
        self.assertEqual(len(self.changed), 2)

    def test_irregular_pts_with_nonzero_first_frame(self):
        for x, frame in ((50, 94), (85, 95), (92, 96), (99, 97)):
            self.changed.clear()
            self.move(x)
            until(lambda: bool(self.changed))
            self.assertEqual(self.changed, [("first", frame)])
        self.assertEqual(self.bin.selection(), ())

    def test_poster_and_hover_at_the_same_time(self):
        until(lambda: any(req.source_id == "first" for req in self.images))
        poster = next(req for req in self.images if req.source_id == "first")
        self.assertEqual(poster.frame, 94)
        self.move(50)
        until(lambda: bool(self.changed))
        self.assertEqual(self.changed[0][1], poster.frame)

    def test_resize_cancels_when_rows_reflow(self):
        self.start()
        self.bin.resize(460, 470)
        self.stopped()
        until(lambda: bool(self.view.hits))

    def test_filter_and_old_geometry_before_next_paint(self):
        p = self.start()
        self.bin._query.setText("不存在")
        self.stopped()
        QTest.mouseClick(self.view, Qt.LeftButton, pos=p.toPoint())
        self.assertFalse(self.bin.selection())

    def test_hide_invalidates_queued_preview(self):
        self.start()
        self.move(85)
        self.bin.hide()
        self.stopped()
        self.bin.show()
        until(lambda: bool(self.view.hits))
        self.assertIsNone(self.view.hover)

    def test_window_deactivation_before_first_tick(self):
        self.move(85)
        APP.sendEvent(self.view, QEvent(QEvent.WindowDeactivate))
        self.assertFalse(self.view.timer.isActive())
        self.assertFalse(self.changed)
        self.start()
        APP.sendEvent(self.view, QEvent(QEvent.WindowDeactivate))
        self.stopped()

    def test_wheel_cancels(self):
        p = self.start()
        APP.sendEvent(self.view, QWheelEvent(p, self.view.mapToGlobal(p), QPoint(), QPoint(0, -120),
                                          Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False))
        self.assertGreater(self.view.offset, 0)
        self.stopped()

    def test_proxy_change_cancels_only_current_asset(self):
        self.start()
        self.bin.set_proxy_state("1", "other", revision=1)
        self.assertEqual(len(self.changed), 1)
        self.assertFalse(self.bin.set_proxy_state("first", "older", revision=2))
        self.assertEqual(len(self.changed), 1)
        self.bin.set_proxy_state("first", "proxy", revision=6)
        self.stopped()

    def test_reentrant_selection_does_not_keep_removed_asset(self):
        b = self.bin
        b.selection_changed.connect(lambda *_: b.set_assets(self.more, revision=4))
        QTest.mousePress(self.view, Qt.LeftButton, pos=self.hero.center().toPoint())
        self.assertTrue("first" not in b.selection() and self.view.down is None)
        self.assertFalse(self.view.hits)

    def test_same_source_id_new_version(self):
        self.start()
        self.bin.set_assets((MediaAsset("first", "新版", 60, 30, revision=6),), revision=2)
        self.stopped()
        self.assertFalse(self.bin.selection())


if __name__ == "__main__":
    unittest.main(verbosity=2)
