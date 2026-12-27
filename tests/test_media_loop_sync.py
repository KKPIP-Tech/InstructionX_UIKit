# -*- coding: utf-8 -*-
"""主时钟、字幕与检视器共享左闭右开的循环边界。"""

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

from demo.media_workbench import MediaWorkbench
from _media_wait import until


class Sync(unittest.TestCase):
    def setUp(self):
        self.v = v = MediaWorkbench()
        self.addCleanup(v.close)
        v.resize(1340, 810)
        v.show()
        until(lambda: v.video.displayed_frame is not None, 10)
        v.tools.setCurrentIndex(0)

    def position(self, frame):
        v = self.v
        until(lambda: v.video.displayed_frame and v.video.displayed_frame.frame_id == frame, 10)
        self.assertEqual(v.project.state.frame, frame)
        for control in (v.transport, v.timeline, v.caption_clock):
            self.assertEqual(control.position(), frame)

    def test_m15_4_loop(self):
        v = self.v
        v.timeline.request_seek(179)
        v.timeline.request_loop((120, 180))
        self.position(179)
        for bar in (v.transport, v.caption_clock):
            self.assertEqual(bar.loop_span(), (120, 180))
            self.assertEqual(bar.mode(), "section")
        drawn = []
        v.video.frame_drawn.connect(lambda frame: drawn.append(frame.frame_id))
        v.transport.request("step", 1)
        self.position(120)
        v.transport.request("step", -1)
        self.position(179)
        with patch("demo.media_workbench.perf_counter", return_value=0) as clock:
            v.transport.request("play")
            self.assertTrue(v.transport.is_playing())
            clock.return_value = .017
            v.tick()
            self.position(120)
            clock.return_value = 3.017
            v.tick()
            self.position(120)
            v.clear_loop.click()
            self.assertIsNone(v.timeline.loop_span())
            self.assertIsNone(v.caption_clock.loop_span())
            clock.return_value = 3.034
            v.tick()
            v.pause()
            self.position(121)
        self.assertNotIn(180, drawn)
        self.assertEqual(v.project.past, [])

    def test_m13_4_at_end(self):
        v = self.v
        state = v.project.state
        # 将同一个工程的合法播放域扩至二十秒，在末尾补齐镜头。
        seq = state.sequence
        last = seq.clip_map["C4"]
        added = replace(last, id="C5", start=960, source_in=0, duration=240, audio=())
        seq = replace(seq, clips=seq.clips+(added,), revision=seq.revision+1)
        v.project.state = replace(state, sequence=seq, frame=1199)
        v.refresh()
        v.timeline.request_loop((720, 1200))
        self.position(1199)
        with patch("demo.media_workbench.perf_counter", return_value=0) as clock:
            v.transport.request("play")
            self.position(1199)
            clock.return_value = .017
            v.tick()
            v.pause()
            self.position(720)
        v.timeline.request_seek(500)
        v.transport.request("play")
        v.pause()
        self.position(720)
        self.assertEqual(v.timeline.loop_span(), (720, 1200))


if __name__ == "__main__":
    unittest.main(verbosity=2)
