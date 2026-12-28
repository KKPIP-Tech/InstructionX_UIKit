# -*- coding: utf-8 -*-
"""头像和图片占位均用程序绘图，检查 Demo 没有自动打开照片的入口。"""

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
from PySide6.QtGui import QPixmap
from demo.pages import display


class Pictures(unittest.TestCase):
    def test_example_pixels_never_use_a_file(self):
        images = []
        def check(setter):
            def accept(widget, source):
                self.assertIsInstance(source, QPixmap)
                images.append((type(widget), source.isNull()))
                return setter(widget, source)
            return accept

        with patch.object(display.ImageView, "set_source", check(display.ImageView.set_source)), \
                patch.object(display.Avatar, "set_image", check(display.Avatar.set_image)):
            for build in (display.create_image_view_page, display.create_avatar_page):
                page = build()
                self.addCleanup(page.deleteLater)
                self.addCleanup(page.close)
                if build == display.create_image_view_page:
                    self.assertEqual(sorted(i.is_failed() for i in page.findChildren(display.ImageView)),
                                     [False, True])
        self.assertIn((display.ImageView, False), images)
        self.assertIn((display.ImageView, True), images)
        self.assertIn((display.Avatar, False), images)

    def test_no_external_sample_loader(self):
        for path in Path("demo").rglob("*.py"):
            with self.subTest(path=path):
                tree = ast.parse(path.read_text("utf-8-sig"))
                for item in ast.walk(tree):
                    if isinstance(item, (ast.Import, ast.ImportFrom)):
                        imports = [node.name for node in item.names] + [getattr(item, "module", "") or ""]
                        for name in imports:
                            self.assertNotIn(name, ("sample_data", "skimage.data", "get_sample_data", "get_data_path"))
                    if not isinstance(item, ast.Call):
                        continue
                    api = ast.unparse(item.func).split(".")[-1]
                    self.assertNotIn(api, {"get_sample_data", "get_data_path", "imread", "QCamera"})
                    if api in ("QPixmap", "QImage", "ImageView", "set_source", "set_image") and len(item.args) == 1:
                        value = item.args[0]
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            self.assertNotIn(Path(value.value).suffix.lower(),
                                             {".jpg", ".png", ".jpeg", ".bmp", ".webp", ".avif", ".heic", ".gif"})
                    if api in ("QPixmap", "QImage") and len(item.args) == 1 and not item.keywords:
                        self.assertEqual((path.as_posix(), api, ast.unparse(item.args[0])),
                                         ("demo/brand.py", "QPixmap", "_LOGO"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
