# -*- coding: utf-8 -*-
"""用人工设定的时间轨迹验证逐轮证据，避免平均掩盖慢视口、录制丢失和无新帧。"""

import csv
import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from tests.perf.chart_ledger import (FIELDS, KEY, NS, identity, legacy_rows, proof_gaps, rows_for,
                                     series, timing_faults, write_rows)


def delay(n, p95=30_000_000):
    return dict(samples=n,p50=1,p95=p95,p99=70_000_000,maximum=103_009_000)


def sample(n=3600, **values):
    result = dict(qt_hz=62.,qt_submitted=3780,unique=n,fps=n/60,head_ns=1,tail_ns=28_000_000,
                  source=dict(produced=3750,missing=3750-n,invalid=0,arrival_ns=delay(n)),
                  display_interval_ns=dict(samples=n+1,p50=16_666_666,p95=16_670_000,
                                           p99=33_330_000,maximum=99_999_999),
                  arrival_ns=delay(n),capture_ns=delay(n),covered=True,stale=0,missed=78)
    result.update(values)
    return result


def environment():
    return dict(build_id="a-b",source_sha="a",test_sha="b",pyside="6.12.0",patch_digest=None,
                dpr=1.5,refresh=120,os="Windows",command=["check"],
                hardware=dict(graphics=[dict(Name="GPU",DriverVersion="10")]))


def device(size=(3840,2160)):
    return dict(device="GPU",api="D3D11",backend="canvas-widget",
                target_pixels=list(size),expected=list(size))


def report(key="B06"):
    shot = dict(physical=[3840,2160],std=30.,black=0.)
    return dict(settings=dict(key=key,profile="data16",merged=42,seed=18),
                clock=dict(origin_ns=NS,start_ns=3*NS,stop_ns=63*NS,end_ns=64*NS,qpc_hz=NS),
                external_verified=True,lost=0,issues=[],faults=[],coverage_only=True,
                shots=[shot,shot],devices={key:device()},sampled=3750,long_tasks=0,
                peaks=dict(working_set=6*2**20,dedicated_bytes=0),dropped=0,
                displays={key+".data":sample()},groups={})


