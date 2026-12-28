# -*- coding: utf-8 -*-
"""L01 混合流的切页、恢复与释放。资源斜率和按目标的提交计数不能代替实际显示时序。"""

import argparse
from datetime import datetime
import gc
import json
from pathlib import Path
import sys
from time import perf_counter_ns as now
from weakref import ref

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shiboken6 import isValid

from InstructionX_UIKit.theme import ThemeManager
from tests.perf.chart_laboratory import Laboratory
from tests.perf.medical_display import NS, save

FIELDS = ("working_set","private_bytes","shared_bytes","dedicated_bytes",
          "threads","handles","gdi_objects","user_objects")


def statistics(rows,start):
    """排除预热段，按采样时刻线性拟合，字节、句柄与线程数保留原单位。"""
    stats = {}
    for k in FIELDS:
        valid = [(s["at_ns"],s[k]) for s in rows if s["at_ns"]>=start and s.get(k) is not None]
        if len(valid)<2:
            continue
        ticks,values = zip(*valid)
        dt = np.subtract(ticks,ticks[0])/(60*NS)
        if not dt[-1]:
            continue
        slope = np.polyfit(dt,values,1)[0]
        stats[k] = dict(count=len(valid),first=values[0],last=values[-1],peak=max(values),
                        minimum=min(values),per_minute=float(slope))
    return stats


def validate(lab):
    assert lab.counter>0 and lab.surface.camera.revision>0
    for view in lab.targets.values():
        assert view.data_status()["lastFrame"][0]==lab.counter
    expected = lab.matrix["values"]
    p = lab.plan.export_data()["series"][0]["data"]["values"]
    s = lab.surface.export_data()["series"][0]["data"]["values"]
    line = lab.profile.export_data()["series"][0]["data"]
    np.testing.assert_array_equal(p,expected)
    np.testing.assert_array_equal(s,expected)
    np.testing.assert_array_equal(line,lab.values)
    assert all(reading.evidence()["matches"] for reading in lab.readings)
    assert lab.surface._surface.stats["dataRevision"]==lab.surface._geometry_version


