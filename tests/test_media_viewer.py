# -*- coding: utf-8 -*-
"""视频检视器真实 Qt 事件、画面绑定、主题及手册入口。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations
from InstructionX_UIKit.components import VideoViewer
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)


def wait_for_frame(viewer, index):
    """等待指定画面完成绘制，不能只确认收到了数据。"""
    wait_for_scene(lambda: viewer.displayed_frame is not None and viewer.displayed_frame.frame_id == index,
                   f"检视器完成第 {index} 帧绘制")


class ViewerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        self.viewer = v = VideoViewer(controls=False, backend="raster")
        self.addCleanup(dispose, v)
        passive(v)
        v.resize(960, 600)
        self.hits = []
        self.vp = v.viewport()
        self.center = QPoint(480, 300)
        v.pointer_clicked.connect(self.hits.append)
        self.img = QImage(384, 216, QImage.Format_RGBA8888)
        self.img.fill(QColor("cyan"))
        self.assertTrue(self.send(756))
        v.show()
        wait_for_frame(v, 756)

    def send(self, index, **kwargs):
        return self.viewer.set_frame(self.img, source_size=(3840, 2160), frame_id=index,
                                     pts=index/60, source_id="a", **kwargs)

    def click(self, point=None):
        QTest.mouseClick(self.vp, Qt.LeftButton, Qt.NoModifier, point or self.center)

    def test_m01_bars(self):
        self.assertEqual(self.vp.size().toTuple(), (960, 600))
        for y in (29, 30, 570, 300):
            self.click(QPoint(480, y))
        self.assertEqual([hit.pixel for hit in self.hits], [(1920, 0), (1920, 1080)])
        self.assertEqual(self.viewer.grab().toImage().pixelColor(435, 100), QColor("cyan"))

    def test_m01_3(self):
        QTest.mousePress(self.vp, Qt.LeftButton, Qt.NoModifier, self.center)
        self.assertTrue(self.send(757))
        self.assertEqual(self.viewer.displayed_frame.frame_id, 756)
        wait_for_frame(self.viewer, 757)
        QTest.mouseRelease(self.vp, Qt.LeftButton, Qt.NoModifier, self.center)
        self.assertFalse(self.hits)
        self.click()
        self.assertEqual([h.frame_id for h in self.hits], [757])

    def test_m01_crop_and_reject(self):
        self.viewer.set_source("a", 3)
        self.assertFalse(self.send(756, epoch=2))
        self.assertTrue(self.send(758, epoch=3, crop=(500, 196, 3072, 1728)))
        wait_for_frame(self.viewer, 758)
        self.click()
        self.assertEqual(self.hits[0].pixel, (2036, 1060))
        for state in ("offline", "seeking", "loading"):
            self.viewer.set_state(state)
            self.click()
        self.assertEqual(len(self.hits), 1)

    def test_cancel_drag_and_zoom(self):
        QTest.mousePress(self.vp, Qt.LeftButton, Qt.NoModifier, self.center)
        QTest.mouseMove(self.vp, QPoint(530, 300))
        QTest.mouseRelease(self.vp, Qt.LeftButton, Qt.NoModifier, self.center)
        self.assertFalse(self.hits)
        anchor = (100, 255)
        pixel = self.viewer.map_to_source(anchor).pixel
        events = []
        self.viewer.view_changed.connect(events.append)
        original = self.viewer.view_revision
        self.assertTrue(self.viewer.zoom_at(anchor, 2))
        current = self.viewer.view_revision
        self.assertGreater(current, original)
        wait_for_scene(lambda: (hit := self.viewer.map_to_source(anchor)) is not None
                       and hit.view_revision == current, "缩放后的取点版本生效")
        self.assertEqual(self.viewer.map_to_source(anchor).pixel, pixel)
        self.viewer.set_view(zoom=1)
        self.assertEqual(len(events), 1)

    def test_content_independent(self):
        self.viewer.hide()
        self.assertTrue(self.send(12))
        self.assertTrue(self.send(9))
        self.viewer.show()
        wait_for_frame(self.viewer, 9)
        self.assertEqual(self.viewer.displayed_frame.frame_id, 9)
        self.viewer.set_controls(True)
        set_language("en", root=self.viewer)
        self.assertEqual(self.viewer._mode.current_text(), "Fit")
        set_translations({"media.contain": "Custom"}, root=self.viewer)
        self.assertEqual(self.viewer._mode.current_text(), "Custom")
        self.viewer.clear()
        self.click()
        self.assertFalse(self.hits)

    def test_demo_catalog(self):
        from demo.manual.catalog import groups
        from demo.manual.examples import lessons
        from demo.pages import NAV
        self.assertEqual(groups()["advanced_media"].title, "媒体组件（EXP）")
        page = next(factory for _, _, entries in NAV for key, _, factory in entries
                    if key == "video_viewer")()
        self.addCleanup(dispose, page)
        self.assertTrue(page.findChildren(VideoViewer))
        example = lessons()["video_viewer"].source(runnable=True)
        self.assertNotIn("from demo", example)
        ns = {"__name__": "ui_example"}
        exec(compile(example, "<video_viewer>", "exec"), ns)
        host = ns["video_viewer"]()
        self.addCleanup(dispose, host)
        passive(host)
        host.show()
        wait_for_frame(host.viewer, 756)
        self.assertEqual(host.viewer.displayed_frame.frame_id, 756)
        host.play.click()
        self.assertTrue(host.timer.isActive())
        host.hide()
        self.assertFalse(host.timer.isActive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
