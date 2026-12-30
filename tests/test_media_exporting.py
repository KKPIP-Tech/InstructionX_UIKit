# -*- coding: utf-8 -*-
"""输出时长、不可变快照、显式预检和终态竞争。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction

from InstructionX_UIKit.media import (
    EditConflict, ExportAudio, ExportCapability, ExportJob, ExportPreset, ExportProject,
    ExportQueue, ExportSource, ExportSpec, ExportVideo,
)

V = ExportVideo("V", [3840, 2160], 60, "C", 60_000_000)
A = ExportAudio("A", 48000, 320_000, "main", "mix", [2, 1])
P = ExportPreset("p", "交付", 2, "F", V, A, (("zh", "burn"),))
SOURCE = ExportSource("original", 7, [0, 960])
PROJECT = ExportProject("cut", 12, 60, [0, 960], [SOURCE], marked=[120, 480])
SPEC = ExportSpec("cut", 12, 60, [0, 960], [SOURCE], P, "folder", "name")
CAP = ExportCapability("F", [V], [A], ["burn"])
VALID = dict(writable=True, exists=False, available=True, services=True)


class Export(unittest.TestCase):
    def test_units(self):
        self.assertEqual(SPEC.duration, 16)
        self.assertEqual(SPEC.estimate_mb, Fraction("120.64"))
        self.assertEqual(round(SPEC.estimate_mb), 121)
        self.assertIsNone(replace(SPEC, preset=replace(P, audio=replace(A, bitrate=None))).estimate_mb)

    def test_frame_interval(self):
        s = replace(SPEC, span=PROJECT.marked)
        self.assertEqual((s.frames, s.duration, s.span[0], s.span[1]-1), (360, 6, 120, 479))
        self.assertEqual(replace(s, preset=replace(P, video=replace(V, frame_rate=Fraction(30000, 1001)))).frames, 180)
        self.assertEqual(s.preset.audio.channels, (2, 1))

    def test_locked_version(self):
        queue = ExportQueue()
        req = queue.check(SPEC)
        queue.checked(req, **VALID)
        queued = ExportJob(2, 0, SPEC, "queued", operation_id=req.operation_id)
        self.assertTrue(queue.put(queued))
        new = replace(SPEC, revision=13, preset=replace(P, video=replace(V, size=(960, 540))))
        self.assertFalse(queue.put(replace(queued, version=1, spec=new)))
        self.assertEqual(queue.jobs[2].spec.revision, 12)
        self.assertEqual(queue.jobs[2].spec.preset.video.size, (3840, 2160))
        with self.assertRaises(FrozenInstanceError):
            req.spec.revision = 13

    def test_cancel_race(self):
        q = ExportQueue()
        running = ExportJob(8, 42, SPEC, "running", progress=.64)
        q.put(running)
        self.assertEqual(q.cancel(8), 42)
        self.assertIsNone(q.cancel(8))
        self.assertEqual(q.jobs[8].progress, .64)
        done = replace(running, version=44, state="completed", progress=1., file="file")
        self.assertTrue(q.put(done))
        self.assertFalse(q.put(replace(running, version=43)))
        self.assertFalse(q.put(replace(running, version=45, state="cancelled")))
        self.assertEqual(q.jobs[8], done)
        self.assertFalse(q.cancelling)

    def test_preflight_and_compatibility(self):
        self.assertFalse(SPEC.problems([CAP]))
        self.assertTrue(SPEC.problems([]))
        self.assertTrue(SPEC.problems([replace(CAP, audio=()), replace(CAP, video=())]))
        self.assertTrue(replace(SPEC, sources=[replace(SOURCE, proxy=True)]).problems([CAP]))
        self.assertTrue(replace(SPEC, sources=[replace(SOURCE, online=False)]).problems([CAP]))
        q = ExportQueue()
        for key in ("writable", "exists", "available", "services"):
            req = q.check(SPEC)
            with self.assertRaises(EditConflict):
                q.checked(req, **(VALID | {key: not VALID[key]}))
            self.assertIsNone(q.pending)
        req = q.check(replace(SPEC, overwrite=True))
        q.checked(req, **(VALID | {"exists": True}), allow_overwrite=True)
        with self.assertRaises(EditConflict):
            q.check(SPEC)

    def test_retry(self):
        q = ExportQueue()
        q.put(ExportJob(9, 3, SPEC, "failed", reason="设备不可用"))
        req = q.check(SPEC, retry_of=9)
        self.assertIsNone(q.pending)
        q.checked(req, **VALID)
        self.assertFalse(q.put(ExportJob(9, 4, SPEC, "queued", operation_id=req.operation_id)))
        self.assertTrue(q.put(ExportJob(10, 0, SPEC, "queued", operation_id=req.operation_id)))
        self.assertEqual(q.jobs[9].reason, "设备不可用")
        self.assertIsNone(q.pending)


if __name__ == "__main__":
    unittest.main(verbosity=2)
