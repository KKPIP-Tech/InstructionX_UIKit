# -*- coding: utf-8 -*-
"""后台视频交付遵守来源、世代、可见性和单帧容量，旧订阅不能触碰已释放控件。"""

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

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import weakref

from PySide6.QtTest import QSignalSpy
from shiboken6 import isValid
from _media_wait import until
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame, VideoInbox


class Playback(unittest.TestCase):
    def setUp(self):
        self.w = w = VideoViewer(controls=False)
        w.resize(480, 270)
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        self.image = QImage(160, 90, QImage.Format_RGBA8888)
        self.image.fill(Qt.darkCyan)
        self.executor = ThreadPoolExecutor(2)
        self.addCleanup(self.executor.shutdown)
        self.addCleanup(self.dispose)
        w.show()
        until(lambda: w.render_stats()["active"])

    def dispose(self):
        if isValid(self.w):
            self.w.close()
            self.w.deleteLater()
            APP.sendPostedEvents(None, QEvent.DeferredDelete)

    def frame(self, n, source="test", epoch=7):
        return MediaFrame(self.image, source, n, epoch=epoch)

    def drawn(self, n):
        until(lambda: self.w.displayed_frame is not None and self.w.displayed_frame.frame_id == n)

    def test_burst(self):
        w = self.w
        receiver = w.open_inbox("test", 7)
        self.assertIsInstance(receiver, VideoInbox)
        wakes = QSignalSpy(w._relay.wake.ready)
        def publish():
            for n in range(2000):
                if not receiver.push(self.frame(n)):
                    raise AssertionError("有效的同源帧被拒收")
        self.executor.submit(publish).result(timeout=10)
        self.assertEqual(wakes.count(), 1)
        self.assertIsNone(w.displayed_frame)
        self.assertEqual(receiver.stats(), dict(closed=False, accepted=2000, rejected=0, coalesced=1999,
                                                 taken=0, cancelled=0, pending=1))
        self.assertFalse(receiver.push(self.frame(3000, "other")))
        self.assertFalse(receiver.push(self.frame(3001, epoch=6)))
        self.assertFalse(receiver.push(self.frame(3002, epoch=8)))
        with self.assertRaises(TypeError):
            receiver.push(self.image)
        self.drawn(1999)
        self.assertEqual(receiver.stats()["rejected"], 3)
        self.assertEqual(receiver.stats()["taken"], 1)
        self.assertTrue(receiver.push(self.frame(58)))
        self.assertTrue(receiver.push(self.frame(57)))
        self.drawn(57)
        self.assertEqual(wakes.count(), 2)

    def test_hidden_resumes_latest(self):
        w = self.w
        feed = w.open_inbox("test", 7)
        wakes = QSignalSpy(w._relay.wake.ready)
        self.assertTrue(feed.push(self.frame(9)))
        self.drawn(9)
        feed.push(self.frame(10))
        w.hide()
        until(lambda: not w.render_stats()["active"])
        APP.processEvents()
        n = wakes.count()
        for i in range(11, 120):
            self.assertTrue(feed.push(self.frame(i)))
            if not i % 6:
                APP.processEvents()
        self.assertEqual(feed.stats()["pending"], 1)
        self.assertEqual(n, wakes.count())
        self.assertEqual(w.displayed_frame.frame_id, 9)
        w.show()
        self.drawn(119)
        self.assertEqual(feed.stats()["pending"], 0)
        self.assertEqual(feed.stats()["taken"], 2)

    def test_seeks_and_final_receipt(self):
        w = self.w
        old = w.open_inbox("test", 7)
        wakes = QSignalSpy(w._relay.wake.ready)
        old.push(self.frame(20))
        view = weakref.ref(old)
        for n in range(8, 160):
            feed = w.open_inbox("test", n)
            self.assertTrue(feed.push(self.frame(n, epoch=n)))
        self.assertEqual(wakes.count(), 1)
        self.assertEqual(old.stats()["cancelled"], 1)
        old.close()
        self.assertFalse(old.push(self.frame(21)))
        self.assertFalse(w.set_frame(self.frame(399)))
        del old
        self.assertIsNone(view())
        self.drawn(159)
        self.assertTrue(feed.push(self.frame(165, epoch=159)))
        self.assertTrue(w.set_frame(self.frame(270, epoch=159)))
        self.assertTrue(feed.stats()["closed"])
        self.assertFalse(feed.push(self.frame(166, epoch=159)))
        self.drawn(270)
        self.assertEqual(feed.stats()["cancelled"], 1)
        self.assertEqual(w.displayed_frame.epoch, 159)

    def test_clear_offline_and_pair(self):
        w = self.w
        for op in (w.clear, lambda: w.set_state("offline"), lambda: w.set_state("seeking"),
                   lambda: w.set_source("other", 1), lambda: w.set_pair(self.frame(4), self.frame(5))):
            inbox = w.open_inbox("test", 7)
            inbox.push(self.frame(1))
            op()
            self.assertFalse(inbox.push(self.frame(2)))
            self.assertEqual(inbox.stats()["pending"], 0)
        self.drawn(4)
        self.assertEqual(w.tool, "compare")
        again = w.open_inbox("test", 7)
        again.push(self.frame(3))
        self.drawn(3)
        self.assertEqual(w.tool, "pick")
        self.assertFalse(w.set_pair(self.frame(4), self.frame(5), request_id="old"))
        self.assertTrue(again.push(self.frame(12)))
        self.drawn(12)
        again.close()
        self.assertFalse(again.push(self.frame(13)))

    def test_destroy(self):
        feed = self.w.open_inbox("test", 7)
        alive = Event()
        def produce():
            for i in range(100000):
                if not feed.push(self.frame(i)):
                    return True
                alive.set()
            return False
        running = self.executor.submit(produce)
        self.assertTrue(alive.wait(5))
        self.dispose()
        self.assertTrue(running.result(timeout=5))
        self.assertFalse(isValid(self.w))
        stats = feed.stats()
        self.assertTrue(stats["closed"])
        self.assertEqual(stats["pending"], 0)
        self.assertEqual(stats["accepted"], stats["taken"]+stats["coalesced"]+stats["cancelled"])
        self.assertFalse(feed.push(self.frame(3)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
