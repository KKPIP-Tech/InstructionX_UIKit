# -*- coding: utf-8 -*-
"""验证 A–L 测量的跨轮证据、单图下界与命令绑定。无需实窗或外部原始文件。"""

import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from tests.perf import run_chart_audit as audit
from tests.test_chart_ledger import NS, device, environment, report, sample


def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False)+"\n",encoding="utf8")


def session():
    start = dict(session="PMService",pid=25,consumers=1,qpc=NS,frequency=NS,events=100,lost=0)
    return dict(before=start,after=dict(start,qpc=70*NS,events=1000))


class Audit(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name)
        context = patch.object(audit,"PERF",self.base)
        context.start()
        self.addCleanup(context.stop)
        self.job = audit.JOBS["B06.data16"]
        self.matrix = self.base/"a/realtime/matrix-A"
        self.raw = self.matrix.parent/"charts-test"
        env = environment()
        env.update(command=["measurement",*self.job.arguments()])
        save(self.raw/"environment.json",env)
        save(self.raw/"collector.json",session())
        save(self.matrix/"plan.json",dict(env,jobs=[self.job.name]))
        self.index = dict(folder="a/realtime/charts-test",job=self.job.name,
                          elapsed=324,exit_code=0,external=5,failed=0)
        self.save_index()
        for n in range(1,6):
            self.put(n,report())

    def save_index(self):
        save(self.matrix/"index.jsonl",self.index)

    def put(self,n,data):
        save(self.raw/f"{n:02}-B06"/"report.json",data)

    def result(self):
        groups,cases,records,extra = audit.gather([self.matrix])
        self.assertEqual(len(groups),1)
        self.assertFalse(extra)
        return groups[0],cases,records

    def test_worst_independent(self):
        item,cases,rows = self.result()
        self.assertTrue(item["timing_ok"])
        self.assertEqual(len(cases),5)
        self.assertEqual({r["status"] for r in rows},{"unverified"})
        bad = report()
        bad["displays"]["B06.data"] = sample(3540)
        bad["faults"] = ["未达到帧率"]
        self.put(3,bad)
        late = report()
        late["displays"]["B06.data"]["arrival_ns"]["p95"] = 68_000_000
        late["faults"] = ["延迟超限"]
        self.put(4,late)
        self.index.update(failed=2)
        self.save_index()
        item,cases,rows = self.result()
        self.assertFalse(item["timing_ok"])
        self.assertFalse(item["latency_ok"])
        self.assertFalse(item["pacing_ok"])
        self.assertEqual((item["min_fps"],item["worst_round"],item["arrival_p95_ms"]),(59,"03",68))
        self.assertEqual(item["failed"],2)
        self.assertEqual([r["round"] for r in rows if r["status"]=="fail"],["03","04"])
        self.assertFalse(item["error"])

    def test_unverified(self):
        counts = session()
        counts["after"]["lost"] = 1
        save(self.raw/"collector.json",counts)
        group,cases,rows = self.result()
        self.assertEqual(group["verified"],0)
        self.assertIsNone(group["timing_ok"])
        self.assertTrue(group["error"])
        self.assertEqual(len(cases),5)
        self.assertTrue(all(not x["external_presentation_verified"] and x["status"]=="unverified"
                            and x.get("fresh_display_fps") is None for x in rows))

    def test_provenance(self):
        save(self.raw/"environment.json",dict(environment(),test_sha="other"))
        self.assertIn("版本",self.result()[0]["error"])
        save(self.raw/"environment.json",environment())
        self.assertIn("参数",self.result()[0]["error"])
        self.index.update(folder="../charts-x")
        self.save_index()
        with self.assertRaises(ValueError):
            self.result()
        self.index.update(folder="a/realtime/charts-test")
        self.save_index()
        with self.assertRaises(ValueError):
            list(audit.entries([self.matrix,self.matrix]))

    def test_partial(self):
        (self.raw/"03-B06"/"report.json").unlink()
        item,cases,rows = self.result()
        self.assertEqual(item["verified"],0)
        self.assertIsNone(item["timing_ok"])
        self.assertFalse(cases or rows)
        self.index.update(exit_code=2,error="中断")
        self.save_index()
        self.assertEqual(self.result()[0]["error"],"中断")

    def test_required_surface(self):
        r = report()
        r["devices"]["B06"] = device((2560,1440))
        self.put(3,r)
        self.assertIn("满幅",self.result()[0]["error"])
        r = report()
        r["clock"]["stop_ns"] -= 1
        self.put(3,r)
        self.assertIn("不完整",self.result()[0]["error"])
        r = report()
        r["displays"]["B06.data"]["fps"] = 100.
        self.put(3,r)
        self.assertIn("版本数",self.result()[0]["error"])

    def test_all_views(self):
        job = audit.JOBS["C03.both"]
        r = report("C03")
        r["settings"]["profile"] = "both"
        r["devices"] = {str(i):device((600,400)) for i in range(16)}
        r["displays"] = {k+"."+f:sample() for k in r["devices"] for f in ("data","view")}
        with self.assertRaises(ValueError):
            audit.check_round(job,r,session())
        r["groups"] = {"data":sample(3495,mixed=0),"view":sample(mixed=0)}
        r["displays"]["5.view"] = sample(3100)
        self.assertFalse(audit.check_round(job,r,session()))
        self.assertEqual(audit.extremes(r)["slowest"],"5.view")
        del r["displays"]["0.view"]
        with self.assertRaises(ValueError):
            audit.check_round(job,r,session())


if __name__=="__main__":
    unittest.main()
