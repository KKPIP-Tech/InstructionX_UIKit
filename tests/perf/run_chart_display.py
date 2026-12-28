# -*- coding: utf-8 -*-
"""图鉴和压力场景实显取证。示例 python tests/perf/run_chart_display.py scatter3D line --seconds 3"""

import argparse
from datetime import datetime
from pathlib import Path
import platform
import sys
from time import perf_counter_ns as now

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from PySide6 import __version__
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from InstructionX_UIKit.theme import ThemeManager
from demo.chart_lab.atlas.player import Player
from demo.chart_lab.cadence import PlaybackClock
from tests.perf.chart_capture import ChartRecorder, confirm, record
from tests.perf.media_capture import session_count
from tests.perf.medical_capture import identity, expose, screen4k
from tests.perf.medical_display import save
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.spatial_capture import hardware


class Gallery:
    fields = ("data",)

    def __init__(self,key,rate):
        player = self.player = Player(key)
        self.window = player.widget
        self.targets = {str(i):chart for i,chart in enumerate(player.views)}
        self.timer = PlaybackClock(self.window,rate)
        self.timer.tick.connect(self.tick)
        self.samples,self.faults = [],[]
        self.settings = dict(entry=key,rate=rate,profile="demo")

    def launch(self,origin,start,stop):
        self.timer.start()

    def conclude(self):
        self.timer.stop()

    def tick(self, elapsed):
        sample = now()
        p = self.player
        seq = p.sequence+1
        phase = p.number+elapsed*4
        config = p.source(phase)
        received = now()
        if not p._submit(config,seq,False):
            self.faults.append("演示帧未被接收")
            return
        p.number,p.sequence = phase,seq
        for probe in self.probes.values():
            probe.mark_data(seq,sample,received)
        self.samples.append(dict(data=seq,sample=sample,received=received,end=now(),phase=phase))

    def high_rate(self, field):
        return self.settings["rate"]>=60


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--profile",choices=["demo","data16","data90","source","view","both","window"],default="demo")
    parser.add_argument("--queued",action="store_true",help="等值面通道准备与直接入口分开记录")
    parser.add_argument("--labels",action="store_true")
    parser.add_argument("--pick",action="store_true")
    parser.add_argument("--position-patch",action="store_true")
    parser.add_argument("--rate",type=int,choices=[30,60],default=60)
    parser.add_argument("--seconds",type=float,default=3.)
    parser.add_argument("--warmup",type=float,default=1.2)
    parser.add_argument("--rounds",type=int,default=1)
    parser.add_argument("--dark",action="store_true")
    parser.add_argument("--diagnostic",action="store_true",help="跳过系统会话计数核对，仅定位问题")
    parser.add_argument("--enforce",action="store_true", help="任一计时项失败时以非零退出")
    args = parser.parse_args()
    if (args.queued and (args.profile in ("demo","window","view") or args.pick or args.labels or
                         args.position_patch or not set(args.keys)<={"K02","K05"})):
        parser.error("后台等值面需要 K02 或 K05 的数据工况，不能混用其他诊断")
    if not (0<args.seconds<=3600 and .1<=args.warmup<=60 and 1<=args.rounds<=50):
        parser.error("无效测量区间")
    return args


def main():
    args = options()
    if args.profile=="window":
        from tests.perf.chart_windows import WindowRecorder, WindowScene
        app = WindowRecorder([])
    else:
        app = ChartRecorder([])
    app.setQuitOnLastWindowClosed(False)
    if __version__!="6.12.0" or app.platformName()!="windows":
        raise RuntimeError("当前记录器要求 Windows 实窗和锁定的 PySide6 6.12.0")
    from demo.chart_lab.atlas.catalog import resolve
    keys = [resolve(k).key for k in args.keys] if args.profile=="demo" else args.keys
    if any(not k.isidentifier() and not k.isdigit() for k in keys) or len(keys)!=len(set(keys)):
        raise ValueError("条目标识须有效且不能重复")
    theme = ThemeManager.instance()
    theme.apply(app)
    if args.dark:
        theme.set_mode("dark")
    info, screen = identity(),screen4k(app)
    root = ROOT/"temp/performance"/info["source_sha"]/"realtime"/datetime.now().strftime("charts-%y%m%d-%H%M%S-%f")
    root.mkdir(parents=True)
    print(root.relative_to(ROOT),flush=True)
    save(root/"environment.json",dict(info, command=sys.argv, python=platform.python_version(),
        pyside=__version__,os=platform.platform(), screen=screen.name(), dpr=screen.devicePixelRatio(),
        refresh=screen.refreshRate(), logical=screen.geometry().size().toTuple(),
        passive=True, occlusion="未测量", gpu_usage="未采集",
        hardware=hardware() if not args.diagnostic else "诊断轮未采集"))
    reports = []
    before = {} if args.diagnostic else session_count()
    try:
        for n in range(1,args.rounds+1):
            for key in keys:
                folder = root/f"{n:02}-{key}"
                with checked_callbacks():
                    if args.profile=="demo":
                        scene = Gallery(key,args.rate)
                    elif args.profile=="window":
                        scene = WindowScene(app,key,folder)
                    elif args.queued:
                        from tests.perf.chart_space_scene import QueuedSurface
                        scene = QueuedSurface(key,args.profile)
                    elif key[:1] in ("J","K"):
                        from tests.perf.chart_space_scene import SpaceScene
                        scene = SpaceScene(key,args.profile,labels=args.labels,pick=args.pick,
                                           patch=args.position_patch)
                    else:
                        if args.labels or args.pick or args.position_patch:
                            raise ValueError("这三个附加诊断只用于三维负载")
                        from tests.perf.chart_flat_scene import chart_scene
                        scene = chart_scene(key,args.profile)
                    w = scene.window
                    try:
                        expose(w,screen4k(app))
                        QTest.qWait(220)
                        report = record(app,scene,folder,args.warmup,args.seconds)
                        if args.profile=="window":
                            scene.positions(report)
                        reports.append((folder,report))
                        detail = " ".join(f"{name} {score['fps']:.2f} FPS P95 "
                                          f"{(score['display_interval_ns']['p95'] or 0)/1e6:.2f} ms"
                                          for name,score in report["displays"].items())
                        print(folder.name,next(iter(report["devices"].values()))["device"],detail,
                              "丢弃",report["dropped"],"异常",report["issues"][:2],report["faults"][:1],flush=True)
                    finally:
                        w.close()
                        w.deleteLater()
                        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                        scene.probes = {}
                        if hasattr(scene.timer,"scene"):
                            scene.timer.scene = None
    finally:
        after = {} if args.diagnostic else session_count()
        save(root/"collector.json",dict(before=before,after=after))
        for folder, report in reports:
            confirm(report,folder,before,after)
        print("外部时序可核验",sum(r["external_verified"] for _,r in reports),"/",len(reports),flush=True)
    if args.enforce and any(r["issues"] or r["faults"] for _,r in reports):
        raise SystemExit(1)


if __name__=="__main__":
    main()
