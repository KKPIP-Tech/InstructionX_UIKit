# -*- coding: utf-8 -*-
"""验证缩略图管线在同步回调、换源与乱序回填时保持正确的订阅身份。"""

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
from fractions import Fraction

from InstructionX_UIKit.media.assets import MediaAsset, ThumbnailRequest, Thumbnails


class Subscriptions(unittest.TestCase):
    def setUp(self):
        self.images = Thumbnails(APP)
        self.addCleanup(self.images.deleteLater)
        self.addCleanup(self.images.timer.stop)
        self.out, self.cancelled, self.ready = [], [], []
        self.images.requested.connect(self.out.append)
        self.images.cancelled.connect(self.cancelled.append)
        self.images.ready.connect(lambda: self.ready.append(True))
        src = MediaAsset("a", "素材", 8, 24)
        self.cmd = tuple(ThumbnailRequest.for_asset(src, frame, (22, 16)) for frame in range(5))
        self.picture = QImage(22, 16, QImage.Format_RGBA8888)
        self.picture.fill(Qt.red)

    def send(self, *wanted):
        self.images.update(wanted)
        self.images.timer.stop()
        self.images._dispatch()

    def test_cancel_and_clear_in_callback(self):
        self.send(*self.cmd)
        def on_cancelled(cmd):
            if cmd == self.out[0]:
                self.images.clear(reset=True)
        self.images.cancelled.connect(on_cancelled)
        self.send()
        self.assertCountEqual(self.out, self.cancelled)
        self.assertFalse(self.images.pending)
        self.assertFalse(self.images.wanted)
        self.assertTrue(all(not self.images.put(cmd, self.picture) for cmd in self.out))

    def test_subscription_replaced_before_next_emission(self):
        replacement = replace(self.cmd[1], priority=7)
        def on_requested(cmd):
            if cmd.key == self.cmd[0].key:
                self.images.update([replacement])
        self.images.requested.connect(on_requested)
        self.send(*self.cmd)
        self.images._dispatch()
        self.assertEqual([r.frame for r in self.out], [0, 1])
        self.assertEqual(self.out[-1].priority, 7)
        self.assertEqual(self.cancelled, self.out[:1])

    def test_old_cache_gone_before_source_reset_notice(self):
        self.send(*self.cmd)
        self.assertTrue(self.images.put(self.out[0], self.picture))
        self.assertTrue(self.images.put(self.out[1], None))
        history = []
        def on_cancelled(cmd):
            history.append((self.images.bytes, len(self.images.failed)))
            if len(history) == 1:
                self.send(self.cmd[4])
                self.images.put(self.out[-1], self.picture)
        self.images.cancelled.connect(on_cancelled)
        self.images.clear(reset=True)
        self.assertEqual(history[0], (0, 0))
        self.assertIsNotNone(self.images.get(self.cmd[4]))
        self.assertEqual(self.images.bytes, self.picture.sizeInBytes())
        self.assertIsNone(self.images.get(self.cmd[0]))
        self.assertFalse(self.images.put(self.out[4], self.picture))

    def test_malformed_delivery_does_not_consume_pending(self):
        self.send(self.cmd[0])
        request = self.out[0]
        self.assertFalse(self.images.put(None, self.picture))
        self.assertFalse(self.images.put(request, self.picture.scaled(16, 16)))
        self.assertFalse(self.images.put(request, QImage()))
        for bad in (True, "无效", float("nan"), float("inf"), "1/0"):
            with self.subTest(value=bad):
                self.assertFalse(self.images.put(request, self.picture, actual_pts=bad))
                self.assertEqual(self.images.pending.get(request.key), request)
                self.assertFalse(self.ready)
        self.assertTrue(self.images.put(request, self.picture, actual_pts="7/24"))
        self.assertEqual(self.images.cache[request.key][1], Fraction(7, 24))
        self.assertEqual(len(self.ready), 1)

    def test_synchronous_retry_is_not_recursive(self):
        entered, nesting = [], []
        def on_requested(cmd):
            entered.append(cmd)
            nesting.append(len(entered))
            if len(self.out) == 1:
                self.images.put(cmd, None)
                self.images.retry(cmd.key)
            else:
                self.images.put(cmd, self.picture)
            entered.pop()
        self.images.requested.connect(on_requested)
        self.send(self.cmd[0])
        self.images._dispatch()
        self.assertEqual(nesting, [1, 1])
        self.assertNotEqual(self.out[0].request_id, self.out[1].request_id)
        self.assertFalse(self.images.put(self.out[0], None))
        self.assertIsNotNone(self.images.get(self.cmd[0]))

    def test_fulfil_visible_once_and_reuse(self):
        self.images.requested.connect(lambda r: self.images.put(r, self.picture))
        self.send(self.cmd[0], self.cmd[0], self.cmd[2])
        self.send(self.cmd[2])
        self.send(self.cmd[0])
        self.assertEqual(len(self.out), 2)
        self.assertEqual(len(self.ready), 2)
        self.assertFalse(self.cancelled)
        self.assertFalse(self.images.pending)
        self.assertEqual(self.images.bytes, 2*self.picture.sizeInBytes())

if __name__ == "__main__":
    unittest.main(verbosity=2)
