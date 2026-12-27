# -*- coding: utf-8 -*-
"""调色分析跨越窗口隐藏或销毁时不调用已回收的 Qt 对象。"""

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

from threading import Event
from unittest.mock import patch

from PySide6.QtCore import QThreadPool
from shiboken6 import isValid

from demo.manual.examples import media
from _media_wait import until


class GradeClose(unittest.TestCase):
    def test_close_during_analysis(self):
        started, release = Event(), Event()
        original = media._scope_values

        def suspended(image, key):
            started.set()
            if not release.wait(30):
                raise AssertionError("结果队列阻塞")
            return original(image, key)

        with patch.object(media, "_scope_values", suspended):
            w = media.color_inspector()
            w.setAttribute(Qt.WA_ShowWithoutActivating)
            w.show()
            APP.processEvents()
            q = w.mail.results
            received = []
            w.mail.ready.connect(received.append)
            try:
                self.assertTrue(started.wait(20))
                self.assertTrue(w.busy)
                self.assertTrue(w.mail.timer.isActive())
            finally:
                w.close()
                w.deleteLater()
                APP.sendPostedEvents(None, QEvent.DeferredDelete)
                release.set()
            self.assertFalse(isValid(w.mail))
            self.assertTrue(QThreadPool.globalInstance().waitForDone(20000))
            APP.processEvents()
            self.assertFalse(received)
            self.assertEqual(q.maxsize, 1)
            self.assertEqual(q.get_nowait().key.frame_id, 756)

    def test_hide_and_show(self):
        w = media.color_inspector()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.show()
        APP.processEvents()
        w.hide()
        self.assertFalse(w.mail.timer.isActive())
        self.assertTrue(QThreadPool.globalInstance().waitForDone(20000))
        w.show()
        until(lambda: not w.busy)
        self.assertFalse(w.mail.timer.isActive())
        self.assertFalse(w.busy)
        self.assertEqual(w.scopes.scope_frame().key, w.scope_target())


if __name__ == "__main__":
    unittest.main(verbosity=2)
