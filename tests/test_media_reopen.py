# -*- coding: utf-8 -*-
"""检视器与工作台关闭后回收旧窗口，再打开时不会向旧面板派发输入。"""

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

import gc
import weakref
import traceback

from _media_wait import until
from demo.media_workbench import MediaWorkbench
from InstructionX_UIKit.components import VideoViewer
from InstructionX_UIKit.media import MediaFrame


class Reopen(unittest.TestCase):
    def setUp(self):
        self.errors = []
        self.hook = sys.excepthook
        sys.excepthook = self.failed

    def failed(self, typ, value, tb):
        self.errors.append("".join(traceback.format_exception(typ, value, tb)))

    def tearDown(self):
        try:
            APP.sendPostedEvents(None, QEvent.DeferredDelete)
            gc.collect()
            self.assertFalse(self.errors, "\n".join(self.errors))
        finally:
            sys.excepthook = self.hook

    def watch(self, w):
        w.setAttribute(Qt.WA_ShowWithoutActivating)
        w.resize(1280, 818)
        w.show()
        view = w if isinstance(w, VideoViewer) else w.video
        until(view._ready, 12)
        return weakref.ref(w), weakref.ref(view.viewport())

    def test_collect_between_windows(self):
        refs = []
        for i in range(3):
            w = MediaWorkbench()
            refs.extend(self.watch(w))
            w.tools.setCurrentIndex(0)
            w.timeline.request_seek(177+i)
            until(lambda: w.video.displayed_frame and w.video.displayed_frame.frame_id == 177+i, 12)
            self.assertTrue(w.close())
            del w
            gc.collect()
            APP.processEvents()
        self.assertTrue(all(ref() is None for ref in refs))

    def test_tools_and_pending_events(self):
        refs = []
        img = QImage(320, 180, QImage.Format_RGBA8888)
        img.fill(Qt.darkBlue)
        for index, tool in enumerate(("compare", "mask", "crop", "pick")):
            v = VideoViewer()
            a = MediaFrame(img, "left", index)
            b = MediaFrame(img, "right", index)
            v.set_frame(a)
            v.set_tool("crop")
            refs.extend(self.watch(v))
            v.set_pair(a, b)
            if tool != "compare":
                v.set_tool(tool)
            until(v._ready)
            v.viewport().update()
            v.close()
            del v
            gc.collect()
            APP.processEvents()
        self.assertTrue(all(ref() is None for ref in refs))


if __name__ == "__main__":
    unittest.main(verbosity=2)
