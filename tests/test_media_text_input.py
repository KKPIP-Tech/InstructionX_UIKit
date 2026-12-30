# -*- coding: utf-8 -*-
"""宿主的标记快捷键不得打断输入法，正文拆分和删除以字素为界。"""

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

from PySide6.QtGui import QInputMethodEvent, QKeyEvent, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QWidget, QVBoxLayout
from InstructionX_UIKit.components import CaptionEditor, MediaTimeline
from InstructionX_UIKit.media import (
    CaptionCue, CaptionPolicy, MediaClip, MediaSequence, MediaTrack, grapheme_boundaries,
)


class Input(unittest.TestCase):
    def setUp(self):
        self.host = host = QWidget()
        col = QVBoxLayout(host)
        self.addCleanup(host.close)
        self.timeline = t = MediaTimeline(host, overview=False)
        self.editor = e = CaptionEditor(host)
        col.addWidget(t)
        col.addWidget(e)
        t.set_sequence(MediaSequence(60, (MediaTrack("v", story=True),), (MediaClip("a", "v", 0, 900),)))
        self.requests, self.edits = [], []
        t.edit_requested.connect(self.record)
        e.cue_edit_requested.connect(self.edits.append)
        e.set_policy(CaptionPolicy(min_frames=30))
        e.set_cues([CaptionCue("line", "zh", 240, 600, "e\u0301字")], frame_rate=60, revision=1, reset=True)
        e.set_playhead(400)
        host.resize(970, 840)
        host.show()
        APP.processEvents()

    def record(self, request):
        self.requests.append(request)
        self.timeline.set_sequence(request.after, operation_id=request.operation_id)

    def test_m17_3_shortcut_override(self):
        t, e = self.timeline, self.editor
        QTest.keyClick(t.viewport(), Qt.Key_M)
        self.assertFalse(self.requests)
        t._tools._mark.click()
        self.assertEqual(len(t.sequence().markers), 1)
        self.assertFalse(self.host.findChildren(QShortcut))
        # 只有此测试宿主创建键位，组件不接管业务操作。
        shortcut = QShortcut(QKeySequence("M"), self.host)
        shortcut.activated.connect(t.add_marker)
        e._body.setFocus()
        APP.sendEvent(e._body, QInputMethodEvent("ming", []))
        self.assertTrue(e.is_composing())
        press = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_M, Qt.NoModifier, "m")
        press.ignore()
        APP.sendEvent(e._body, press)
        self.assertTrue(press.isAccepted())
        QTest.keyClick(e._body, Qt.Key_M)
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.edits)
        APP.sendEvent(e._body, QInputMethodEvent("", []))

    def test_m22_2_grapheme(self):
        e = self.editor
        txt = e._body
        self.assertEqual(grapheme_boundaries(txt.toPlainText()), (0, 2, 3))
        cursor = txt.textCursor()
        cursor.setPosition(1)
        txt.setTextCursor(cursor)
        self.assertFalse(e._split())
        self.assertFalse(self.edits)
        txt.moveCursor(QTextCursor.End)
        QTest.keyClick(txt, Qt.Key_Backspace)
        self.assertEqual(txt.toPlainText(), "e\u0301")
        self.assertFalse(self.edits)
        self.assertEqual(e.selected().count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
