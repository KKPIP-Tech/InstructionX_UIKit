# -*- coding: utf-8 -*-
"""媒体采集的区间与新帧计数逻辑。合成日志仅用于算法测试。"""

import os
import sys
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.perf.media_capture import displayed_peaks, lost_events, measure, session_count, times, uploads


class DisplayAccounting(unittest.TestCase):
    def test_half_open(self):
        events = [(99, 0), (100, 1), (119, 2), (159, 3), (200, 4)]
        rows = [dict(targets={"video": dict(version=v, arrival=t-4, pts_ns=t-9)})
                for (t, _), v in zip(events, (12, 12, 13, 16, 17))]
        for row, (t, _) in zip(rows, events):
            row["begin"] = t-2
        state = measure(events, rows, 100, 200, "video")
        self.assertTrue(state["covered"])
        self.assertEqual((state["displayed"], state["new_frames"]), (3, 2))
        self.assertEqual((state["missed_versions"], state["repeated"]), (2, 1))
        self.assertEqual(state["display_interval_ns"]["samples"], 3)
        self.assertEqual(state["arrival_to_display_ns"]["p99"], 4)
        self.assertEqual(state["pts_to_display_ns"]["p99"], 9)
        state = measure(events, rows, 100, 200, "other")
        self.assertEqual(state["unassigned"], 3)
        self.assertEqual(state["new_frames"], 0)

    def test_loss(self):
        before = dict(session="PMService", consumers=1, pid=832, frequency=10_000_000, qpc=1100,
                      events=120, lost=17)
        after = dict(before, qpc=1200, events=150)
        clock = dict(qpc_hz=10_000_000, start_ns=110000, stop_ns=120000)
        self.assertEqual(lost_events(before, after, clock), 0)
        self.assertEqual(lost_events(before, dict(after, lost=20), clock), 3)
        for bad in ({}, {"error": "拒绝访问"}, *[dict(after, **{key: value}) for key, value in
                    (("pid", 932), ("frequency", 1000), ("session", "其他"), ("events", 120),
                     ("lost", None), ("lost", 0), ("consumers", 0), ("qpc", 1199))]):
            self.assertIsNone(lost_events(before, bad, clock))
        self.assertIsNone(lost_events(dict(before, qpc=1101), after, clock))

    @unittest.skipUnless(os.name == "nt", "只读 Windows 采集会话")
    def test_timeout(self):
        error = subprocess.TimeoutExpired("pwsh", 15)
        with patch("subprocess.check_output", side_effect=[error, b'{"lost":37}']) as query:
            self.assertEqual(session_count(), {"lost": 37, "attempts": 2})
            self.assertEqual([c.kwargs["timeout"] for c in query.call_args_list], [15, 30])
        with patch("subprocess.check_output", side_effect=error) as query:
            self.assertEqual(session_count(), {"error": "TimeoutExpired", "attempts": 2})
            self.assertEqual(query.call_count, 2)
        with patch("subprocess.check_output", side_effect=PermissionError()) as query:
            self.assertEqual(session_count()["error"], "PermissionError")
            query.assert_called_once()

    def test_uploads(self):
        data = [dict(targets={"video": dict(submitted=t, uploaded=n*2**20)}) for t,n in (
            (2,2), (3,4), (4,8), (9,8), (10,18), (20,21))]
        out = uploads(data, "video", 4, 10)
        self.assertEqual(out["submissions"], 2)
        self.assertEqual(out["bytes"], 4*2**20)
        self.assertAlmostEqual(out["mib_per_second"], 4*1e9/6)
        self.assertIsNone(uploads(data, "timeline", 4, 10))
        self.assertIsNone(uploads(data, "video", 0, 10))
        data[3]["targets"]["video"]["uploaded"] = 0
        self.assertIsNone(uploads(data, "video", 4, 10))

    def test_peaks_require_actual_display(self):
        events = [(99, 0), (100, 1), (110, 2), (190, 4), (200, 5)]
        samples = [(9, None), (11, None), (11, None), (12, None), (11, 15), (16, 15)]
        data = [dict(targets={"meter": dict(clips=a)}) for a in samples]
        expected = [(0, 9), (0, 11), (0, 12), (1, 15), (0, 16)]
        stats = displayed_peaks(events, data, expected, 0, 10**9, 100, 200)
        self.assertEqual(stats["visible"], 2)
        self.assertEqual(stats["missing"], [(0, 9), (0, 12), (0, 16)])
        self.assertEqual(stats["latency_ns"]["maximum"], 175)

    def test_incomplete(self):
        result = measure([], [], 10, 20, "video")
        self.assertFalse(result["covered"])
        self.assertIsNone(result["first_ns"])
        self.assertIsNone(result["arrival_to_display_ns"]["p50"])
        self.assertEqual(times(list(range(100)))["p95"], 94)


if __name__ == "__main__":
    unittest.main(verbosity=2)
