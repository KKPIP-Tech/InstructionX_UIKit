# -*- coding: utf-8 -*-
"""视频检视器当前适配项的再次激活、缩放百分比和映射版本。"""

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

from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaView
from _media_wait import until


class Fit(unittest.TestCase):
    def setUp(self):
        self.w = w = VideoViewer()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(880, 572)
        self.image = QImage(320, 180, QImage.Format_RGBA8888)
        self.image.fill(Qt.blue)
        w.set_frame(self.image, frame_id=55)
        w.show()
        until(lambda: w.displayed_frame)
        self.modes = w._mode
        self.center = w.viewport().rect().center()
        self.events = []
        w.view_changed.connect(self.events.append)

    def activate(self, index):
        QTest.mouseClick(self.modes, Qt.LeftButton, pos=self.modes._item_rects()[index].center().toPoint())

    def test_same_fit_resets_zoom_and_pan_without_losing_transform(self):
        w = self.w
        matrix = (1, 0, 0, 1, 4, 9)
        for i, fit in enumerate(("contain", "cover", "native")):
            with self.subTest(fit=fit):
                self.events.clear()
                w.set_view(fit=fit, pan=(14, 31), zoom=2, transform=matrix)
                self.assertFalse(self.events)
                self.activate(i)
                self.assertEqual(w.view, MediaView(fit, transform=matrix))
                self.assertEqual(self.events, [w.view])
                self.activate(i)
                self.assertEqual(self.events, [w.view])

    def test_space_activation_of_selected_mode(self):
        self.w.set_view(zoom=2, pan=(-20, 16))
        QTest.keyClick(self.modes.focusProxy(), Qt.Key_Space)
        self.assertEqual(self.w.view, MediaView())
        self.assertEqual(self.events, [MediaView()])

    def test_user_view_revision_matches_next_hit(self):
        w = self.w
        before = w.view_revision
        seen = []
        def receive(view):
            seen.append(w.view_revision)
            w.set_view(view)
        w.view_changed.connect(receive)
        self.assertTrue(w.zoom_at(self.center, 1.25))
        until(lambda: w.map_to_source(self.center) is not None)
        self.assertEqual([w.view_revision], seen)
        self.assertGreater(w.view_revision, before)
        self.assertEqual(w.map_to_source(self.center).view_revision, seen[0])
        self.assertIn("125%", w._foot.text())
        self.assertEqual(len(self.events), 1)

    def test_zoom_indicator_and_translation_wont_reset(self):
        w = self.w
        w.set_view(fit="cover", zoom=1.225, pan=(2, 0))
        saved = w.view
        set_language("en", root=w)
        set_translations({"media.viewZoom": "Ratio {value}%"}, root=w)
        self.assertIn("Ratio 122.5%", w._foot.text())
        self.assertEqual(w.view, saved)
        self.assertFalse(self.events)
        self.activate(1)
        self.assertEqual(w.view, MediaView("cover"))
        self.assertEqual(self.events, [w.view])

    def test_manual_pan_only_and_repeated_native_activation(self):
        w = self.w
        w.set_view(fit="native", pan=(-36, 48))
        self.modes.focusProxy().click()
        self.assertEqual(self.events, [MediaView("native")])
        self.assertEqual(w.view, self.events[0])
        self.activate(0)
        self.assertEqual(self.events, [MediaView("native"), MediaView()])

if __name__ == "__main__":
    unittest.main(verbosity=2)
