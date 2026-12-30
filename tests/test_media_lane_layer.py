# -*- coding: utf-8 -*-
"""时间线图层的失效条件和不改变订阅的播放头。"""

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
from InstructionX_UIKit.components import MediaTimeline
from InstructionX_UIKit.media import MediaClip, MediaTrack, MediaSequence, MediaAsset, plan_edit


class LaneLayer(unittest.TestCase):
    def setUp(self):
        self.t = t = MediaTimeline(controls=False)
        self.addCleanup(t.deleteLater)
        self.addCleanup(t.close)
        rows = tuple(MediaTrack(str(i), story=i == 0) for i in range(11))
        clips = tuple(MediaClip(str(i), "0", 30*i, 30, source_id="film") for i in range(4))
        t.set_sequence(MediaSequence(30, rows, clips+(MediaClip("last", "10", 0, 45),)))
        self.area = t.viewport()
        self.real = APP.platformName() not in ("offscreen", "minimal")
        t.resize(870, 470)
        t.set_magnetic_enabled(True)
        t.show()
        until(lambda: self.stats()["draws"] > 0, 8)

    def stats(self):
        return self.area.render_stats()

    def capture(self):
        if self.real:
            self.assertEqual(self.stats()["backend"], "canvas", self.stats())
            return self.area._canvas.grabFramebuffer().copy()
        return self.area.grab().toImage()

    def compare(self, change, rebuild=True):
        old = self.capture()
        stats = self.stats()
        change()
        until(lambda: self.stats()["draws"] > stats["draws"], 7)
        current = self.capture()
        self.assertFalse(current.isNull())
        self.assertNotEqual(old, current)
        if self.real:
            self.assertGreater(self.stats()["layer_builds"], 0)
            self.assertEqual(self.stats()["layer_builds"] > stats["layer_builds"], rebuild)

    def test_interaction(self):
        t, a = self.t, self.area
        self.compare(lambda: t.set_position(39), False)
        self.compare(lambda: t.select_clip("0"))
        edit = plan_edit(t.sequence(), "nudge", "0", policy=t.edit_policy(), delta=1)

        def preview():
            a.lanes.ghost = edit
            a.redraw()

        self.compare(preview, False)
        self.compare(lambda: t.set_sequence(edit.after))
        self.assertEqual(a.lanes.hits[0][1].id, "1")
        self.compare(lambda: t.set_overview([1, 0]*300))
        self.compare(lambda: t.set_loop((28, 67)))
        self.compare(lambda: t.reveal_clip("last"))
        self.assertTrue(any(c.id == "last" for _, c in a.lanes.hits))
        self.compare(lambda: t.resize(703, 410))
        self.addCleanup(ThemeManager.instance().toggle)
        self.compare(ThemeManager.instance().toggle)

    def test_resubscribe(self):
        t = self.t
        requests, cancelled = [], []
        t.thumbnail_requested.connect(requests.append)
        t.request_cancelled.connect(cancelled.append)
        t.set_sources((MediaAsset("film", "x", 120, 30),))
        until(lambda: len(requests) > 1, 7)
        initial = requests.copy()
        self.compare(lambda: t.set_position(21), False)
        self.assertEqual(requests, initial)
        req = initial[-1]
        frame = QImage(*req.size, QImage.Format_RGBA8888)
        frame.fill(Qt.magenta)
        self.compare(lambda: self.assertTrue(t.put_thumbnail(req, frame)))
        self.assertFalse(t.put_thumbnail(req, frame))
        t.hide()
        until(lambda: cancelled)
        self.assertFalse(t.put_thumbnail(initial[0], frame))
        t.show()
        until(lambda: len(requests) > len(initial), 7)
        self.assertNotIn(requests[-1].request_id, [r.request_id for r in initial])


if __name__ == "__main__":
    unittest.main(verbosity=2)
