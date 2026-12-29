# -*- coding: utf-8 -*-
"""序列虚拟滚动、多选、同键换版和过期缩略图隔离。"""

from threading import Event
import os
from pathlib import Path
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QThread, QThreadPool
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid
import numpy as np

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.medical import (
    DocumentRef, FrameRef, MedicalError, SeriesEntry, SeriesStrip, SourceToken, frame_image,
)
from tests.perf.qt_window_check import checked_callbacks, wait_for_worker
from tests.perf.qt_workspace import dispose, passive

APP = QApplication.instance() or QApplication([])
THEME = ThemeManager.instance()
THEME.apply(APP)


def thumbnail(gray):
    image = QImage(40, 9, QImage.Format_Grayscale8)
    image.fill(gray)
    return image


class SeriesContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(checked_callbacks())
        THEME.set_mode("light")
        self.rows = [SeriesEntry(str(i), str(i), i, str(i % 2)) for i in range(2000)]
        self.requests, self.errors, self.changes = [], [], []
        self.started, self.release, self.expired = Event(), Event(), Event()
        pool = self.pool = QThreadPool.globalInstance()
        initial = pool.maxThreadCount()
        self.addCleanup(pool.setMaxThreadCount, initial)
        # 首条特意阻塞时，另一条仍有机会完成。单核环境也须满足此前提。
        pool.setMaxThreadCount(max(2, initial))
        self.view = view = SeriesStrip(cache_size=10, concurrency=2)
        self.addCleanup(self.finish)
        passive(view)
        view.resize(860, 472)
        view.thumbnail_failed.connect(self.errors.append)
        view.selection_changed.connect(self.changes.append)

    def finish(self):
        self.release.set()
        if isValid(self.view):
            dispose(self.view)
        self.assertTrue(self.pool.waitForDone(8000), "缩略图线程未退出")
        APP.processEvents()
        self.assertFalse(self.expired.is_set(), "旧缩略图在测试放行前自行超时")

    def provider(self, entry, size, cancel):
        self.requests.append((entry.key, size.width(), QThread.isMainThread()))
        if entry.key == "0":
            self.first = cancel
            self.started.set()
            if not self.release.wait(20):
                self.expired.set()
        if entry.key == "3":
            raise ValueError("模拟缩略图读取失败")
        return thumbnail(45)

    def expect_cancelled(self):
        with self.assertRaises(MedicalError) as error:
            self.first.check()
        self.assertEqual(error.exception.code, "cancelled")

    def show(self, *, all_rows=False):
        self.view.set_entries(self.rows if all_rows else self.rows[:1], provider=self.provider)
        self.assertFalse(self.requests)
        self.view.show()
        wait_for_worker(self.started.is_set, "旧版缩略图进入读取")
        self.first.check()

    def test_virtual_selection(self):
        self.show(all_rows=True)
        w = self.view
        wait_for_worker(lambda: self.errors, "局部失败通知")
        self.assertEqual(self.errors, ["3"])
        self.assertLess(len(self.requests), 24)
        self.assertTrue(all(width > 0 and not gui for _, width, gui in self.requests))
        w.select("1")
        w.select("3", extend=True)
        w.select("2", toggle=True)
        self.assertEqual(w.selection()["keys"], ("1", "3"))
        QTest.keyClick(w, Qt.Key_End)
        self.assertEqual(self.changes[-1]["current"], "1999")
        self.assertGreater(min(w._range()), 1980)
        self.assertIn(len(w._queue.jobs), (1, 2))
        self.expect_cancelled()
        w.set_group("1")
        self.assertEqual(len(w._rows), 1000)
        self.assertFalse(w.selection()["keys"])
        w.set_texts({"series": "local"})
        self.assertEqual(w._title.text(), "local")
        THEME.set_mode("dark")
        self.assertFalse(w.grab().isNull())

    def test_late_same_key(self):
        # 同一键，新帧必须先成功。仅看到旧数据没有出现不能证明新请求被处理。
        self.show()
        w = self.view
        second = SeriesEntry("0", "0", 1, revision=2)
        w.set_entries([second], provider=lambda *_: thumbnail(173))
        self.expect_cancelled()
        wait_for_worker(lambda: len(w._cache) == 1, "同键新版缩略图先入缓存")
        self.assertFalse(self.expired.is_set())
        for stage in ("放行前", "旧响应到达后"):
            if stage == "旧响应到达后":
                self.release.set()
                wait_for_worker(lambda: not w._queue.jobs and not w._spin.isActive(), "队列排空且停止转圈")
            self.assertEqual(len(w._cache), 1, stage)
            (job, image), = w._cache.items()
            self.assertEqual(job[1:3], ("0", 2), stage)
            self.assertGreater(image.width(), 60)
            self.assertEqual(image.pixelColor(1, 1).red(), 173, stage)
            self.assertEqual(self.errors, [], stage)

    def test_destroy_while_reading(self):
        self.show()
        dispose(self.view)
        self.expect_cancelled()
        count = len(self.changes)
        self.release.set()
        self.assertTrue(self.pool.waitForDone(8000), "窗口销毁后，任务没有完成")
        APP.processEvents()
        self.assertEqual(len(self.changes), count)
        self.assertEqual(self.errors, [])

    def test_pixels(self):
        ref = DocumentRef(SourceToken("geometry", 1), "0")
        a = np.arange(-2, 2, dtype=np.int16).reshape(2, 2)
        original = a.copy()
        f = FrameRef(ref, a, slope=2, intercept=1, window=(0, 1), photometric="MONOCHROME1",
                     valid=np.array([[True, True], [True, False]]))
        im = frame_image(f)
        self.assertEqual(im.pixelColor(0, 0).red(), 255)
        self.assertEqual(im.pixelColor(0, 1).red(), 0)
        self.assertEqual(im.pixelColor(1, 1).alpha(), 0)
        self.assertEqual(frame_image(f, invert=True).pixelColor(0, 1).red(), 255)
        np.testing.assert_array_equal(f.pixels, original)
        np.testing.assert_array_equal(a, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