class Cycle:
    def __init__(self, lab):
        self.lab = lab
        self.targets = {}
        self.connections = []
        for key,chart in lab.targets.items():
            port = chart._surface if hasattr(chart,"_surface") else chart._viewport
            self.targets[key] = dict(submits=0,repeat=0,reverse=0,seen=0)
            connection = port.frameSubmitted.connect(lambda k=key:self.submit(k))
            self.connections.append((port,connection))
        self.samples = self.latest = self.replaced = 0
        self.maximum = 0
        self.restored = []
        self.origin = now()

    def submit(self,k):
        t = self.targets[k]
        v = self.lab.targets[k].data_status()["lastFrame"]
        if not v:
            return
        t["submits"] += 1
        t["repeat"] += int(v[0]==t["seen"])
        t["reverse"] += int(v[0]<t["seen"])
        t["seen"] = v[0]

    def tick(self):
        start = now()
        # 宿主每秒提供 60 个独立快照。落后的跳号单列，隐藏期间不产生输入。
        index = 1+(start-self.origin)*60//NS
        if index<=self.latest:
            return
        self.samples += 1
        self.replaced += index-self.latest-1
        self.latest = index
        self.lab.update(index,self.origin+(index-1)*NS//60,index)
        self.maximum = max(self.maximum,now()-start)

    def run(self,millis):
        loop = QEventLoop()
        tick = QTimer(loop)
        tick.setTimerType(Qt.PreciseTimer)
        tick.timeout.connect(self.tick)
        deadline = QTimer(loop)
        deadline.setSingleShot(True)
        deadline.setTimerType(Qt.PreciseTimer)
        deadline.timeout.connect(loop.quit)
        tick.start(8)
        deadline.start(millis)
        loop.exec()
        tick.stop()
        deadline.stop()
        QTest.qWait(100)
        validate(self.lab)
        for target in self.targets.values():
            assert target["seen"]==self.lab.counter and not target["reverse"],target

    def pause(self):
        lab = self.lab
        start = now()
        before = lab.counter
        lab.set_paused(True)
        lab.window.hide()
        QTest.qWait(90)
        draws = [t["submits"] for t in self.targets.values()]
        lab.update(self.latest+1,now(),self.latest+1)
        QTest.qWait(130)
        assert lab.counter==before and draws==[t["submits"] for t in self.targets.values()]
        lab.window.show()
        assert QTest.qWaitForWindowExposed(lab.window,4000)
        lab.set_paused(False)
        QTest.qWait(80)
        validate(lab)
        self.restored.append(dict(sequence=before,elapsed_ns=now()-start))
        self.origin += now()-start

    def finish(self):
        for port,connection in self.connections:
            port.frameSubmitted.disconnect(connection)
        self.connections = []
        return dict(targets=self.targets,snapshots=self.samples,skipped=self.replaced,
                    latest=self.latest,restores=self.restored,max_update_ns=self.maximum)


def cycle(app, seconds, switches, folder, number):
    from tests.perf.medical_capture import expose, screen4k
    from tests.perf.spatial_capture import capture
    from tests.perf.qt_frame_probe import device_info

    scene = Laboratory("both")
    w = scene.window
    watched = [ref(x) for x in (w,scene.timer,*scene.targets.values())]
    try:
        expose(w,screen4k(app))
        QTest.qWait(180)
        if number==1:
            save(folder/"devices.json",{k:device_info(chart._surface if hasattr(chart,"_surface")
                 else chart._viewport) for k,chart in scene.targets.items()})
        trace = Cycle(scene)
        try:
            for i in range(switches+1):
                if i:
                    trace.pause()
                trace.run(max(100,round(1000*seconds/(switches+1))))
        finally:
            result = trace.finish()
        if number==1 or number%20==0:
            shot = capture(w,folder/f"cycle-{number:03}.png")
            assert shot["physical"]==(3840,2160) and shot["std"]>=1 and shot["black"]<.99
            result["shot"] = shot
        assert result["snapshots"]+result["skipped"]==result["latest"]
    finally:
        scene.timer.scene = None
        w.close()
        w.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        app.processEvents()
        assert all(x() is None or not isValid(x()) for x in watched)
    return result,watched


def main():
    from tests.perf.medical_capture import identity
    from tests.perf.qt_window_check import checked_callbacks
    from tests.perf.run_realtime import process_sample
    from tests.perf.spatial_capture import hardware, Resources

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds",type=int,default=7200)
    parser.add_argument("--cycles",type=int,default=120)
    parser.add_argument("--switches",type=int,default=3)
    args = parser.parse_args()
    if not (1<=args.cycles<=2000 and args.cycles<=args.seconds<=86400 and 0<=args.switches<=12):
        parser.error("请为每轮至少留出一秒")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    info = identity()
    root = ROOT/"temp/performance"/info["source_sha"]/"chart-soak"/datetime.now().strftime("%y%m%d-%H%M%S-%f")
    root.mkdir(parents=True)
    print(root.relative_to(ROOT),flush=True)
    save(root/"environment.json",dict(info,command=sys.argv,settings=vars(args),hardware=hardware()))
    start = now()
    timeline = Resources()
    freed = []
    timeline.start()
    runs = []
    try:
        with checked_callbacks(), (root/"cycles.jsonl").open("x",encoding="utf8") as log:
            for i in range(1,args.cycles+1):
                record,watched = cycle(app,args.seconds/args.cycles,args.switches,root,i)
                gc.collect()
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                app.processEvents()
                record.update(cycle=i,wrappers=sum(x() is not None for x in watched),
                              after=dict(at_ns=now(),**process_sample()))
                freed.append(record["after"])
                runs.append(record)
                print(json.dumps(record,ensure_ascii=False),file=log,flush=True)
                print(i,"回放",record["snapshots"],"切页",len(record["restores"]),
                      "存留包装",record["wrappers"],"句柄",record["after"]["handles"],flush=True)
    finally:
        samples = timeline.finish()
        save(root/"resources.json",samples)
        end = now()
        warm = start+min(300*NS,(end-start)//10)
        report = dict(start=start,stop=end,warm=warm,cycles=len(runs),problem=timeline.problem,
                      live=statistics(samples,warm),after_close=statistics(freed,warm),
                      snapshots=sum(r["snapshots"] for r in runs),skipped=sum(r["skipped"] for r in runs),
                      restores=sum(len(r["restores"]) for r in runs),
                      max_wrappers=max((r["wrappers"] for r in runs),default=None))
        save(root/"report.json",report)
    assert not timeline.problem and report["cycles"]==args.cycles and end-start>=args.seconds*NS
    assert samples and "working_set" in report["live"]


if __name__=="__main__":
    main()
