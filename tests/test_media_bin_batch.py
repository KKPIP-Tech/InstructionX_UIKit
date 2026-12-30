# -*- coding: utf-8 -*-
"""素材箱空态、异步批量扫描、回执和失败重试。"""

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


from InstructionX_UIKit.components import MediaBin
from InstructionX_UIKit.media import MediaAsset
from InstructionX_UIKit.i18n import tr
from _media_wait import until


class Imports(unittest.TestCase):
    def setUp(self):
        self.b = b = MediaBin()
        self.v = b.viewport()
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        self.batches = []
        self.previews = []
        b.import_requested.connect(self.batches.append)
        b.thumbnail_requested.connect(lambda req: self.previews.append(req.source_id))
        b.setAttribute(Qt.WA_ShowWithoutActivating)
        b.resize(950, 500)
        self.clip = MediaAsset("a", "海岸", 120, 30, folder="甲")
        b.set_assets((self.clip,), folders=("甲", "乙"), revision=1)
        b.set_selection(["a"])
        b.show()
        until(lambda: self.v.hits)

    def folder(self, row):
        tree = self.b._tree
        root = tree.topLevelItem(0)
        tree.setCurrentItem(root if row is None else root.child(row))

    def test_empty_folder_and_no_matches(self):
        b = self.b
        destination = []
        b.browse_requested.connect(destination.append)
        self.folder(1)
        self.assertIn("乙", b._empty_message())
        self.assertIn("乙", self.v.accessibleDescription())
        self.assertTrue(b._clear_filter.isHidden())
        b._browse.click()
        self.assertEqual(destination, ["乙"])
        self.folder(0)
        b._query.setText("未知")
        b._filter.set_current(2, animate=False)
        until(lambda: b._clear_filter.isVisible())
        self.assertEqual(b._empty_message(), tr(b, "media.nothingFound"))
        b._clear_filter.click()
        self.assertEqual((b._query.text(), b._filter.current(), b._folder), ("", 0, "甲"))
        self.assertEqual(b._shown, ("a",))
        self.assertEqual(b.selection(), ("a",))
        self.assertTrue(b._clear_filter.isHidden())
        b._filter.set_current(2, animate=False)
        b._clear_filter.click()
        self.assertEqual(b._shown, ("a",))

    def test_placeholders_are_not_sources(self):
        b = self.b
        self.folder(1)
        batch = b.request_import([f"目录/视频{i}.mov" for i in range(64)])
        self.assertEqual(b._pending_count(), 64)
        until(lambda: self.v.maximum > 0)
        self.assertFalse(self.v.hits)
        self.assertNotIn("目录", b._summary.text())
        self.assertIn("0 / 64", b._summary.text())
        self.assertTrue(set(self.previews).issubset({"a"}))
        self.folder(0)
        self.assertEqual(b._pending_count(), 0)
        self.folder(None)
        self.assertEqual(b._pending_count(), 64)
        b._query.setText("视频")
        self.assertEqual(b._pending_count(), 0)
        b._clear_filter.click()
        b.report_import(batch.batch_id, dict.fromkeys(batch.paths, ""))
        until(lambda: self.v.maximum == 0 and self.v.hits)
        self.assertEqual(b._pending_count(), 0)

    def test_partial_errors_must_not_drop_pending_paths(self):
        b = self.b
        batch = b.request_import(["a", "b", "c", "a"])
        b.report_import(batch.batch_id, {"a": "暂不可用", "unknown": "跳过"})
        self.assertEqual((b._failed, b._pending_count()), (1, 2))
        self.assertIsNone(b.retry_failed())
        self.assertEqual(self.batches, [batch])
        b.report_import(batch.batch_id, {"a": "", "b": "失败"})
        b.report_import(batch.batch_id, {"b": "仍然失败"})
        self.assertEqual((b._failed, b._pending_count()), (1, 1))
        self.assertIn("2 / 3", b._summary.text())
        b.report_import(batch.batch_id, {"c": ""})
        retry = b.retry_failed()
        self.assertEqual(retry.paths, ("b",))
        self.assertFalse(b.report_import(batch.batch_id, {"b": ""}))
        self.assertEqual((b._failed, b._pending_count()), (0, 1))
        self.assertTrue(b.report_import(retry.batch_id, {"b": ""}))
        self.assertEqual(b._pending_count(), 0)



if __name__ == "__main__":
    unittest.main(verbosity=2)
