# -*- coding: utf-8 -*-
"""从极小的可复算轨迹检查显示年龄、漏帧、整窗归属和实际上传字节。"""

import csv
import json
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from tests.perf.chart_ledger import NS
from tests.perf.chart_trace import (check_score, cross_target, inspect_trace, observed_age,
                                    series_events, target_stats, validate_events, window_frames)


class Trace(unittest.TestCase):
    def test_age(self):
        values = [(30,25),(75,63),(205,190),(250,224)]
        self.assertEqual(observed_age(values,50,231),205-63)
        self.assertEqual(observed_age(values,80,178),178-63)
        self.assertIsNone(observed_age(values[1:],50,231))
        self.assertIsNone(observed_age(values[:-1],50,231))
        self.assertIsNone(observed_age([(2,3),(7,4)],3,6))
        self.assertIsNone(observed_age([],3,6))

    def test_group(self):
        names = {"a","b"}
        def row(x,y,stale=False):
            views = {"a":dict(data=x,sample=100*x),"b":dict(data=y,sample=100*y,stale=stale)}
            if not y:
                del views["b"]
            return dict(targets=views)
        data = [row(1,1),row(2,1),row(2,2),row(2,2),row(3,0),row(4,4,True),row(5,5)]
        events = [(x,i) for i,x in enumerate((115,205,235,265,325,415,525))]
        visible = series_events(events,data,names,"data")
        self.assertEqual([n for _,_,n in visible["a"]],[1,2,3,4,5])
        self.assertEqual([n for _,_,n in visible["b"]],[1,2,5])
        self.assertEqual(visible["window"],[(115,100,1),(235,200,2),(525,500,5)])
        self.assertEqual(cross_target(visible,names,200,500),dict(incomplete=2,aligned=1,max_skew_ms=.00003))
        self.assertIsNone(cross_target(visible,names,300,500)["max_skew_ms"])
        self.assertEqual(cross_target(visible,{"a"},200,500),{})

    def test_boundary(self):
        frames = [(i,i-1,i) for i in [30,55,120,180,301]]
        score = dict(covered=True,fps=3*NS/170,unique=3,source=dict(produced=4,visible=3,missing=1),
                     display_interval_ns=dict(samples=4,p50=60,p95=121,p99=121,maximum=121))
        expected = {55,120,150,180}
        check_score(frames,score,50,220,expected)
        with self.assertRaises(ValueError):
            check_score(frames[:-1],score,50,220,expected)
        with self.assertRaises(ValueError):
            check_score(frames,score,50,220,{55,120,180})
        score["display_interval_ns"]["p95"] = 120
        with self.assertRaises(ValueError):
            check_score(frames,score,50,220,expected)

    def test_upload(self):
        rows = [dict(submitted=t,gpu_delta=dict(geometryBytes=120),gpu=dict(lastIndexBytes=12,
                     cameraRevision=i,plotScissor=[0,0,1920,1080],bufferBytes=i*1024))
                for i,t in enumerate((1,10,15,24))]
        result = target_stats(rows,10,24)
        self.assertEqual(result["geometryBytes"],240)
        self.assertEqual(result["index_subset"],24)
        self.assertEqual(result["camera_changes"],1)
        self.assertEqual(result["plot_px"],"1920x1080")
        self.assertEqual(result["bufferBytes"],2048)
        self.assertIsNone(result["sync_ms_p50"])
        self.assertNotIn("instance_bytes",result)
        with self.assertRaises(ValueError):
            target_stats([dict(submitted=11,field_gpu_delta={"values":-1})],10,24)
        rows[1]["gpu"]["lastIndexBytes"] = 250
        with self.assertRaises(ValueError):
            target_stats(rows,10,24)

    def test_geometry(self):
        updates = [dict(begin=t,end=t+30,targets={"a":dict(submitted=t+10),"b":dict(submitted=t+20)})
                   for t in (10,70,150)]
        records = [dict(time=u-2,visible=True,rect=[0,2,500+(u>100),470],maximized=False,
                        screen="left",dpr=1.5,expected=[100,200],pixels=[100,200]) for u in (20,80,160)]
        window = dict(operations=[{},{}],frames={"a":records,"b":[dict(r,time=r["time"]+10) for r in records]})
        events = [(45,0),(110,1),(198,2)]
        result = window_frames(updates,events,window,5,210)
        self.assertEqual(result["geometry_observed"],2)
        self.assertTrue(result["geometry_valid"])
        window["frames"]["a"][0]["pixels"] = [99,199]
        self.assertFalse(window_frames(updates,events,window,5,210)["geometry_valid"])
        window["frames"]["a"].pop(1)
        with self.assertRaises(ValueError):
            window_frames(updates,events,window,5,210)

    def test_raw_replay(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            clock = dict(start_ns=NS,stop_ns=3*NS,qpc_hz=NS)
            def write(stem, value):
                (folder/(stem+".json")).write_text(json.dumps(value),encoding="utf8")
            rows,samples,matched = [],[],[]
            with (folder/"display.csv").open("w",encoding="utf8",newline="") as target:
                out = csv.writer(target)
                out.writerow("update present_ns display_ns swapchain present_qpc delay_ms duration_ms dropped mode interval kind".split())
                for i in range(5):
                    now = i*NS+1000
                    shown = now+2_000_000 if i!=2 else None
                    views = {"a":dict(submitted=now+10,data=i+1,sample=now-30,draw_ms=2.,sync_ms=1.)}
                    rows.append(dict(begin=now-10,end=now+20,targets=views))
                    samples.append(dict(sample=now-30,received=now-25,dequeued=now-18,end=now,data=i+1))
                    out.writerow((i,now,shown,123,now,2,8,shown is None,8,1,0))
                    if shown is not None:
                        matched.append([shown,i])
            write("clock",clock)
            write("samples",samples)
            write("updates",rows)
            write("matched",matched)
            write("resources",[])
            (folder/"tasks.csv").write_text(
                "begin_ns,end_ns,thread_ns,event\n950000000,1050000000,18300,10\n",encoding="utf8")
            score = dict(covered=True,fps=.5,unique=1,source=dict(produced=2,visible=1,missing=1),
                         display_interval_ns=dict(samples=2,p50=NS,p95=2*NS,p99=2*NS,maximum=2*NS))
            report = dict(clock=clock,external_verified=True,lost=0,dropped=1,long_tasks=1,
                          max_event_ns=100_000_000,sampled=2,settings=dict(profile="data16"),
                          devices={"a":{}},displays={"a.data":score},peaks={})
            stats,totals,ages = inspect_trace(folder,report)
            self.assertEqual(stats["a"]["submissions"],2)
            self.assertEqual(totals["max_event_ms"],100.)
            self.assertEqual(ages["a"],2*NS-970)
            with self.assertRaises(ValueError):
                validate_events(folder,rows,clock,matched[:-1])
            with self.assertRaises(ValueError):
                inspect_trace(folder,dict(report,long_tasks=0))
            with self.assertRaises(ValueError):
                inspect_trace(folder,dict(report,lost=1))
            rows[1]["begin"] += 11
            with self.assertRaises(ValueError):
                validate_events(folder,rows,clock,matched)


if __name__=="__main__":
    unittest.main()
