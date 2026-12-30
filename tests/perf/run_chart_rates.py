# -*- coding: utf-8 -*-
"""在同一个 4K 散点窗口切换测量与视角频率。两种版本独立取证，停流时不写数据。"""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from time import perf_counter_ns as now

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.perf.chart_space_scene import SpaceScene
from tests.perf.medical_display import NS, save


class Schedule:
    """回放基准时钟为每秒 90 次。前段每九次到达一个数据包，两段间留出停流观测。"""

    def __init__(self, seconds):
        self.seconds = seconds
        self.low_stop = 90*(2+seconds)+45
        self.switch = self.low_stop+135
        self.high_stop = self.switch+90*(1+seconds)+45

    def versions(self, tick):
        if tick <= self.low_stop:
            return tick//9, tick
        if self.switch < tick <= self.high_stop:
            return self.low_stop//9+tick-self.switch, None
        return None, None

    def channels(self, samples, writes):
        data, camera = [], []
        for s in samples:
            tick = s["data"]
            n, view = self.versions(tick)
            if view is not None:
                camera.append(s)
            if n and (view is None or tick%9==0):
                data.append(dict(sample=s["sample"],received=s["received"],data=n,merged=n not in writes))
        return data, camera

    def windows(self, origin):
        start = origin+2*NS
        switch = origin+self.switch*NS//90
        high = switch+NS
        return dict(low=(start,start+self.seconds*NS), high=(high,high+self.seconds*NS),
                    idle=(switch-NS,switch))


class Rates(SpaceScene):
    def __init__(self, seconds):
        super().__init__("J01","both")
        self.timeline = Schedule(seconds)
        self.writes = set()
        # 统一记录系统事件。下面按三个时间窗分别判定，禁止按整段平均。
        self.fields = ()
        self.settings.update(profile="rates",seconds=seconds,low_hz=10,camera_hz=90,high_hz=90)

    def consume(self,sample):
        tick = sample["data"]
        n,view = self.timeline.versions(tick)
        if n and n!=self.base:
            packet = self.samples[(tick-tick%9 if view else tick)-1]
            self.write(n,packet["sample"])
            self.writes.add(n)
            for probe in self.probes.values():
                probe.mark_data(n,packet["sample"],packet["received"])
        if view:
            sample["input"] = now()
            self.move(view)
            for probe in self.probes.values():
                probe.mark_view(view,sample["input"])


def evaluate(path, scene, report):
    from tests.perf.chart_display import fresh, gate, metrics

    rows = json.loads((path/"updates.json").read_text("utf8"))
    events = json.loads((path/"matched.json").read_text("utf8"))
    clock = report["clock"]
    source,views = scene.timeline.channels(scene.samples,scene.writes)
    save(path/"sources.json",dict(data=source,view=views))
    windows = scene.timeline.windows(clock["origin_ns"])
    report["windows"] = windows
    faults = report["faults"]
    for period,field,rate in [("low","data",10),("low","view",90),("high","data",90)]:
        lo,hi = windows[period]
        key = period+"."+field
        score = metrics(events,rows,"J01",field,lo,hi,source=source if field=="data" else views)
        report["displays"][key] = score
        if score["source"]["produced"]!=rate*scene.timeline.seconds or not score["covered"]:
            report["issues"].append(key+" 输入频率或实显边界不完整")
        faults.extend(key+" "+x for x in gate(score,high_rate=rate>10))
    shows,_ = fresh(events,rows,"J01","data")
    cameras,_ = fresh(events,rows,"J01","view")
    def count(seq,window):
        a,b = windows[window]
        return sum(a<=stamp<b for stamp,_ in seq)
    report["idle"] = dict(data=count(shows,"idle"),view=count(cameras,"idle"),
                          view_during_high=count(cameras,"high"))
    if any(report["idle"].values()):
        faults.append("静止区间出现新数据或新相机版本")
    # 每个实显时刻保留测量年龄，视角刷新不能把旧的测量时间戳重置。
    ages = []
    for stamp,i in events:
        r = rows[i]["targets"].get("J01")
        if r and r["data"] and not r["stale"]:
            ages.append([stamp,r["data"],r["view"],stamp-r["sample"]])
    if any(x[3]<0 for x in ages):
        faults.append("显示时刻早于采样")
    save(path/"age.json",ages)


def main():
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from InstructionX_UIKit.theme import ThemeManager
    from tests.perf.chart_capture import ChartRecorder,confirm,record
    from tests.perf.media_capture import session_count
    from tests.perf.medical_capture import expose,identity,screen4k
    from tests.perf.qt_window_check import checked_callbacks
    from tests.perf.spatial_capture import hardware

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds",type=int,default=6)
    parser.add_argument("--rounds",type=int,default=1)
    parser.add_argument("--enforce",action="store_true")
    args = parser.parse_args()
    if not (2<=args.seconds<=600 and 1<=args.rounds<=10):
        parser.error("两段各 2 至 600 秒，1 至 10 轮")
    app = ChartRecorder([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    info = identity()
    root = ROOT/"temp/performance"/info["source_sha"]/"chart-rates"/datetime.now().strftime("%y%m%d-%H%M%S-%f")
    root.mkdir(parents=True)
    print(root.relative_to(ROOT),flush=True)
    save(root/"environment.json",dict(info,command=sys.argv,hardware=hardware()))
    results = []
    before = session_count()
    try:
        for i in range(args.rounds):
            path = root/f"{i+1:02}"
            with checked_callbacks():
                scene = Rates(args.seconds)
                try:
                    expose(scene.window,screen4k(app))
                    QTest.qWait(220)
                    report = record(app,scene,path,2.,scene.timeline.high_stop/90-2.)
                    evaluate(path,scene,report)
                    results.append((path,report))
                    print(path.name,[(k,v["fps"]) for k,v in report["displays"].items()],
                          report["idle"],report["faults"],flush=True)
                finally:
                    scene.window.close()
                    scene.window.deleteLater()
                    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                    scene.probes = {}
                    scene.timer.scene = None
    finally:
        after = session_count()
        save(root/"collector.json",dict(before=before,after=after))
        for path,report in results:
            confirm(report,path,before,after)
            print(path.name,"可核验",report["external_verified"],report["issues"])
    if any(r["issues"] or args.enforce and r["faults"] for _,r in results):
        raise SystemExit(1)


if __name__=="__main__":
    main()
