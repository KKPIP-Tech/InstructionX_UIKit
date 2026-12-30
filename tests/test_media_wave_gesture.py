# -*- coding: utf-8 -*-
"""波形拖动的有效采样、半开结束边界、宿主撤销及同步换源。"""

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

from fractions import Fraction
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import AudioWaveform


class Drag(unittest.TestCase):
    def setUp(self):
        w = self.wave = AudioWaveform()
        self.view = w.viewport()
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(864, 440)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        self.source("a")
        w.show()
        APP.processEvents()
        self.history = []
        w.scrubbed.connect(lambda *args: self.history.append(("preview", *args)))
        w.scrub_finished.connect(lambda: self.history.append(("end",)))
        w.seek_requested.connect(lambda s: self.history.append(("seek", s)))
        w.range_requested.connect(lambda s: self.history.append(("range", s.start, s.end)))

    def source(self, name):
        self.wave.set_source(name, sample_rate=48000, length=4800, channels=["L"], revision=7)

    def send(self, kind, sample, button=Qt.LeftButton):
        v = self.view
        p = QPointF(v.x(sample), v.field().center().y())
        buttons = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
        which = Qt.NoButton if kind == QEvent.MouseMove else button
        APP.sendEvent(v, QMouseEvent(kind, p, v.mapToGlobal(p), which, buttons, Qt.NoModifier))

    def press(self, sample=1200):
        self.send(QEvent.MouseButtonPress, sample)

    def move(self, sample=2400):
        self.send(QEvent.MouseMove, sample)

    def release(self, sample=3600):
        self.send(QEvent.MouseButtonRelease, sample)

    def test_right_edge_preview_never_uses_exclusive_end(self):
        self.press()
        self.move(4900)
        self.release(4900)
        self.assertEqual(self.history[0], ("preview", 4799, Fraction(4799, 48000), 7))
        self.assertEqual(self.history[-2:], [("end",), ("range", 1200, 4800)])
        self.assertEqual(self.history.count(("end",)), 1)
        self.assertIsNone(self.wave.selection())

    def test_click_seeks_without_entering_preview(self):
        self.press(4800)
        self.release(4800)
        self.assertEqual(self.history, [("seek", 4799)])

    def test_cancel_preserves_confirmed_range(self):
        w = self.wave
        w.set_selection((200, 600))
        self.press()
        self.move()
        self.assertTrue(w.cancel_scrub())
        self.assertFalse(w.cancel_scrub())
        self.release()
        self.assertEqual(self.history[-1], ("end",))
        self.assertEqual(len(self.history), 2)
        self.assertEqual(tuple(f.text() for f in w._fields), ("200", "600"))
        self.assertEqual(w.selection(), (200, 600))

    def test_interruptions_never_apply_draft(self):
        for kind in [QEvent.WindowDeactivate, QEvent.UngrabMouse, QEvent.FocusOut, QEvent.Hide]:
            with self.subTest(event=kind):
                self.history.clear()
                self.press()
                self.move()
                APP.sendEvent(self.view, QEvent(kind))
                self.release()
                self.assertEqual([item[0] for item in self.history], ["preview", "end"])
                self.assertIsNone(self.view.gesture)
                self.assertIsNone(self.view.preview)

    def test_gesture_transfer_during_preview(self):
        self.wave.scrubbed.connect(lambda *_: self.source("b"))
        self.press()
        self.move()
        self.release()
        self.assertEqual([item[0] for item in self.history], ["preview", "end"])
        self.assertIsNone(self.view.gesture)

    def test_source_changed_during_terminal_signal(self):
        self.wave.scrub_finished.connect(lambda: self.source("c"))
        self.press()
        self.move()
        self.release()
        self.assertEqual(self.wave._id, "c")
        self.assertEqual([item[0] for item in self.history], ["preview", "end"])

    def test_secondary_button_cannot_finish_left_drag(self):
        self.press()
        self.move()
        self.send(QEvent.MouseButtonRelease, 2400, Qt.RightButton)
        self.assertIsNotNone(self.view.gesture)
        self.release()
        self.assertEqual(self.history[-1], ("range", 1200, 3600))

    def test_direct_release_without_move(self):
        self.press(3600)
        self.release(1200)
        self.assertEqual(self.history, [("range", 1200, 3600)])

if __name__ == "__main__":
    unittest.main(verbosity=2)
