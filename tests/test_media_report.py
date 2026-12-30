# -*- coding: utf-8 -*-
"""实显原始记录校验。临时构造的记录只用于验证取数逻辑。"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tempfile import TemporaryDirectory
from tests.perf.medical_display import NS, save
from tests.perf.media_report import displayed, supply, table, tasks, versions, visible_sync


class Audit(unittest.TestCase):
    def setUp(self):
        self.out = TemporaryDirectory()
        self.addCleanup(self.out.cleanup)
        self.folder = Path(self.out.name)
        self.clock = dict(start_ns=160, stop_ns=500, origin_ns=0, end_ns=800, qpc_hz=NS)
        self.updates = [dict(begin=i*100+8, end=i*100+36, targets={"video": {"version": i}}) for i in range(8)]
        self.columns = ("update", "present_ns", "display_ns", "swapchain", "present_qpc", "delay_ms",
                        "duration_ms", "dropped", "mode", "interval", "kind")

    def trace(self, *, drop=None, different=None, shifted=None, unknown=None):
        for i in range(8):
            stamp = 100*i+20
            visible = stamp+15+int(i == shifted)
            yield (None if i == unknown else i, stamp, None if i == drop else visible,
                   17 if i == different else 9, stamp, .000015, .0001, i == drop, 8, 1, 0)

    def read(self, **bad):
        path = self.folder/"display.csv"
        if path.is_file():
            path.unlink()
        table(path, self.columns, self.trace(**bad))
        return displayed(self.folder, self.clock, self.updates)

    def test_screen_boundaries(self):
        chain, stamps, rows = self.read(drop=2)
        self.assertEqual(chain, 9)
        self.assertEqual(stamps, [135, 335, 435, 535])
        self.assertEqual([r["video"]["version"] for r in rows], [1, 3, 4, 5])
        self.clock["start_ns"] = 135
        self.clock["stop_ns"] = 435
        self.assertEqual(self.read()[1], [135, 235, 335, 435])

    def test_refuse_ambiguous_data(self):
        for tag in ("different", "shifted", "unknown"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.read(**{tag: 3})
        self.clock["stop_ns"] = 800
        with self.assertRaises(ValueError):
            self.read()

    def test_tasks_keep_full_elapsed(self):
        columns = ("begin_ns", "end_ns", "thread_ns", "event")
        table(self.folder/"tasks.csv", columns, [(10, 20, 2, 1), (21, 43, 3, 2), (45, 78, 1, 1)])
        self.assertEqual(tasks(self.folder, 42, 46), (10, 78, 33))
        with self.assertRaises(ValueError):
            tasks(self.folder, 5, 46)

    def test_regions_are_independent(self):
        stamps = (1, 2, 4, 5, 7, 10)
        versions_in_order = (9, None, 10, 12, 11, 15)
        records = [dict(view=dict(version=i)) for i in range(len(stamps))]
        for i, n in enumerate(versions_in_order):
            if n is not None:
                records[i]["video"] = dict(version=n, arrival=stamps[i]-1, pts_ns=stamps[i]-2)
        video = versions(stamps, records, "video", 1, 10, prior=9)
        self.assertEqual(video["new_frames"], 3)
        self.assertEqual(video["missed_versions"], 1)
        self.assertEqual(video["reversed"], 1)
        self.assertEqual(video["unassigned"], 1)
        self.assertEqual(video["repeated"], 1)
        self.assertEqual(video["arrival_to_display_ns"]["samples"], 3)
        self.assertEqual(video["pts_to_display_ns"]["p95"], 2)
        self.assertEqual(versions(stamps, records, "view", 1, 10)["new_frames"], 5)

    def test_source_at_boundary(self):
        prior = {}
        self.read()
        _, times, samples = displayed(self.folder, self.clock, self.updates, prior)
        self.assertEqual(prior["video"], 0)
        data = versions(times, samples, "video", 160, 500, prior=prior["video"])
        self.assertEqual(data["new_frames"], 3)
        self.assertEqual(data["missed_versions"], 0)

    def test_meter_updates_without_video(self):
        rows = [{"meter": {"version": 8}}, {"meter": {"version": 9}}, {"video": {"version": 9}},
                {"meter": {"version": 10}}]
        prev = {"video": 8, "timeline": 8}
        readings = visible_sync([10, 11, 12, 13], rows, 10, 13, prev)
        self.assertEqual(readings["meter"]["comparable"], 3)
        self.assertEqual(readings["meter"]["different"], 1)
        self.assertEqual(readings["meter"]["first_difference"], dict(display_ns=11, video=8, other=9))
        self.assertEqual(readings["panner"]["comparable"], 0)
        self.assertEqual(readings["timeline"]["first_difference"], dict(display_ns=12, video=9, other=8))
        self.assertEqual(prev, {"video": 8, "timeline": 8})

    def test_sources(self):
        rows = [(0, 1, 4, 10, 11), (1, 12, 13, 20, 21), (2, 22, 26, 30, 34), (3, 35, 37, 40, 44)]
        save(self.folder/"source.json", rows)
        self.assertEqual(supply(self.folder, 20, 40)["maximum_gap_ns"], 13)
        self.assertEqual(supply(self.folder, 20, 40)["production_ns"], 4)
        save(self.folder/"source.json", rows[:2]+rows[-1:])
        with self.assertRaises(ValueError):
            supply(self.folder, 20, 40)


if __name__ == "__main__":
    unittest.main(verbosity=2)
