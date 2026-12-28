# -*- coding: utf-8 -*-
"""逐项验证 A–L 矩阵调度、采集异常和未通过结果的独立性。"""

from pathlib import Path
import json
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.perf.run_chart_matrix import Job, collect, plan


class Matrix(unittest.TestCase):
    def test_all(self):
        all_jobs = plan([], [])
        self.assertEqual(len(all_jobs), 194)
        self.assertEqual(len({j.name for j in all_jobs}), 194)
        self.assertEqual(sum(5*j.seconds for j in all_jobs), 56550)
        self.assertEqual(plan(["A01.data16"], []), [Job("A01", "data16")])
        self.assertEqual(len(plan(["window"], [])), 11)
        self.assertEqual(len(plan(["view","window"], ["B03.view", "window"])), 38)
        self.assertEqual(len(plan(["data16"], ["A01.data16"])), 35)
        with self.assertRaises(ValueError):
            plan(["B02.data16"], [])
        self.assertIn("--pick", Job("J04","both").arguments())
        self.assertNotIn("--pick", Job("K04","both").arguments())
        self.assertEqual(Job("A03_move","window").seconds, 30)

    def test_reports(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            def save(path, value):
                (root/path).write_text(json.dumps(value), encoding="utf-8")
            save("environment.json", dict(build_id="a",patch_digest=None))
            job = Job("J01","both")
            for n in range(1, 6):
                path = root/f"{n:02}-J01"
                path.mkdir()
                save(path/"report.json", dict(
                    clock=dict(start_ns=100,stop_ns=60_000_000_100),
                    settings=dict(profile="both"), long_tasks=int(n==2),
                    displays=dict(data=dict(fps=65-n),view=dict(fps=61)),
                    issues=["未取证"] if n==4 else [], external_verified=n!=4,
                    faults=["超过上限"] if n==2 else []))
            with self.assertRaises(ValueError):
                collect(root, job, "a")
            save("collector.json", {})
            self.assertEqual(collect(root,job,"a"),
                             dict(external=4,failed=1,long_tasks=1,issues=["未取证"],min_fps=60))
            with self.assertRaises(ValueError):
                collect(root, Job("J01","view"), "a")
            with self.assertRaises(RuntimeError):
                collect(root, job, "b")


if __name__ == "__main__":
    unittest.main()