class Ledger(unittest.TestCase):
    def test_no_substitution(self):
        r = report()
        env = environment()
        row, = rows_for(Path("run/01-B06"),env,r,complete=True)
        self.assertEqual((row["qt_submit_hz"],row["qt_fresh_hz"],row["fresh_display_fps"]),(63,62,60))
        self.assertEqual((row["missed_batches"],row["merged_batches"]),(150,42))
        self.assertIsNone(row.get("lost_samples"))
        self.assertEqual((row["peak_ram_mib"],row["peak_vram_mib"]),(6.,0.))
        self.assertIsNone(row.get("max_age_ms"))
        self.assertEqual(row["driver"],"10")
        self.assertEqual(row["status"],"unverified")
        self.assertNotIn("correctness_ok",row)
        later, = rows_for(Path("run/01-B06"),env,r,ages={"B06":134_237_785})
        self.assertEqual(later["max_age_ms"],134.237785)
        self.assertNotEqual(later["max_age_ms"],later["capture_p99_ms"])
        r.update(lost=22,external_verified=False)
        item, = rows_for(Path("run/01-B06"),env,r)
        self.assertFalse(item["external_presentation_verified"])
        self.assertNotIn("fresh_display_fps",item)
        self.assertNotIn("receive_p50_ms",item)
        self.assertEqual(item["qt_fresh_hz"],62)

    def test_no_rounding(self):
        a = sample()
        self.assertEqual(timing_faults(a,"data16"),[])
        for label in ("p95","p99","maximum"):
            a["display_interval_ns"][label] += 1
            self.assertIn(label,timing_faults(a,"data16"))
        self.assertIn("帧率",timing_faults(sample(3599),"data16"))
        self.assertIn("延迟",timing_faults(sample(arrival_ns=delay(3600,50_000_001)),"both"))
        r = report()
        r["displays"]["B06.data"] = a
        bad, = rows_for(Path("run/01-B06"),environment(),r)
        self.assertEqual(bad["status"],"fail")
        self.assertEqual(bad["interval_p95_ms"],16.670001)
        r["devices"]["B06"]["backend"] = "raster"
        self.assertTrue(proof_gaps(r))
        gap, = rows_for(Path("run/01-B06"),environment(),r)
        self.assertEqual(gap["status"],"unverified")

    def test_low_source(self):
        a = sample(300,missed=0)
        a["display_interval_ns"].update(p95=200_000_000,p99=200_000_001)
        a["source"].update(produced=300,missing=0)
        self.assertFalse(timing_faults(a,"source"))
        self.assertIn("帧率",timing_faults(a,"view"))
        a["source"]["missing"] = 1
        self.assertEqual(timing_faults(a,"source"),["遗漏"])
        a["source"]["arrival_ns"]["p99"] = 110_000_000
        self.assertIn("延迟",timing_faults(a,"source"))

    def test_panel_ids(self):
        r = report("C03")
        r["settings"]["charts"] = {"a":dict(kind="histogram"),"b":dict(kind="rangeBar")}
        r["devices"] = {k:device((600,400)) for k in ("a","b")}
        r["displays"] = {"a.data":sample(),"b.data":sample(3500)}
        r["groups"] = {"data":sample(3490)}
        r["faults"] = ["未达 60 FPS"]
        items = list(rows_for(Path("run/01-C03"),environment(),r))
        self.assertEqual([v["target_id"] for v in items],["a","b","window"])
        self.assertEqual([v["series_id"] for v in items[:2]],["histogram","rangeBar"])
        self.assertEqual([v["fresh_display_count"] for v in items],[3600,3500,3490])
        self.assertEqual([v["viewport_px"] for v in items],["600x400","600x400","3840x2160"])
        self.assertEqual({v["status"] for v in items},{"fail"})
        self.assertTrue(all(v["physical_4k"] for v in items))
        self.assertEqual(series("L01",{},"L01_plan")["series_id"],"scalarField line")
        self.assertEqual(series("H06",{"kind":"errorBar"},"H06")["series_id"],"errorBar")
        self.assertIn("104",series("G01",{},"G01")["atlas_id"].split())
        r["groups"].clear()
        self.assertTrue(proof_gaps(r))

    def test_identity_and_append_only(self):
        r = report()
        r["settings"].update(profile="demo",entry="bar")
        a, = rows_for(Path("run/01-bar"),environment(),r)
        r["settings"]["entry"] = "line"
        b, = rows_for(Path("run/01-line"),environment(),r)
        self.assertNotEqual(identity(a),identity(b))
        self.assertEqual(len(identity(a)),len(KEY))
        with TemporaryDirectory() as out:
            path = Path(out)/"per_run.csv"
            with self.assertRaises(ValueError):
                write_rows(path,[a,a])
            self.assertFalse(path.exists())
            write_rows(path,[a,b])
            with self.assertRaises(FileExistsError):
                write_rows(path,[b])
            with path.open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(list(rows[0]),FIELDS)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["lost_samples"],"")

    def test_first_and_window(self):
        r = dict(key="B04",clock=dict(start_ns=1,stop_ns=3*NS),settings=dict(generator_seed=7),
                 proof=dict(valid=True,ink=5),first_ns=2*NS+1,first_interactive_ns=2*NS,
                 device=device(),peak_working_set=4*2**20,external_verified=True,lost=0)
        row, = rows_for(Path("cold/01-B04"),environment(),r,complete=True)
        self.assertEqual((row["seed"],row["first_interactive_ms"],row["metric"]),(7,2000,"first"))
        self.assertEqual(row["status"],"pass")
        self.assertNotIn("fresh_display_fps",row)
        r["proof"]["ink"] = 0
        row, = rows_for(Path("cold/02-B04"),environment(),r)
        self.assertEqual(row["status"],"fail")
        r = report()
        r["settings"].update(key="A03",profile="window",operation="top-left")
        row, = rows_for(Path("run/03-A03_top_left"),environment(),r)
        self.assertEqual((row["workload_id"],row["profile"],row["metric"]),
                         ("A03","window/top-left","data"))

    def test_legacy(self):
        with TemporaryDirectory() as d:
            f = Path(d)/"large-chart"/"report.json"
            f.parent.mkdir()
            data = dict(source_sha="a",test_sha="b",time_utc="now",frames=2,
                        cases=[dict(count=1000,geometry=dict(rendered_points=120),frame_ms=[1.,2.],
                                    frame_mean_ms=1.5,wall_ms=21.4)])
            f.write_text(json.dumps(data),encoding="utf8")
            item, = legacy_rows(f)
            self.assertEqual((item["metric"],item["target_id"]),("legacy","1000"))
            self.assertFalse(item["external_presentation_verified"])
            self.assertNotIn("fresh_display_fps",item)


if __name__=="__main__":
    unittest.main()
