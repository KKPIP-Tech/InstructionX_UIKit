# -*- coding: utf-8 -*-
"""素材库身份、原声组、代理、导入回执和插入目标。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from _media_wait import until
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit import ThemeManager, set_language, set_translations

APP = QApplication.instance() or QApplication([])
ThemeManager.instance().apply(APP)

from dataclasses import replace
from InstructionX_UIKit.components import MediaBin, MediaTimeline
from InstructionX_UIKit.media import MediaAsset, MediaClip, MediaSequence, MediaTrack, plan_edit


class BinTests(unittest.TestCase):
    def setUp(self):
        w = self.bin = MediaBin()
        self.a = a = MediaAsset("a", "片段", 720, 60, groups=("采访", "环境"))
        self.reqs = []
        w.thumbnail_requested.connect(self.reqs.append)
        w.set_assets((a,), revision=1)
        w.set_selection(("a",))
        w.resize(820, 452)
        w.show()
        until(lambda: bool(self.reqs))
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)

    def test_range_and_instances(self):
        w = self.bin
        w.set_asset_range("a", 120, 299)
        reqs = []
        w.insert_requested.connect(reqs.append)
        w._buttons["insert"].click()
        r = reqs[0]
        self.assertEqual((r.start, r.end, r.channels), (120, 300, self.a.groups))
        self.assertEqual(self.a.at(r.end)-self.a.at(r.start), 3)
        s = MediaSequence(60, (MediaTrack("v", story=True),))
        for k in ("one", "two"):
            item = MediaClip(k, "v", s.visible_end, r.end-r.start, source_id=r.source_id, source_in=r.start)
            s = plan_edit(s, "insert", value=item).after
        s = plan_edit(s, "trim_out", "two", delta=-30).after
        self.assertEqual([c.duration for c in s.clips], [180, 150])
        self.assertEqual(s.clips[0].source_id, s.clips[1].source_id)
        self.assertEqual(w.asset_range("a").end, 300)
        self.assertEqual(self.a.length, 720)

    def test_reuse_and_proxy(self):
        w = self.bin
        old = self.reqs[0]
        w.set_assets((replace(self.a, id="b"),), revision=2)
        self.assertEqual(w.selection(), ())
        img = QImage(*old.size, QImage.Format_RGBA8888)
        img.fill(Qt.green)
        self.assertFalse(w.put_thumbnail(old, img))
        self.assertTrue(w.set_proxy_state("b", "small", online=False, mapped=False, revision=1))
        self.assertFalse(w.set_asset_range("b", 0, 19))
        self.assertTrue(w.set_proxy_state("b", "small", mapped=True, revision=2))
        self.assertTrue(w.set_asset_range("b", 0, 19))
        self.assertFalse(w.set_assets((self.a,), revision=0))
        self.assertEqual(w.asset_range("b").end, 20)

    def test_relink(self):
        w = self.bin
        w.set_asset_range("a", 120, 299)
        b = replace(self.a, groups=("采访",), revision=2)
        self.assertEqual(w.check_relink("a", b), (("group", "环境"),))
        self.assertEqual(w.asset_range("a").channels, self.a.groups)
        w.set_assets((replace(self.a, revision=3, title="改名"),), revision=4)
        self.assertEqual(w.selection(), ("a",))
        self.assertEqual(w.asset_range("a").start, 120)

    def test_batch(self):
        w = self.bin
        w.set_import_filter(lambda p: p.endswith(".wav"))
        batch = w.request_import(("a.wav", "b.wav", "c.invalid"), "sound")
        self.assertEqual(batch.paths, ("a.wav", "b.wav"))
        w.report_import(batch.batch_id, {"a.wav": ""})
        w.report_import(batch.batch_id, {"b.wav": "拒绝"})
        again = w.retry_failed()
        self.assertEqual(again.paths, ("b.wav",))
        self.assertFalse(w.report_import(batch.batch_id, {"b.wav": ""}))
        self.assertTrue(w.report_import(again.batch_id, {"b.wav": ""}))
        self.assertIsNone(w.retry_failed())

    def test_locked_and_type(self):
        t = MediaTimeline()
        self.addCleanup(t.deleteLater)
        t.set_sequence(MediaSequence(60, (MediaTrack("v", locked=True), MediaTrack("alt"))))
        r = self.bin.asset_range("a")
        self.assertIsNone(t.drop_target(r, 0, "v"))
        self.assertEqual(t.drop_target(r, 0, "alt").revision, 0)
        t.set_drop_filter(lambda cmd: False)
        self.assertIsNone(t.drop_target(r, 0, "alt"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
