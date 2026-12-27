# -*- coding: utf-8 -*-
"""执行媒体中英文入门的完整代码并核对手册锚点与入口。"""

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


import re
from contextlib import redirect_stdout
from fractions import Fraction
from io import StringIO
from unittest.mock import patch
from urllib.parse import unquote
from _media_wait import until
from demo.pages.media import CLASSES


ROOT = Path.cwd()
GUIDES = [ROOT/"docs"/name for name in ("MEDIA.md", "MEDIA.en.md")]


def snippets(path):
    return re.findall(r"```python\n(.*?)\n```", path.read_text("utf8"), re.S)


def headings(text):
    for value in re.findall(r"^#{1,6}\s+(.+)$", text, re.M):
        yield re.sub(r"[^\w -]", "", value.lower()).replace(" ", "-")
    yield from re.findall(r'<a (?:name|id)="([^"]+)"', text)


class Guides(unittest.TestCase):
    def execute(self, path, code, *args):
        data = {"__name__": "__main__"}
        with patch.object(sys, "argv", ["example.py", *args]), patch.object(sys, "exit"):
            # 全部示例共用测试 QApplication。栈内已有事件循环，避免嵌套启动。
            code = code.replace("app = QApplication([])", "app = QApplication.instance()")
            code = code.replace("sys.exit(app.exec())", "app.processEvents()")
            exec(compile(code, str(path), "exec"), data)
        for k in ("viewer", "view", "meter"):
            if k in data:
                self.addCleanup(data[k].close)
        return data

    def test_viewer(self):
        for path in GUIDES:
            with self.subTest(path=path):
                example, _, _ = snippets(path)
                v = self.execute(path, example)["viewer"]
                self.assertIsNone(v.displayed_frame)
                v.close()
                v = self.execute(path, example, str(ROOT/"docs/screenshots/media_workbench_dark.png"))["viewer"]
                until(v._ready)
                self.assertEqual(v.displayed_frame.pts, Fraction(756, 60))
                result = StringIO()
                with redirect_stdout(result):
                    QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=v.viewport().rect().center())
                self.assertIn("review 756", result.getvalue())
                v.close()

    def test_timeline(self):
        for path in GUIDES:
            with self.subTest(path=path):
                _, code, _ = snippets(path)
                view = self.execute(path, code)["view"]
                self.assertEqual(view.selected_clip(), "b")
                old = view.sequence()
                with redirect_stdout(StringIO()):
                    view.request_edit("split", "b", frame=360)
                self.assertEqual(view.sequence().revision, old.revision+1)
                self.assertEqual(len(view.sequence().ordered["v"]), 4)
                self.assertEqual(len(old.ordered["v"]), 3)
                view.close()

    def test_meter(self):
        for path in GUIDES:
            with self.subTest(path=path):
                _, _, code = snippets(path)
                data = self.execute(path, code)
                m = data["meter"]
                self.assertTrue(data["publish"](0, 4, (1., .5), (1., .25), (True, False)))
                m.refresh()
                self.assertEqual(m.reading(11).last_clip, 3)
                self.assertIsNone(m.reading(12).last_clip)

    def test_links(self):
        for path in GUIDES:
            text = path.read_text("utf8")
            for name in re.findall(r"\]\(([^)]+)\)", text):
                file, _, anchor = unquote(name).partition("#")
                p = path.parent/file if file else path
                with self.subTest(path=path.name, name=name):
                    self.assertTrue(p.is_file())
                    if anchor:
                        self.assertIn(anchor, set(headings(p.read_text("utf8"))))
            for name in CLASSES.values():
                self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
