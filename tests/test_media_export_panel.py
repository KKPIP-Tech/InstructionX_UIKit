# -*- coding: utf-8 -*-
"""导出面板真实控件、异步预检、旧预览、取消竞态及重试。"""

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

from dataclasses import replace

from _media_wait import until
from InstructionX_UIKit.components import ExportPanel
from InstructionX_UIKit.media import (
    ExportAudio, ExportCapability, ExportJob, ExportPreset, ExportProject, ExportSource, ExportVideo,
)

V = ExportVideo("V", (3840, 2160), 60, "C", 60_000_000)
A = ExportAudio("A", 48000, 320_000, "main", "dialog", (2, 1))
C = ExportCapability("M", (V,), (A,), ("sidecar",), "gpu")
PROJECT = ExportProject("name", 12, 60, (0, 960), (ExportSource("s", 0, (0, 960)),),
                        marked=(120, 480), languages=("zh", "en"))
P = ExportPreset("4k", "4K", 1, "M", V, A)
VALID = dict(writable=True, exists=False, available=True, services=True)


class Panel(unittest.TestCase):
    def setUp(self):
        v = self.v = ExportPanel()
        self.addCleanup(v.close)
        self.asked, self.sent, self.previews = [], [], []
        v.preflight_requested.connect(self.asked.append)
        v.export_requested.connect(self.sent.append)
        v.preview_requested.connect(self.previews.append)
        v.set_project(PROJECT)
        v.set_presets([P])
        v.set_capabilities([C], allow_overwrite=True)
        v.set_destination("dest", "file")
        v.resize(920, 564)
        v.show()

    def test_selection_preview_and_version(self):
        v = self.v
        v.set_range("marked")
        until(lambda: self.previews and self.previews[-1].frame == 120)
        first = self.previews[-1]
        v._preview_bar.set_current(1)
        until(lambda: self.previews[-1].frame == 479)
        img = QImage(960, 540, QImage.Format_RGBA8888)
        img.fill(Qt.green)
        self.assertFalse(v.set_preview(first, img))
        self.assertTrue(v.set_preview(self.previews[-1], img))
        v._enqueue.click()
        request, = self.asked
        self.assertFalse(v._now.isEnabled())
        self.assertFalse(self.sent)
        self.assertTrue(v.set_preflight(request, **VALID))
        self.assertEqual(self.sent, [request])
        queries = []
        v.query_requested.connect(queries.append)
        v.query_pending()
        self.assertEqual(queries, [request.operation_id])
        v.set_project(replace(PROJECT, revision=13))
        v.set_destination("next", "other")
        self.assertIsNone(v.submit())
        job = ExportJob(8, 1, request.spec, "queued", operation_id=request.operation_id)
        self.assertEqual(v.set_jobs([job]), 1)
        self.assertEqual((v.jobs()[8].spec.revision, job.spec.preset.video.size), (12, (3840, 2160)))
        self.assertEqual(v.export_spec().revision, 13)
        self.assertEqual(job.spec.frames, 360)

    def test_checks(self):
        v = self.v
        v.set_capabilities([])
        self.assertFalse(v._now.isEnabled())
        self.assertIsNone(v.submit())
        v.set_capabilities([C], allow_overwrite=True)
        v.set_project(replace(PROJECT, sources=(replace(PROJECT.sources[0], proxy=True),)))
        self.assertIsNone(v.submit())
        self.assertTrue(v._relink.isVisible())
        v.set_project(PROJECT)
        req = v.submit()
        self.assertFalse(v.set_preflight(req, **(VALID | {"exists": True})))
        self.assertFalse(self.sent)
        v._replace.click()
        req = v.submit()
        v._filename.setText("other")
        self.assertFalse(v._replace.isChecked())
        self.assertFalse(v.set_preflight(req, **VALID))
        req = v.submit()
        self.assertTrue(v.set_preflight(req, **VALID))
        self.assertTrue(v.reject_export(req.operation_id, "拒绝"))
        self.assertTrue(v._now.isEnabled())

    def test_cancel_recovery(self):
        v = self.v
        running = ExportJob(8, 3, v.export_spec(), "running", progress=.64)
        self.assertEqual(v.set_jobs((running,)), 1)
        cancelled = []
        v.cancel_requested.connect(lambda i, ver: cancelled.append((i, ver)))
        v._jobs.cancel.click()
        self.assertEqual(cancelled, [(8, 3)])
        self.assertEqual(v.jobs()[8].progress, .64)
        done = replace(running, state="completed", progress=1., file="result", version=5)
        self.assertEqual(v.set_jobs((done, replace(running, version=4))), 1)
        self.assertTrue(v._jobs.locate.isVisible())
        self.assertFalse(v.cancel_job(8))
        self.assertEqual(v.jobs()[8], done)

    def test_failed_retry_and_old_snapshot(self):
        v = self.v
        job = ExportJob(4, 5, v.export_spec(), "failed", reason="没有设备")
        v.set_jobs((job,))
        v.set_project(replace(PROJECT, revision=13))
        req = v.retry_job(4)
        self.assertFalse(v.set_preflight(req, **(VALID | {"available": False})))
        retried = []
        v.retry_requested.connect(lambda i, q: retried.append((i, q)))
        again = v.retry_job(4)
        self.assertNotEqual(req.operation_id, again.operation_id)
        self.assertTrue(v.set_preflight(again, **VALID))
        self.assertEqual(retried, [(4, again)])
        self.assertEqual(again.spec.revision, 12)
        self.assertFalse(self.sent)
        v.set_jobs((ExportJob(5, 1, again.spec, "queued", operation_id=again.operation_id),))
        self.assertEqual(v.jobs()[4].reason, "没有设备")
        self.assertTrue(v._now.isEnabled())

    def test_container_keeps_parameters(self):
        v = self.v
        other = replace(V, codec="different")
        v.set_capabilities([C, replace(C, container="F", video=(other,))])
        menu = v._options["container"]
        menu.activated.emit(menu.findText("F"))
        self.assertEqual(v.export_spec().preset.video.codec, "V")
        self.assertIsNone(v.submit())
        menu = v._options["codec"]
        menu.activated.emit(menu.findText("different"))
        self.assertEqual(v.export_spec().preset.video, other)
        self.assertTrue(v._now.isEnabled())
        v.select_preset("4k")
        self.assertEqual(v.export_spec().directory, "dest")
        v.set_range("selection")
        self.assertIsNone(v.submit())
        self.assertTrue(v._timeline.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
