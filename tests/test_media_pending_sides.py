# -*- coding: utf-8 -*-
"""对比源撤下、修改或回填时，精确撤销失效侧的捕获和借帧请求。"""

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
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, VideoTexture


def missing(name, seq):
    return MediaFrame(VideoTexture(144, 80, lambda *_: None), name, seq)


class PendingSides(unittest.TestCase):
    def setUp(self):
        self.v = v = VideoViewer(controls=False)
        v.resize(710, 426)
        self.image = QImage(144, 80, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkCyan)
        self.a, self.b = MediaFrame(self.image, "a", 16), MediaFrame(self.image, "b", 24)
        self.requests, self.drawn = [], []
        v.texture_requested.connect(lambda *args: self.requests.append(args[:2]))
        v.frame_drawn.connect(self.drawn.append)
        v.show()

    def tearDown(self):
        self.v.close()
        self.v.deleteLater()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_no_sides_clears_shown_and_drag(self):
        v = self.v
        v.set_pair(self.a, self.b)
        until(lambda: v.comparison() and v._ready())
        viewport = v.viewport()
        start = QPoint(round(v.comparison().divider), viewport.height() // 2)
        QTest.mousePress(viewport, Qt.LeftButton, pos=start)
        self.assertIsNotNone(v._compare.drag)
        self.assertTrue(v.set_pair(None, None))
        self.assertIsNone(v.displayed_frame)
        self.assertIsNone(v.comparison())
        self.assertIsNone(v._compare.drag)
        self.assertFalse(v.render_stats()["pending"])
        self.assertIsNone(v.map_to_source(start))
        self.assertTrue(v.set_pair(self.a, self.b))
        until(lambda: v.comparison() and v._ready())
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=start+QPoint(47, 0))
        self.assertEqual(v.split(), .5)

    def test_reenter_after_waiting(self):
        v = self.v
        a = missing("a", 25)
        for i, leave in enumerate((lambda: v.set_tool("pick"), lambda: v.set_pair(None, None))):
            self.assertTrue(v.set_pair(a, self.b))
            until(lambda: len(self.requests) == i+1)
            self.assertEqual(self.requests[-1], ("A", a))
            self.assertTrue(leave())
            self.assertFalse(v.render_stats()["unavailable"])
            self.assertFalse(v.supply_texture("A", a, self.image))
        self.assertTrue(v.set_pair(a, self.b))
        until(lambda: len(self.requests) == 3)
        self.assertTrue(v.supply_texture("A", a, self.image))
        until(lambda: v._ready())
        self.assertEqual(v.comparison().pair[0].frame.identity, a.identity)

    def test_only_changed_side_is_requested(self):
        v = self.v
        a, b, c = missing("before", 12), missing("after", 14), missing("after", 15)
        v.set_pair(a, b)
        until(lambda: len(self.requests) >= 2)
        self.assertEqual(self.requests, [("A", a), ("B", b)])
        v.pin_reference()
        v.set_pair(None, c)
        self.assertFalse(v.supply_texture("B", b, self.image))
        until(lambda: len(self.requests) >= 3)
        self.assertEqual(self.requests, [("A", a), ("B", b), ("B", c)])
        self.assertTrue(v.supply_texture("B", c, self.image))
        self.assertEqual(tuple(x[0] for x in v.render_stats()["unavailable"]), ("A",))
        count = v.render_stats()["draws"]
        until(lambda: v.render_stats()["draws"] > count)
        QTest.qWait(20)
        self.assertEqual(len(self.requests), 3)
        self.assertTrue(v.supply_texture("A", a, self.image))
        until(lambda: v._ready() and not v.render_stats()["unavailable"])
        self.assertTrue(v._compare.pinned)

    def test_immediate_reply_and_reentrant_source(self):
        a, b = missing("ref", 23), missing("edit", 24)
        v = self.v
        replies = []
        v.texture_requested.connect(
            lambda side, frame, why: replies.append(v.supply_texture(side, frame, self.image)))
        v.set_pair(a, b)
        until(lambda: v.comparison() and v._ready() and not v.render_stats()["unavailable"])
        self.assertEqual(self.requests, [("A", a), ("B", b)])
        self.assertEqual(replies, [True, True])
        self.assertEqual([c.frame.identity for c in v.comparison().pair], [a.identity, b.identity])

    def test_unsubscribe_single_before_comparing(self):
        a = missing("film", 9)
        v = self.v
        v.set_frame(a)
        until(lambda: self.requests)
        v.set_pair(self.a, self.b)
        self.assertFalse(v.render_stats()["unavailable"])
        self.assertFalse(v.supply_texture("A", a, self.image))
        until(lambda: v.comparison())
        v.set_tool("pick")
        until(lambda: len(self.requests) == 2)
        self.assertTrue(v.supply_texture("A", a, self.image))
        until(lambda: v._ready())
        self.assertEqual(v.displayed_frame.identity, a.identity)



if __name__ == "__main__":
    unittest.main(verbosity=2)
