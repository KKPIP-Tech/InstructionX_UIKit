# -*- coding: utf-8 -*-
"""胶片时间线掠览的结束、定位顺序、滚动与宿主主动撤销。"""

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
from InstructionX_UIKit.components import Filmstrip
from InstructionX_UIKit.media import MediaAsset
from _media_wait import until


class Film(unittest.TestCase):
    def setUp(self):
        s = self.strip = Filmstrip()
        self.v = s.viewport()
        self.addCleanup(s.deleteLater)
        self.addCleanup(s.close)
        s.setAttribute(Qt.WA_ShowWithoutActivating)
        s.resize(860, 392)
        s.set_source(MediaAsset("a", "素材", 960, 60))
        self.history = []
        s.scrubbed.connect(lambda f: self.history.append(("skim", f)))
        s.seek_requested.connect(lambda f: self.history.append(("seek", f)))
        s.range_requested.connect(lambda r: self.history.append(("range", r.source_id, r.start, r.end)))
        s.show()
        APP.processEvents()

    def send(self, event, x, button=Qt.LeftButton):
        v = self.v
        pos = QPointF(x, v.film().center().y())
        held = Qt.NoButton if event == QEvent.MouseButtonRelease else button
        APP.sendEvent(v, QMouseEvent(event, pos, v.mapToGlobal(pos),
                                    Qt.NoButton if event == QEvent.MouseMove else button, held, Qt.NoModifier))
        return pos

    def skim(self, x=210):
        p = self.send(QEvent.MouseMove, x, Qt.NoButton)
        until(lambda: bool(self.history))
        self.assertEqual(self.history, [("skim", self.v.at(x))])
        return p

    def click(self, x):
        self.send(QEvent.MouseButtonPress, x)
        self.send(QEvent.MouseButtonRelease, x)

    def test_seek_with_pending_preview(self):
        self.send(QEvent.MouseMove, 215, Qt.NoButton)
        self.click(600)
        self.assertFalse(self.v.probe.isActive())
        QTest.qWait(36)
        self.assertEqual(self.history, [("seek", self.v.at(600))])

    def test_cancel_before_seek(self):
        self.skim()
        self.send(QEvent.MouseMove, 380, Qt.NoButton)
        self.click(520)
        self.assertEqual(self.history[-2:], [("skim", None), ("seek", self.v.at(520))])
        self.assertIsNone(self.v.hover)
        APP.sendEvent(self.v, QEvent(QEvent.Leave))
        self.assertEqual(len(self.history), 3)

    def test_cancel_before_committing_a_draft(self):
        self.send(QEvent.MouseButtonPress, 530)
        self.send(QEvent.MouseMove, 320)
        until(lambda: bool(self.history))
        self.send(QEvent.MouseButtonRelease, 185)
        self.assertEqual(self.history[-2:], [("skim", None),
                         ("range", "a", self.v.at(185), self.v.at(530)+1)])
        self.assertIsNone(self.v.preview)
        self.assertIsNone(self.strip.selection())

    def test_wheel_ends_old_preview(self):
        p = self.skim()
        before = self.strip._window
        APP.sendEvent(self.v, QWheelEvent(p, self.v.mapToGlobal(p), QPoint(), QPoint(0, 120),
                                         Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False))
        self.assertNotEqual(before, self.strip._window)
        self.assertEqual(self.history[-1], ("skim", None))
        self.assertIsNone(self.v.hover)

    def test_window_switch_stops_autopan(self):
        self.strip.set_window(200, 520)
        self.send(QEvent.MouseButtonPress, 150)
        self.send(QEvent.MouseMove, self.v.width()-1)
        self.assertTrue(self.v.scroll.isActive())
        self.strip.set_window(10, 310)
        self.assertFalse(self.v.scroll.isActive())
        self.send(QEvent.MouseButtonRelease, 770)
        self.assertFalse(self.history)

    def test_switch_on_cancel_does_not_seek_new_asset(self):
        self.skim()
        def switch(frame):
            if frame is None:
                self.strip.set_source(MediaAsset("b", "", 240, 60))
        self.strip.scrubbed.connect(switch)
        self.click(480)
        self.assertEqual(self.strip._source.id, "b")
        self.assertEqual([i[0] for i in self.history], ["skim", "skim"])

    def test_window_edge_follows_stationary_mouse(self):
        self.strip.set_window(120, 400)
        self.send(QEvent.MouseButtonPress, 265)
        x = self.v.width()-2
        self.send(QEvent.MouseMove, x)
        self.v.scroll.stop()
        until(lambda: bool(self.history))
        old = self.history[-1][1]
        self.v._pan()
        self.assertNotEqual(old, self.v.at(x))
        self.assertEqual(self.v.hover, self.v.at(x))
        until(lambda: len(self.history) > 1)
        self.assertEqual(self.history[-1], ("skim", self.v.at(x)))

    def test_cancel_restores_range(self):
        self.strip.set_selection((120, 700))
        self.send(QEvent.MouseButtonPress, self.v.x(120))
        self.send(QEvent.MouseMove, 400)
        until(lambda: bool(self.history))
        self.assertTrue(self.strip.cancel_scrub())
        self.assertFalse(self.strip.cancel_scrub())
        self.send(QEvent.MouseButtonRelease, 540)
        self.assertEqual(self.history[-1], ("skim", None))
        self.assertEqual(tuple(f.text() for f in self.strip._fields), ("120", "700"))

    def test_unrelated_release_keeps_gesture(self):
        self.send(QEvent.MouseButtonPress, 225)
        self.send(QEvent.MouseButtonRelease, 225, Qt.RightButton)
        self.assertIsNotNone(self.v.gesture)
        self.assertFalse(self.history)

if __name__ == "__main__":
    unittest.main(verbosity=2)
