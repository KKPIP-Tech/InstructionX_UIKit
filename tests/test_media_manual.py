# -*- coding: utf-8 -*-
"""媒体手册编号检索、公开导入、逐页跳转、复制脚本与独立示例生命周期。"""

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

from unittest.mock import patch
from shiboken6 import isValid
from InstructionX_UIKit import components, media
from demo.main_window import MainWindow
from demo.manual.catalog import groups
from demo.manual.examples import lessons
from demo.manual.primitives import Link
from demo.manual.reference import import_line, targets
from demo.pages.media import CLASSES, SECTIONS
from _media_wait import until


KEYS = tuple(key for _, _, rows in SECTIONS for key, _, _ in rows)


class Guide(unittest.TestCase):
    def test_public_imports(self):
        self.assertEqual(len(CLASSES), 18)
        self.assertEqual(len(KEYS), 19)
        self.assertEqual(tuple(t.key for t in groups()["advanced_media"].topics), KEYS)
        names = set()
        for key in KEYS:
            for obj in targets(key):
                name = obj.__name__
                line = import_line(key, name)
                if obj.__module__.startswith("InstructionX_UIKit.media."):
                    self.assertEqual(line, "from InstructionX_UIKit.media import "+name)
                    names.add(name)
                else:
                    self.assertEqual(line, "from InstructionX_UIKit.components import "+name)
                scope = {}
                exec(line, scope)
                self.assertIs(scope[name], obj)
        self.assertEqual(names, set(media.__all__))

    def test_standalone(self):
        failures = []
        for name, cls in CLASSES.items():
            with self.subTest(name=name):
                source = lessons()[name].source(runnable=True)
                self.assertNotIn("from demo", source)
                self.assertNotIn("IXMediaHandoff", source)
                ns = {"__name__":"standalone"}
                exec(compile(source, "<"+name+">", "exec"), ns)
                w = ns[name]()
                try:
                    w.setAttribute(Qt.WA_ShowWithoutActivating)
                    w.show()
                    APP.processEvents()
                    cls = getattr(components, cls)
                    self.assertTrue(isinstance(w, cls) or w.findChild(cls), name)
                finally:
                    w.close()
                    w.deleteLater()
                    APP.sendPostedEvents(None, QEvent.DeferredDelete)
                if isValid(w):
                    failures.append(name)
        self.assertFalse(failures)

    def test_media_codes_from_outside_media(self):
        from demo.instruments.catalog import _ENTRIES
        from demo.instruments.overlays import MOUNTS
        from demo.manual.sidebar import Sidebar

        sidebar = Sidebar()
        self.addCleanup(sidebar.deleteLater)
        found = []
        sidebar.navigate_requested.connect(lambda key: found.append((key, "")))
        sidebar.location_requested.connect(lambda *args: found.append(args))

        def open_from(start, term):
            sidebar._search.clear()
            sidebar.set_active(start)
            sidebar._search.setText(term)
            found.clear()
            sidebar.select_first()
            self.assertEqual(len(found), 1, (start, term))
            return found[0]

        for i in range(1, 25):
            code = f"M{i:02d}"
            with self.subTest(code=code):
                item = open_from("home", f"AV{i:02d}")
                self.assertIn(item[0], CLASSES)
                self.assertEqual(item, open_from("group/advanced_media", code))
                self.assertEqual(item, open_from("video_viewer", code.lower()))
                self.assertEqual(item, open_from("group/flight_instruments", f"av-{i:02d}"))
                if code in MOUNTS:
                    name, _, anchor, _ = MOUNTS[code]
                    legacy = (name, "instrument/" + anchor)
                else:
                    legacy = (_ENTRIES[code][0], "")
                self.assertEqual(open_from("home", code), legacy)
                self.assertEqual(open_from("marine_heading", code), legacy)

    def test_search_links_and_copy(self):
        win = MainWindow()
        self.addCleanup(win.deleteLater)
        self.addCleanup(win.close)
        win.setAttribute(Qt.WA_ShowWithoutActivating)
        win.show()
        win.navigate("group/advanced_media")
        self.assertEqual(win._path.title.text(), "媒体组件（EXP）")
        search = win._sidebar._search
        ids = (["video_viewer"]*4+["video_scopes", "audio_level_meter", "spatial_audio_panner", "audio_waveform",
                 "spectrum_analyzer", "loudness_history", "channel_matrix", "filmstrip", "media_timeline",
                 "media_timeline", "media_transport", "keyframe_editor", "media_timeline", "caption_editor",
                 "media_bin", "clip_inspector", "effect_browser", "caption_editor", "color_inspector", "export_panel"])
        for i, key in enumerate(ids, 1):
            with self.subTest(i=i, key=key):
                search.setText(f"M{i:02d}")
                APP.processEvents()
                win._sidebar.select_first()
                self.assertEqual(win._current, key)
        search.clear()
        win.navigate("video_viewer")
        article = win._stack._current.article
        v = article.page.findChild(components.VideoViewer)
        until(lambda: v.displayed_frame is not None)
        panel = article.sample
        panel.toggle.click()
        with patch.object(QApplication, "clipboard") as get:
            panel.copy.click()
            get.return_value.setText.assert_called_once_with(lessons()["video_viewer"].source(runnable=True).rstrip())
        panel.run.click()
        floating = win._example_runner.preview
        self.assertTrue(floating.isVisible())
        self.assertIsNotNone(floating.findChild(components.VideoViewer))
        win._example_runner.close()
        APP.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertFalse(isValid(floating))
        for direction, target in (("下一条", "effect_browser"), ("上一条", "video_viewer")):
            links = win._stack._current.article.root.findChildren(Link)
            item = next(v for v in links if v.accessibleName().startswith(direction))
            item.click()
            self.assertEqual(win._current, target)
        win.navigate("home")
        self.assertFalse(v.render_stats()["active"])
        win.navigate("video_viewer")
        self.assertTrue(v.render_stats()["active"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
