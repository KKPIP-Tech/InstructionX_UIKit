# -*- coding: utf-8 -*-
"""裁切工具只接受当前画面的有效手势和回执。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from _media_wait import until
from dataclasses import replace
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import CropConstraints, MediaFrame, MediaTransform


class CropGesture(unittest.TestCase):
    def setUp(self):
        self.v = v = VideoViewer()
        v.resize(986, 656)
        v.set_tool("crop")
        self.image = QImage(640, 360, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkCyan)
        self.frame = MediaFrame(self.image, "camera", 41, clip_id="cut-4")
        self.base = MediaTransform((80, 40, 480, 280))
        v.set_frame(self.frame)
        self.assertTrue(v.set_transform(self.base, revision=8))
        self.events = []
        v.transform_requested.connect(self.events.append)
        v.show()
        until(v._ready)
        self.area = v.viewport()

    def tearDown(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def move(self):
        v = self.v
        until(v._ready)
        start = QPoint(*map(round, v.map_from_source((205, 133))))
        self.end = start+QPoint(43, 34)
        QTest.mousePress(self.area, Qt.LeftButton, pos=start)
        self.assertIsNotNone(v._crop.drag)
        QTest.mouseMove(self.area, self.end)
        until(lambda: v.transform_draft() != self.base)
        self.assertEqual(v.transform_draft().bounds[2:], (480, 280))

    def release(self):
        QTest.mouseRelease(self.area, Qt.LeftButton, pos=self.end+QPoint(9, 6))

    def check_stopped(self):
        self.release()
        self.assertEqual(self.v.transform_draft(), self.base)
        self.assertIsNone(self.v._crop.drag)
        self.assertFalse(self.v.apply_transform())
        self.assertEqual(self.events, [])

    def test_switch_frame(self):
        self.move()
        self.v.set_frame(replace(self.frame, frame_id=42))
        self.check_stopped()

    def test_programmatic_view(self):
        self.move()
        self.v.set_view(zoom=1.1)
        self.check_stopped()

    def test_state_and_layout(self):
        self.move()
        self.v.set_state("seeking")
        self.release()
        self.assertFalse(self.v.preview_transform(self.base.around(rotate=5)))
        self.assertFalse(self.v.reset_transform())
        self.assertFalse(self.v.apply_transform())
        self.assertEqual(self.v.transform_draft(), self.base)
        self.v.set_state("ready")
        self.move()
        self.v.resize(1040, 666)
        self.check_stopped()

    def test_host_conflict_cancels_only_current_drag(self):
        v = self.v
        previous = self.base.around(rotate=6)
        self.assertTrue(v.preview_transform(previous))
        until(v._ready)
        self.move()
        v.set_constraints(CropConstraints(), busy=True)
        self.release()
        self.assertIsNone(v._crop.drag)
        self.assertFalse(v.apply_transform())
        v.set_constraints(CropConstraints(), busy=False)
        self.assertEqual(v.transform_draft(), previous)
        self.assertTrue(v.apply_transform())
        self.assertEqual(self.events[0].after, previous)

    def test_impossible_empty_and_early_confirmation(self):
        v = self.v
        v.clear()
        v.set_tool("crop")
        self.assertFalse(v.apply_transform())
        self.assertFalse(v.preview_transform(self.base))
        self.assertFalse(v.reset_transform())
        # 允许属性面板预装构图，缺少帧时仍不能生成待提交编辑。
        self.assertTrue(v.set_transform(self.base, revision=9))
        self.assertFalse(v.apply_transform())
        self.assertFalse(v.preview_transform(self.base.around(rotate=22)))
        self.assertFalse(v.reset_transform())
        self.assertFalse(self.events)

    def test_switch_tool_and_submit_after_restore(self):
        v = self.v
        self.move()
        v.set_tool("pick")
        v.set_tool("crop")
        self.check_stopped()
        self.move()
        self.release()
        draft = v.transform_draft()
        self.assertNotEqual(draft, self.base)
        self.assertTrue(v.apply_transform())
        self.assertFalse(v.apply_transform())
        self.assertEqual(self.events[0].after, draft)
        self.assertEqual(self.events[0].context["frame"], self.frame.identity)
        self.assertEqual(len(self.events), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
