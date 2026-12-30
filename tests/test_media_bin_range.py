# -*- coding: utf-8 -*-
"""素材箱使用当前可见首尾帧，拖动和插入传递同一选段。"""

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


from dataclasses import replace
from unittest.mock import patch
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from InstructionX_UIKit.components import MediaBin
from InstructionX_UIKit.media import MediaAsset
from InstructionX_UIKit.media.assets import read_range
from _media_wait import until


class Source(unittest.TestCase):
    def setUp(self):
        self.bin = b = MediaBin()
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        b.setAttribute(Qt.WA_ShowWithoutActivating)
        b.resize(930, 452)
        self.a = MediaAsset("a", "镜头", 720, 60, groups=("L", "R"))
        self.b = MediaAsset("b", "素材", 80, 25, start=90)
        b.set_assets([self.a, self.b], revision=1)
        b.set_selection(["a"])
        self.view = b.viewport()
        self.sent = []
        b.insert_requested.connect(self.sent.append)
        b.show()
        until(lambda: self.view.hits)

    def edit(self, first, last):
        for field, value in zip(self.bin._fields, (first, last)):
            field.selectAll()
            if value == "":
                QTest.keyClick(field, Qt.Key_Backspace)
            else:
                QTest.keyClicks(field, str(value))

    def fields(self):
        return [f.text() for f in self.bin._fields]

    def drag(self, modifiers=Qt.NoModifier):
        v = self.view
        until(lambda: v.hits)
        pos = v.hits[0][1].center().toPoint()
        with patch("InstructionX_UIKit.components.media_bin.QDrag") as drag:
            QTest.mousePress(v, Qt.LeftButton, modifiers, pos)
            target = QPointF(pos + QPoint(18, 0))
            APP.sendEvent(v, QMouseEvent(QEvent.MouseMove, target, v.mapToGlobal(target),
                                         Qt.NoButton, Qt.LeftButton, modifiers))
            QTest.mouseRelease(v, Qt.LeftButton, modifiers, target.toPoint())
            if not drag.called:
                return None
            drag.return_value.exec.assert_called_once_with(Qt.CopyAction)
            return read_range(drag.return_value.setMimeData.call_args.args[0])

    def test_drag_uses_visible_range_and_audio(self):
        self.edit(120, 299)
        self.assertEqual(self.bin.asset_range("a").start, 0)
        span = self.drag()
        self.assertEqual((span.start, span.end, span.channels), (120, 300, ("L", "R")))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.bin.asset_range("a").start, 120)
        self.bin._buttons["insert"].click()
        self.assertEqual(len(self.sent), 1)
        copy, = self.sent
        self.assertEqual((copy.start, copy.end, copy.channels), (120, 300, ("L", "R")))
        self.assertNotEqual(copy.gesture_id, span.gesture_id)

    def test_summary_previews_handles_without_committing(self):
        self.edit(120, 299)
        s = self.bin._summary.text()
        for value in ("3.000 s", "L + R", "120", "420"):
            self.assertIn(value, s)
        self.assertEqual(self.bin.asset_range("a").end, 720)
        self.assertEqual(self.sent, [])

    def test_invalid_input_never_sends_old_range(self):
        b = self.bin
        b.set_asset_range("a", 7, 39)
        for first, last in (("","77"), (22, 20), (-1, 22), (0, 720), ("xyz", 3)):
            with self.subTest(first=first, last=last):
                self.edit(first, last)
                self.assertIsNone(self.drag())
                self.assertEqual(self.fields(), [str(first), str(last)])
                b._buttons["insert"].click()
                self.assertEqual(self.sent, [])
                self.assertEqual(b.asset_range("a").end, 40)

    def test_keep_draft_on_refresh_and_honor_host_override(self):
        b = self.bin
        self.edit(120, 300)
        b.set_asset_range("b", 91, 93)
        b.set_selection(["a"])
        b._query.setText("镜")
        b.set_assets([replace(self.a, references=2), self.b], revision=2)
        b.set_proxy_state("a", "proxy", online=False, mapped=True, revision=1)
        b._retranslate()
        self.assertEqual(self.fields(), ["120", "300"])
        self.assertEqual(self.drag().revision, 1)
        self.edit(40, 77)
        b.set_asset_range("a", 120, 300)
        self.assertEqual(self.fields(), ["120", "300"])
        b.set_selection(["b"])
        self.assertEqual(self.fields(), ["91", "93"])
        b.set_selection([])
        self.assertEqual(self.fields(), ["", ""])
        b._send()
        self.assertEqual(self.sent, [])

    def test_cannot_drag_deselected_or_offline(self):
        self.assertIsNone(self.drag(Qt.ControlModifier))
        self.assertEqual(self.bin.selection(), ())
        self.bin.set_proxy_state("a", "", online=False, revision=1)
        self.assertIsNone(self.drag())
        self.assertEqual(self.sent, [])

    def test_nonzero_source_pts_and_source_change(self):
        b = self.bin
        b.set_assets([MediaAsset("a", "源", 4, 25, start=90, pts=(0, .1, .8, .9), end_pts=1)], revision=2)
        self.assertEqual(self.fields(), ["90", "93"])
        self.edit(91, 92)
        self.assertIn("0.800 s", b._summary.text())
        b.set_assets([MediaAsset("a", "新源", 4, 60, start=90)], revision=3)
        self.assertEqual(self.fields(), ["90", "93"])



if __name__ == "__main__":
    unittest.main(verbosity=2)
