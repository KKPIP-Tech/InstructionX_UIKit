# -*- coding: utf-8 -*-
"""异步导出预检、保留名额、归档与迟到回执不能串到另一份任务上。"""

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

from InstructionX_UIKit.components import ExportPanel
from InstructionX_UIKit.media import (
    EditConflict, ExportCapability, ExportJob, ExportPreset, ExportProject,
    ExportQueue, ExportSource, ExportSpec, ExportVideo,
)


VIDEO = ExportVideo("V", (1920, 1080), 30, "C", 30_000_000)
PRESET = ExportPreset("preset", "1080p", 1, "M", VIDEO, None)
CAP = ExportCapability("M", (VIDEO,))
PROJECT = ExportProject("cut", 1, 30, (0, 600), (ExportSource("s", 0, (0, 600)),))
SPEC = ExportSpec("cut", 1, 30, (0, 600), PROJECT.sources, PRESET, "dir", "name")
OK = dict(writable=True, exists=False, available=True, services=True)


def run(req, key=1):
    return ExportJob(key, 1, req.spec, "running", operation_id=req.operation_id)


class QueueSignals(unittest.TestCase):
    def setUp(self):
        self.panel = v = ExportPanel(capacity=2)
        self.addCleanup(v.deleteLater)
        self.addCleanup(v.close)
        v.setAttribute(Qt.WA_ShowWithoutActivating)
        v.set_project(PROJECT)
        v.set_presets((PRESET,))
        v.set_capabilities((CAP,))
        v.set_destination("dir", "name")
        v.resize(884, 628)
        v.show()
        QTest.qWait(34)

    def test_preflight_only(self):
        v = self.panel
        requested = []
        v.export_requested.connect(requested.append)
        req = v.submit()
        self.assertIsNotNone(req)
        self.assertEqual(v.set_jobs([run(req)]), 0)
        self.assertFalse(v.jobs())
        self.assertFalse(requested)
        v.set_destination("changed", "other")
        self.assertFalse(v.set_preflight(req, **OK))
        self.assertEqual(v.set_jobs([run(req)]), 0)
        self.assertTrue(v._now.isEnabled())
        fail = v.submit()
        self.assertFalse(v.set_preflight(fail, **(OK | {"services": False})))
        self.assertEqual(v.set_jobs([run(fail)]), 0)
        self.assertFalse(v.jobs())

    def test_rejected_then_resubmitted(self):
        v = self.panel
        first = v.submit()
        self.assertTrue(v.set_preflight(first, **OK))
        self.assertTrue(v.reject_export(first.operation_id, "A"))
        second = v.submit()
        self.assertTrue(v.set_preflight(second, **OK))
        self.assertEqual(v.set_jobs((run(first), run(second))), 1)
        self.assertEqual(v.jobs(), {1: run(second)})
        self.assertIsNone(v._queue.pending)
        self.assertTrue(v._now.isEnabled())
        self.assertFalse(v.reject_export(first.operation_id, "A"))
        self.assertFalse(v.set_jobs([replace(run(first), state="failed", version=7)]))
        self.assertTrue(v.set_jobs([replace(run(second), state="completed", version=2)]))

    def test_other_workers_and_capacity(self):
        v = self.panel
        request = v.submit()
        external = ExportJob(50, 1, request.spec, "queued")
        self.assertEqual(v.set_jobs([external]), 1)
        self.assertTrue(v.set_preflight(request, **OK))
        # 另一个宿主工作线程先上报两条历史记录。仍应保留已发出请求的最后一个槽。
        batch = [replace(external, id=51), run(request), replace(external, id=52)]
        self.assertEqual(v.set_jobs(batch), 1)
        self.assertIsNone(v._queue.pending)
        self.assertFalse(v._timeout.isActive())
        self.assertEqual(set(v.jobs()), {1, 50})
        self.assertFalse(v._now.isEnabled())
        self.assertTrue(v.set_jobs([replace(external, version=2, state="failed")]))
        self.assertTrue(v.forget_job(50))
        self.assertTrue(v._now.isEnabled())

    def test_archived_cannot_reappear(self):
        v = self.panel
        req = v.submit()
        v.set_preflight(req, **OK)
        job = run(req)
        v.set_jobs([job])
        v.set_jobs([replace(job, version=2, state="completed", file="done")])
        self.assertTrue(v.forget_job(job.id))
        self.assertEqual(v.set_jobs([job, replace(job, id=2)]), 0)
        self.assertFalse(v.jobs())
        self.assertFalse(v._jobs.isVisible())

    def test_hold_retry_origin(self):
        q = ExportQueue(capacity=2)
        failure = ExportJob(0, 4, SPEC, "failed", reason="offline")
        self.assertTrue(q.put(failure))
        req = q.check(SPEC, retry_of=0)
        self.assertFalse(q.forget(0))
        q.checked(req, **OK)
        self.assertFalse(q.forget(0))
        self.assertTrue(q.put(run(req, 9)))
        self.assertTrue(q.forget(0))
        self.assertEqual(q.jobs, {9: run(req, 9)})

    def test_external_jobs(self):
        q = ExportQueue(capacity=3)
        source = ExportJob(4, 1, SPEC, "running", operation_id="external")
        self.assertTrue(q.put(source))
        self.assertFalse(q.put(replace(source, id=7)))
        self.assertFalse(q.put(replace(source, version=3, operation_id="unrelated")))
        self.assertTrue(q.put(replace(source, version=2, operation_id=None)))
        self.assertFalse(q.put(replace(source, version=4, operation_id="unrelated")))
        self.assertTrue(q.put(replace(source, version=4, state="completed")))
        self.assertTrue(q.forget(4))
        self.assertFalse(q.put(source))
        for i in range(50):
            self.assertTrue(q.reject(q.check(SPEC).operation_id))
        self.assertLessEqual(len(q._closed_operations), q.capacity)

    def test_preflight_has_a_slot_in_single_row_queue(self):
        q = ExportQueue(capacity=1)
        req = q.check(SPEC)
        with self.assertRaises(EditConflict) as ctx:
            q.put(ExportJob(6, 1, SPEC, "running"))
        self.assertEqual(ctx.exception.code, "capacity")
        q.checked(req, **OK)
        self.assertTrue(q.put(run(req)))
        self.assertFalse(q.put(run(req, key=3)))
        self.assertFalse(q.put(run(req)))
        self.assertTrue(q.put(replace(run(req), state="completed", version=3)))
        self.assertTrue(q.forget(1))

    def test_external_fills_last_slot(self):
        v = self.panel
        first = ExportJob(2, 1, v.export_spec(), "failed")
        v.set_jobs([first])
        self.assertTrue(v._now.isEnabled())
        v.set_jobs([replace(first, id=3)])
        self.assertFalse(v._now.isEnabled())
        self.assertFalse(v._jobs.retry.isEnabled())
        self.assertTrue(v.forget_job(2))
        self.assertTrue(v._jobs.retry.isEnabled())
        self.assertTrue(v._now.isEnabled())


if __name__ == "__main__":
    unittest.main(verbosity=2)
