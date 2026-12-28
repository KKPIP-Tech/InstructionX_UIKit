# -*- coding: utf-8 -*-
"""坐标确认、冻结状态和读屏公告的生命周期。"""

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

from unittest.mock import patch
from PySide6.QtCore import QPointF
from PySide6.QtGui import QAccessible, QMouseEvent
import numpy as np

from InstructionX_UIKit.media._accessibility import _announce
from InstructionX_UIKit.media import MediaFrame, AnalysisKey, SignalRange, ScopeFrame
from InstructionX_UIKit.components import VideoViewer, VideoScopes
from _media_wait import until


def sample(n):
    img = QImage(100, 50, QImage.Format_RGBA8888)
    img.fill(Qt.blue)
    return MediaFrame(img, "cam", n, source_size=(800, 400))


class Cue(unittest.TestCase):
    def show_view(self, factory):
        w = factory()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(478, 418)
        w.show()
        QTest.qWait(64)
        return w

    def test_point_only(self):
        v = self.show_view(VideoViewer)
        v.set_frame(sample(86))
        until(lambda: v.displayed_frame is not None)
        self.assertFalse(v._probe.isVisible())
        area = v.viewport()
        self.assertTrue(area.focusPolicy() & Qt.TabFocus)
        at = area.rect().center()
        p = QPointF(at)
        dx = QPointF(25, 1)
        info = QAccessible.queryAccessibleInterface(area)
        results = []
        v.pointer_clicked.connect(results.append)
        with patch("InstructionX_UIKit.media._viewer._announce") as notify:
            APP.sendEvent(area, QMouseEvent(QEvent.MouseMove, p, area.mapToGlobal(p),
                                             Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            QTest.qWait(36)
            notify.assert_not_called()
            QTest.mouseClick(area, Qt.LeftButton, Qt.NoModifier, at)
            notify.assert_called_once_with(area, area.accessibleDescription())
            self.assertEqual(len(results), 1)
            text = info.text(QAccessible.Description)
            self.assertIn("86", text)
            for n in results[0].pixel:
                self.assertIn(str(n), text)
            APP.sendEvent(area, QMouseEvent(QEvent.MouseMove, p+dx, area.mapToGlobal(p+dx),
                                             Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            QTest.qWait(45)
            APP.sendEvent(area, QEvent(QEvent.Leave))
            self.assertEqual(text, info.text(QAccessible.Description))
            self.assertIn("86", v._foot.text())
            set_language("en", root=v)
            self.assertIn("Frame 86", info.text(QAccessible.Description))
            set_translations({"media.probeDetail": "P {frame} / {x}, {y}"}, root=v)
            self.assertTrue(info.text(QAccessible.Description).startswith("P 86 /"))
            v.set_frame(sample(87))
            until(lambda: v.displayed_frame.frame_id == 87)
            self.assertNotIn("86", info.text(QAccessible.Description))
            self.assertEqual(notify.call_count, 1)
            v.set_state("offline")
            QTest.mouseClick(area, Qt.LeftButton, Qt.NoModifier, at)
            self.assertEqual(len(results), 1)
            self.assertEqual(notify.call_count, 1)
            v.clear()
            self.assertEqual(area.accessibleDescription(), "")

    def test_only_at_hold(self):
        v = self.show_view(VideoScopes)
        span = SignalRange(8, 0, 255, 128, "bt709", "srgb")
        def show(n):
            k = AnalysisKey.for_frame(sample(n), span)
            v.set_target(k)
            return v.set_scope_frame(ScopeFrame.from_planes(k, np.full((40, 80), 128, np.uint8)))
        self.assertTrue(show(107))
        with patch("InstructionX_UIKit.components.media_scopes._announce") as notify:
            set_translations({"media.scopeHeldFrame": "F {id}"}, root=v)
            v._hold.click()
            v.set_hold(True)
            notify.assert_called_once_with(v, "F 107")
            for n in range(108, 119):
                v.set_target(AnalysisKey.for_frame(sample(n), span))
            self.assertIn("107", v._info.accessibleDescription())
            self.assertIn(v._hold.text(), v._info.text())
            set_language("en", root=v)
            v.set_hold(False)
            self.assertTrue(show(121))
            self.assertEqual(notify.call_count, 1)
            v.set_hold(True)
            notify.assert_called_with(v, "F 121")
            self.assertEqual(notify.call_count, 2)

    def test_announcement_gate(self):
        v = self.show_view(VideoViewer)
        with patch("InstructionX_UIKit.media._accessibility.QAccessible") as service:
            service.isActive.return_value = False
            _announce(v, "107")
            service.isActive.return_value = True
            _announce(v, "")
            service.updateAccessibility.assert_not_called()
            _announce(v, "107")
            event = service.updateAccessibility.call_args.args[0]
            self.assertIs(event.object(), v)
            self.assertEqual(event.message(), "107")
            v.hide()
            _announce(v, "108")
            self.assertEqual(service.updateAccessibility.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
