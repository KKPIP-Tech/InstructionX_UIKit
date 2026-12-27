# -*- coding: utf-8 -*-
"""胶片掠览退出、失败格重试、波形显示与源切换。"""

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
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import Filmstrip
from InstructionX_UIKit.media import MediaAsset
from _media_wait import until


class FilmUI(unittest.TestCase):
    def setUp(self):
        self.strip = s = Filmstrip()
        self.addCleanup(s.close)
        self.req, self.skim = [], []
        s.thumbnail_requested.connect(self.req.append)
        s.scrubbed.connect(self.skim.append)
        s.resize(832, 400)
        s.set_source(MediaAsset("a", "", 960, 60, groups=("A",)))
        s.set_selection((180, 720))
        s.show()
        self.vp = s.viewport()
        until(lambda: len(self.req) >= 2)

    def move(self, x, buttons=Qt.NoButton):
        local = QPointF(x, 80)
        APP.sendEvent(self.vp, QMouseEvent(QEvent.MouseMove, local, self.vp.mapToGlobal(local),
                                          Qt.NoButton, buttons, Qt.NoModifier))

    def test_waveform_toggle(self):
        s = self.strip
        height = self.vp.height()
        s.set_waveform_visible(False)
        self.assertFalse(s.waveform_visible())
        self.assertEqual(self.vp.height(), height-56)
        sent = []
        s.insert_requested.connect(sent.append)
        s._insert.click()
        self.assertEqual((sent[0].start, sent[0].end, sent[0].channels), (180, 720, ("A",)))
        s.set_waveform_visible(True)
        self.assertEqual(self.vp.height(), height)
        s.set_source(MediaAsset("b", "", 400, 60))
        self.assertEqual(self.vp.height(), height-56)
        self.assertFalse(s._show_wave.isEnabled())

    def test_retry_one(self):
        s = self.strip
        a, b = self.req[:2]
        self.assertTrue(s.put_thumbnail(a, None))
        self.assertTrue(s.put_thumbnail(b, None))
        until(lambda: len(self.vp._failed) == 2)
        self.req.clear()
        point = self.vp._failed[0][0].center().toPoint()
        QTest.mouseClick(self.vp, Qt.RightButton, pos=point)
        self.assertEqual([r.key for r in self.req], [a.key])
        self.assertNotEqual(self.req[0].request_id, a.request_id)
        self.assertFalse(s.put_thumbnail(a, None))
        self.assertTrue(s.retry_thumbnail(b))
        self.assertFalse(s.retry_thumbnail(b))
        self.assertEqual([r.key for r in self.req], [a.key, b.key])

    def test_hide_focus_and_change(self):
        self.move(160)
        until(lambda: bool(self.skim))
        self.strip.hide()
        self.assertIsNone(self.skim[-1])
        self.strip.show()
        self.move(390)
        until(lambda: self.skim[-1] is not None)
        self.strip.set_source(MediaAsset("b", "", 400, 60))
        self.assertIsNone(self.skim[-1])
        self.move(380)
        until(lambda: self.skim[-1] is not None)
        APP.sendEvent(self.vp, QEvent(QEvent.WindowDeactivate))
        self.assertIsNone(self.skim[-1])

    def test_last_selected_frame(self):
        v = self.vp
        QTest.mousePress(v, Qt.LeftButton, pos=QPoint(round(v.x(180)), 75))
        self.move(v.x(850), Qt.LeftButton)
        until(lambda: bool(self.skim))
        self.assertEqual(self.skim[-1], 719)
        APP.sendEvent(v, QEvent(QEvent.FocusOut))
        self.assertEqual(self.strip.selection(), (180, 720))
        self.assertIsNone(v.preview)


if __name__ == "__main__":
    unittest.main(verbosity=2)
