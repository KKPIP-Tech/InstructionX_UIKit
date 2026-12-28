# -*- coding: utf-8 -*-
"""媒体教程和复制脚本只处理合成画面，导入及重连不读取文件。"""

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


import ast
from unittest.mock import patch
from demo.manual.examples import lessons, media
from InstructionX_UIKit.media import ThumbnailRequest


class SourceTests(unittest.TestCase):
    def build(self, func):
        w = func()
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        return w

    def test_runnable_lessons(self):
        for key in ("media_bin", "video_viewer", "video_scopes", "media_timeline", "filmstrip",
                    "color_inspector", "media_workbench"):
            with self.subTest(page=key):
                src = lessons()[key].source(runnable=True)
                tree = ast.parse(src)
                for term in ("QFileDialog", "sample_data", "QImageReader", "get_data_path", "QMediaPlayer"):
                    self.assertNotIn(term, src)
                for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
                    api = ast.unparse(call.func).split(".")[-1]
                    self.assertNotIn(api, {"loadFromData", "fromData", "read_bytes", "read_photo", "open"})
                    if api in ("QImage", "QPixmap"):
                        self.assertNotEqual(len(call.args), 1, ast.unparse(call))

    def test_viewer_keeps_numbered_preview(self):
        w = self.build(media.video_viewer)
        self.assertFalse(hasattr(w, "open_image"))
        w.step.click()
        self.assertEqual(w.number, 757)
        w.reset()
        self.assertEqual(w.number, 756)

    def test_import_synthesizes_without_keeping_external_names(self):
        w = self.build(media.media_bin)
        p = w.panel
        initial = len(w.assets)
        self.assertIsNone(p.request_import(("portrait.jpg", "image.png", "art.webp"), "镜头"))
        self.assertEqual(len(w.assets), initial)
        with patch("builtins.open", side_effect=AssertionError("不应读取磁盘")), \
                patch("pathlib.Path.open", side_effect=AssertionError("不应打开本地素材")):
            batch = p.request_import(("unavailable.MOV", "example.mp4", "unknown.jpeg"), "分镜")
            p.browse_requested.emit("镜头")
        self.assertEqual(len(batch.paths), 2)
        self.assertEqual(len(w.assets), initial+3)
        self.assertEqual([a.folder for a in w.assets[-3:]], ["分镜", "分镜", "镜头"])
        self.assertTrue(all(a.title.startswith("演示镜头_") for a in w.assets[-3:]))
        self.assertEqual(len(w.assets), len(set(a.id for a in w.assets)))
        key = w.assets[-1].id
        p.remove_requested.emit(key, 0)
        p.browse_requested.emit("镜头")
        self.assertNotEqual(w.assets[-1].id, key)

    def test_relink_changes_generated_frame_but_keeps_range(self):
        w = self.build(media.media_bin)
        p = w.panel
        before = w.assets[1]
        span = p.asset_range(before.id)
        def preview(asset):
            req = ThumbnailRequest.for_asset(asset, 123, (192, 108))
            with patch.object(p, "put_thumbnail") as put:
                w.preview(req)
                return put.call_args.args[1]
        first = preview(before)
        p.relink_requested.emit(before.id)
        after = w.assets[1]
        self.assertEqual(before.id, after.id)
        self.assertEqual(before.revision+1, after.revision)
        updated = p.asset_range(before.id)
        self.assertEqual((updated.start, updated.end), (span.start, span.end))
        self.assertFalse(first.isNull())
        self.assertNotEqual(preview(after), first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
