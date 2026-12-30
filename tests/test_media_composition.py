# -*- coding: utf-8 -*-
"""普通输入框、视频纹理和直接 Canvas 共同更新。覆盖迟到事件、隐藏及窗口迁移。"""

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


from _media_wait import until
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit
from InstructionX_UIKit.components import VideoViewer, SpatialAudioPanner
from InstructionX_UIKit.media import SoundObject


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.window = window = QWidget()
        self.addCleanup(self.dispose, window)
        box = QVBoxLayout(window)
        self.panner = SpatialAudioPanner(window)
        self.line = QLineEdit(window)
        self.video = VideoViewer(window, controls=False)
        for w in (self.video, self.panner, self.line):
            box.addWidget(w)
        window.resize(720, 688)
        self.frames = []
        self.video.frame_drawn.connect(lambda f: self.frames.append(f.frame_id))
        self.changes = []
        self.panner.viewport().drawn.connect(self.record)
        self.set(0)
        window.show()
        self.wait_for(0)

    def dispose(self, window):
        window.close()
        window.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def record(self):
        self.changes.append(self.panner.objects()[0].version)

    def set(self, n):
        self.line.setText(str(n))
        image = QImage(48, 36, QImage.Format_RGBA8888)
        image.fill(QColor(64+n, 121, 90))
        self.video.set_frame(image, frame_id=n)
        self.panner.set_objects([SoundObject("A", (.01*n, 0, 0), version=n)], n+1)

    def wait_for(self, n):
        until(lambda: self.frames and self.frames[-1] == n and self.changes and self.changes[-1] == n, 6)
        if APP.platformName() not in ("offscreen", "minimal"):
            self.assertEqual(self.video.render_stats()["backend"], "rhi")
            self.assertEqual(self.panner.viewport().render_stats()["backend"], "canvas")

    def test_latest_on_show_resize_and_move(self):
        for n in range(1, 12):
            self.set(n)
        self.wait_for(11)
        self.assertEqual(self.line.text(), "11")
        self.window.hide()
        self.set(12)
        self.window.show()
        self.wait_for(12)
        self.set(13)
        self.window.resize(794, 729)
        self.wait_for(13)
        group = QWidget()
        self.addCleanup(self.dispose, group)
        group.resize(670, 652)
        layout = QVBoxLayout(group)
        self.set(14)
        layout.addWidget(self.video)
        layout.addWidget(self.panner)
        group.show()
        self.video.show()
        self.panner.show()
        self.set(15)
        self.wait_for(15)
        self.set(16)
        self.wait_for(16)
        self.assertEqual(self.changes[-1], 16)

    def test_texture_only_and_coalesced_updates(self):
        for n in range(1, 6):
            self.set(n)
            self.wait_for(n)
        before = len(self.changes)
        self.panner.viewport().redraw()
        self.panner.viewport().redraw()
        until(lambda: len(self.changes) > before)
        self.assertEqual(self.frames.count(5), 1)



if __name__ == "__main__":
    unittest.main(verbosity=2)
