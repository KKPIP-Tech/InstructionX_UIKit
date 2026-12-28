# -*- coding: utf-8 -*-
"""验证分箱拖入的目标反馈、只复制、路径去重及编辑状态。"""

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

from PySide6.QtCore import QMimeData, QUrl, QPointF
from PySide6.QtGui import QDropEvent, QDragEnterEvent, QDragMoveEvent, QDragLeaveEvent
from InstructionX_UIKit.components import MediaBin
from InstructionX_UIKit.media import MediaAsset


class Files(unittest.TestCase):
    def setUp(self):
        b = self.bin = MediaBin()
        self.addCleanup(b.deleteLater)
        self.addCleanup(b.close)
        b.setAttribute(Qt.WA_ShowWithoutActivating)
        b.resize(879, 492)
        self.items = [MediaAsset("a", "片段", 600, 60, folder="第一组")]
        b.set_assets(self.items, revision=1, folders=("第一组", "第二组"))
        b.set_selection(("a",))
        b.show()
        APP.processEvents()
        self.root = b._tree.topLevelItem(0)
        self.tree = b._tree
        self.paths = [str(Path.cwd() / ("test." + ext)) for ext in ("png", "txt", "png")]
        self.mime = QMimeData()
        self.mime.setUrls([QUrl.fromLocalFile(p) for p in self.paths])
        self.calls, self.batches = [], []
        b.set_import_filter(lambda p: self.calls.append(p) is None and p.endswith(".png"))
        b.import_requested.connect(self.batches.append)
        self.before = b._summary.text()

    def point(self, item):
        vp = self.tree.viewport()
        point = self.tree.visualItemRect(item).center()
        self.assertTrue(vp.rect().contains(point))
        return vp.mapTo(self.bin, point)

    def send(self, event_type, item, actions=Qt.CopyAction, data=None):
        e = event_type(QPointF(self.point(item)), actions, data or self.mime, Qt.LeftButton, Qt.NoModifier)
        handler = {QDragEnterEvent: self.bin.dragEnterEvent, QDragMoveEvent: self.bin.dragMoveEvent,
                   QDropEvent: self.bin.dropEvent}[event_type]
        handler(e)
        return e

    def leave(self):
        self.bin.dragLeaveEvent(QDragLeaveEvent())

    def test_hover_and_move_without_navigation(self):
        b, t = self.bin, self.tree
        before = t.viewport().grab().toImage()
        self.assertTrue(self.send(QDragEnterEvent, self.root.child(0)).isAccepted())
        self.assertIn("第一组", b._summary.text())
        self.assertNotEqual(t.viewport().grab().toImage(), before)
        self.assertTrue(self.send(QDragMoveEvent, self.root.child(1)).isAccepted())
        self.assertIn("第二组", b._summary.text())
        self.assertNotIn("第一组", b._summary.text())
        self.assertIs(t.currentItem(), self.root)
        self.assertEqual(b.selection(), ("a",))
        self.assertFalse(self.batches)
        self.leave()
        self.assertEqual(b._summary.text(), self.before)
        self.assertEqual(t.viewport().grab().toImage(), before)

    def test_preserve_draft_on_leave_and_drop(self):
        b = self.bin
        b._fields[0].setText("75")
        b._fields[1].setText("139")
        self.send(QDragEnterEvent, self.root.child(0))
        self.leave()
        self.assertEqual([f.text() for f in b._fields], ["75", "139"])
        self.send(QDragEnterEvent, self.root.child(0))
        self.send(QDropEvent, self.root.child(1))
        self.assertEqual([f.text() for f in b._fields], ["75", "139"])
        self.assertTrue(all(not f.acceptDrops() for f in [b._query, *b._fields]))

    def test_one_validation_per_path_and_copy_only(self):
        e = self.send(QDropEvent, self.root.child(1), Qt.CopyAction | Qt.MoveAction)
        self.assertTrue(e.isAccepted())
        self.assertEqual(e.dropAction(), Qt.CopyAction)
        self.assertEqual(self.batches[0].folder, "第二组")
        self.assertEqual(self.batches[0].paths, (self.mime.urls()[0].toLocalFile(),))
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(self.send(QDropEvent, self.root, Qt.MoveAction).isAccepted())
        self.assertEqual(len(self.batches), 1)
        self.assertEqual(self.bin._folder, "")

    def test_no_stale_summary_on_rejection(self):
        data = QMimeData()
        data.setUrls([QUrl("https://example.invalid/test.png"), self.mime.urls()[1]])
        self.assertFalse(self.send(QDragEnterEvent, self.root, data=data).isAccepted())
        self.assertEqual(self.bin._summary.text(), self.before)
        self.assertFalse(self.batches)
        self.assertEqual(self.calls, [self.mime.urls()[1].toLocalFile()])

    def test_completion_during_drag_survives_leave(self):
        b = self.bin
        batch = b.request_import(self.paths)
        self.send(QDragEnterEvent, self.root.child(1))
        self.assertTrue(b.report_import(batch.batch_id, {batch.paths[0]: ""}))
        self.assertIn("第二组", b._summary.text())
        self.leave()
        self.assertIn("1 / 1", b._summary.text())
        self.assertNotIn("第二组", b._summary.text())

    def test_rebuild_hide_and_compact_clear_target(self):
        b = self.bin
        self.send(QDragEnterEvent, self.root.child(1))
        b.set_assets(self.items, revision=2, folders=("第三组",))
        self.leave()
        self.assertNotIn("第二组", b._summary.text())
        self.root = self.tree.topLevelItem(0)
        APP.processEvents()
        self.send(QDragEnterEvent, self.root.child(0))
        b.hide()
        self.assertNotIn("第三组", b._summary.text())
        b.show()
        APP.processEvents()
        self.send(QDragEnterEvent, self.root.child(0))
        b.set_compact(True)
        self.assertFalse(b.acceptDrops())
        self.assertNotIn("第三组", b._summary.text())
        self.assertFalse(self.batches)

    def test_qt_event_sequence_from_named_folder_to_shelf(self):
        b = self.bin
        self.tree.setCurrentItem(self.root.child(0))
        APP.processEvents()
        p = QPointF(self.point(self.root.child(1)))
        shelf = QPointF(b.viewport().mapTo(b, b.viewport().rect().center()))
        for kind, pos in ((QDragEnterEvent, p), (QDragMoveEvent, shelf), (QDropEvent, shelf)):
            event = kind(pos, Qt.CopyAction, self.mime, Qt.LeftButton, Qt.NoModifier)
            APP.sendEvent(b, event)
            self.assertTrue(event.isAccepted())
        self.assertEqual([batch.folder for batch in self.batches], ["第一组"])
        self.assertEqual(self.tree.currentItem().text(0), "第一组")

    def test_restore_synchronous_batch_receipts(self):
        b = self.bin
        b.import_requested.connect(lambda req: b.report_import(req.batch_id, {req.paths[0]: "读取失败"}))
        self.send(QDragEnterEvent, self.root.child(0))
        self.send(QDropEvent, self.root.child(0))
        self.assertIn("1 / 1", b._summary.text())
        self.assertIsNotNone(b.retry_failed())
        self.assertEqual([x.folder for x in self.batches], ["第一组", "第一组"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
