# -*- coding: utf-8 -*-
"""独立图表场景的系统实显取证。只读取测试进程现有交换链，不改变系统设置。"""

from array import array
from contextlib import nullcontext
from math import ceil
import os
from time import perf_counter_ns as now

from PySide6.QtCore import QEventLoop, Qt, QTimer

from tests.perf.chart_display import gate, metrics, group_metrics
from tests.perf.chart_probes import ChartProbe
from tests.perf.media_capture import MediaRecorder, lost_events, save_tasks
from tests.perf.medical_display import NS, UHD, match, save
from tests.perf.presentmon_service import trace
from tests.perf.spatial_capture import Resources, capture


class ChartRecorder(MediaRecorder):
    """借用仓库既有主窗口更新和最外层事件计时逻辑。"""

    def before_flush(self):
        if self.scene and hasattr(self.scene,"flushed"):
            self.scene.flushed(self)


def record(app, scene, path, warmup, seconds, *, external=True):
    window = scene.window
    path.mkdir(parents=True,exist_ok=False)
    before = capture(window,path/"before.png")
    timers = []
    rows, issues, events, problems, raw = [], [], [], [], []
    app.slow, app.tasks, app.errors = [], array("Q"), []
    app.scene, app.window = scene, window
    devices = {}
    loop = QEventLoop()
    timer = QTimer(loop)
    timer.setSingleShot(True)
    timer.setTimerType(Qt.PreciseTimer)
    timer.timeout.connect(loop.quit)
    resources = Resources()
    resources.start()
    clock = dict(pid=os.getpid(),api=None,qpc_hz=None)
    try:
        for name,chart in scene.targets.items():
            probe = ChartProbe(app,name,chart)
            timers.append(probe)
            devices[name] = probe.info
        scene.probes = {p.name:p for p in timers}
        with trace() if external else nullcontext() as query:
            if query:
                clock.update(api=query.revision,qpc_hz=query.frequency)
            origin = now()
            start = origin+round(warmup*NS)
            stop = start+round(seconds*NS)
            clock.update(origin_ns=origin,start_ns=start,stop_ns=stop)
            app.rows = rows
            try:
                timer.start(ceil((warmup+seconds)*1000)+1000)
                scene.launch(origin,start,stop)
                loop.exec()
            finally:
                finished = now()
                app.rows = None
                scene.conclude()
                clock["end_ns"] = finished
            if finished < stop:
                issues.append("测量提前结束")
            if query:
                try:
                    query.finish(window, finished)
                except RuntimeError as error:
                    issues.append(str(error))
                raw = list(query.frames())
                events, problems = match(rows,raw,query.frequency,start,stop,path/"display.csv")
                issues.extend(problems)
            else:
                issues.append("未采集外部呈现事件")
    finally:
        samples = resources.finish()
        for probe in timers:
            probe.close()
        app.scene = app.window = None
    after = capture(window,path/"after.png")
    for shot in (before,after):
        if shot["physical"]!=UHD or shot["std"]<1 or shot["black"]>.99:
            issues.append("物理像素或客户区异常")
    if not window.isVisible() or window.isMinimized() or not window.windowHandle().isExposed():
        issues.append("窗口不可见")
    if resources.problem:
        issues.append(resources.problem)
    issues.extend(app.errors)
    if any(a[0]>=b[0] for a,b in zip(events,events[1:])):
        issues.append("外部显示时刻不单调")
        events = []
    maximum,count = save_tasks(app,path/"tasks.csv",start,stop)
    save(path/"updates.json",rows)
    save(path/"clock.json",clock)
    save(path/"slow.json",app.slow)
    save(path/"resources.json",samples)
    save(path/"samples.json",scene.samples)
    save(path/"matched.json",events)
    results = {}
    faults = list(scene.faults)
    if count:
        faults.append("存在至少 100 ms 的主线程长事件")
    for name in scene.targets:
        for field in scene.fields:
            key = name+"."+field
            score = metrics(events,rows,name,field,start,stop,source=scene.samples)
            results[key] = score
            if not score["covered"]:
                issues.append(key+" 实显未覆盖完整边界")
            faults.extend(key+" "+reason for reason in gate(score,high_rate=scene.high_rate(field)))
    groups = {}
    if len(scene.targets)>1:
        for field in scene.fields:
            score = group_metrics(events,rows,scene.targets,field,start,stop,source=scene.samples)
            groups[field] = score
            if score["mixed"] or score["invalid_group"]:
                faults.append(f"整窗 {field} 存在版本错配")
            faults.extend("整窗 "+field+" "+reason for reason in gate(score,high_rate=scene.high_rate(field)))
    dropped = sum(x[4] and start<=x[1]*NS//clock["qpc_hz"]<stop for x in raw)
    report = dict(clock=clock, max_event_ns=maximum, long_tasks=count, displays=results, groups=groups,
                  sampled=sum(start<=r["sample"]<stop for r in scene.samples),
                  dropped=dropped, issues=sorted(set(issues)), faults=sorted(set(faults)),
                  coverage_only=True, external_verified=False, settings=scene.settings,
                  ignored={p.name:p.ignored for p in timers},devices=devices,shots=[before,after],
                  peaks={k:max((r[k] for r in samples if r.get(k) is not None),default=None)
                         for k in set().union(*(r.keys() for r in samples))})
    save(path/"report.json",report)
    return report


def confirm(report, path, before, after):
    loss = lost_events(before,after,report["clock"])
    report["lost"] = loss
    if loss is None:
        report["issues"].append("没有可比对的系统丢失计数")
    elif loss:
        report["issues"].append(f"ETW 会话丢失 {loss} 条记录")
    report["external_verified"] = not report["issues"]
    save(path/"report.json",report)
