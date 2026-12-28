# -*- coding: utf-8 -*-
"""B02、B04 每轮独立进程首载，记录首幅正确可交互呈现与进程峰值。"""

from time import perf_counter_ns as now
ENTRY = now()

import argparse
import ctypes
from datetime import datetime
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def peak_bytes():
    """当前进程的 Windows 工作集峰值，包含输入生成期间的瞬时分配。"""
    from ctypes import wintypes as wt
    class Counters(ctypes.Structure):
        _fields_ = [("cb",wt.DWORD),("faults",wt.DWORD),("peak",ctypes.c_size_t),
                    ("reserved",ctypes.c_size_t*7)]
    query = ctypes.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
    query.argtypes = [wt.HANDLE,ctypes.POINTER(Counters),wt.DWORD]
    query.restype = wt.BOOL
    row = Counters()
    row.cb = ctypes.sizeof(row)
    if not query(wt.HANDLE(-1),ctypes.byref(row),row.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(row.peak)


def first_content(events, rows, begin, end):
    """只接受与本次正确拾取、尖峰及断段关联的显示事件。"""
    for displayed,index in events:
        if begin <= displayed <= end:
            evidence = rows[index]["targets"].get("line")
            if evidence and evidence["valid"] and evidence["submitted"] <= displayed:
                return displayed,index
    return None,None


def check_geometry(v,center):
    import numpy as np
    p = v.primary_coord().map_point(center,1.98)
    hit = v.item_at(p)
    m = v._viewport._line_views[0]
    x,y = m._screen_geometry
    valid = np.isfinite(y)
    peak = bool(((np.abs(x-p.x()) < .01) & (np.abs(y-p.y()) < .01)).any())
    slots = np.flatnonzero(~valid)
    gap = bool(len(slots) and len(m._paths)==2 and 0<slots[0] and slots[-1]<len(y)-1)
    source = hit.get("dataIndex") if hit else None
    return dict(valid=bool(peak and gap and source==center and hit["value"]==1.98),
                peak=peak, gap=gap, source=source, logical=p.toTuple(), points=len(y),
                paths=len(m._paths),color=m._color.getRgb()[:3])


def peak_ink(image,logical,dpr,rgb):
    import numpy as np
    x,y = [round(t*dpr) for t in logical]
    patch = image.copy(x-5,y-4,11,15).convertToFormat(image.Format.Format_RGBA8888)
    samples = np.frombuffer(patch.constBits(),np.uint8).reshape(-1,4)[:,:3]
    return int(np.count_nonzero(np.max(np.abs(samples-rgb),axis=1)<35))


def cold(key, folder, launch):
    from PySide6 import __version__
    from PySide6.QtCore import QEvent,Qt
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    from InstructionX_UIKit.theme import ThemeManager
    from InstructionX_UIKit.charts import ChartWidget
    from tests.perf.qt_workspace import passive
    from tests.perf.qt_frame_probe import device_info
    from tests.perf.qt_window_check import checked_callbacks
    from tests.perf.medical_capture import Recorder,screen4k
    from tests.perf.native_screen import read_window_client
    from tests.perf.medical_display import save, match, UHD
    from tests.perf.chart_flat_scene import LargeLine
    from tests.perf.presentmon_service import trace
    if __version__!="6.12.0":
        raise RuntimeError("需要锁定版本")
    timeline = dict(launch=launch,entry=ENTRY,imports=now())
    class FirstWindow(Recorder):
        """首幅提交可能在顶层 QWindow 的 Expose 事件内。用事件边界而非相邻时间匹配。"""

        def _record(self, receiver, event):
            window = self.window
            target = receiver is window or (window is not None and receiver is window.windowHandle())
            if (self.current is not None or not target
                    or event.type() not in (QEvent.Expose,QEvent.UpdateRequest,QEvent.Resize)):
                return QApplication.notify(self,receiver,event)
            row = self.current = dict(begin=now(), event=event.type().name,targets={})
            try:
                return QApplication.notify(self,receiver,event)
            finally:
                row["end"] = now()
                self.rows.append(row)
                self.current = None

        def submit(self, name, version, **evidence):
            previous = self.current["targets"].get(name)
            if previous is not None:
                previous.setdefault("extra",[]).append(dict(submitted=now(),**evidence))
                if not evidence["valid"] or previous["logical"]!=evidence["logical"]:
                    previous["valid"] = False
                return
            super().submit(name,version,**evidence)

    app = FirstWindow([])
    if app.platformName()!="windows":
        raise RuntimeError("需要 Windows 实窗")
    screen = screen4k(app)
    ThemeManager.instance().apply(app)
    folder.mkdir(parents=True,exist_ok=False)
    issues,rows,unpaired = [],[],[]
    app.errors = []
    app.start_ns,app.end_ns,app.maximum = launch,launch+60_000_000_000,0
    timeline["application"] = now()
    with checked_callbacks(),trace() as query:
        timeline["input"] = now()
        data = LargeLine(key)
        timeline["values"] = now()
        w = ChartWidget()
        timeline["widget"] = now()
        passive(w)
        w.setWindowFlag(Qt.FramelessWindowHint)
        w.setWindowFlag(Qt.WindowStaysOnBottomHint)
        w.setScreen(screen)
        w.setGeometry(screen.geometry())
        timeline["geometry"] = now()
        w.set_option(data.option())
        w.anim.set_progress(1.)
        timeline["option"] = now()
        app.window = w
        def submitted():
            if app.rows is None:
                return
            result = check_geometry(w,data.center)
            if app.current is None:
                unpaired.append(dict(time=now(),**result))
            else:
                app.submit("line",1,**result)
        conn = w._viewport.frameSubmitted.connect(submitted)
        app.rows = rows
        try:
            w.show()
            if not QTest.qWaitForWindowExposed(w,5000):
                raise RuntimeError("大图窗口未显示")
            timeline["exposed"] = now()
            # 正式区间只观察首帧和可实际操作的十字线。每步都改变游标位置。
            for dx in (0,1,-1,2,-2):
                QTest.qWait(24)
                if not w.set_cursor(data.center+dx):
                    raise RuntimeError("首载后无法移动游标")
            QTest.qWait(70)
            timeline["stop"] = now()
        finally:
            app.rows = None
            w._viewport.frameSubmitted.disconnect(conn)
        peak = peak_bytes()
        device = device_info(w._viewport)
        proof = check_geometry(w,data.center)
        image = read_window_client(w)
        if image.isNull() or not image.save(str(folder/"first.png")):
            raise RuntimeError("首载图像不可用")
        dpr = w.devicePixelRatioF()
        proof["ink"] = peak_ink(image,proof["logical"],dpr,proof["color"])
        if (image.size().toTuple()!=UHD or device["target_pixels"]!=UHD
                or device["backend"]!="canvas-widget" or not proof["valid"] or not proof["ink"]):
            issues.append("尖峰、缺口、命中、图形后端或物理尺寸错误")
        try:
            query.finish(w,timeline["stop"])
        except RuntimeError as exc:
            issues.append(str(exc))
        raw = list(query.frames())
        # 初次窗口挂载会有离屏纹理准备。无 Present 的预备 Expose 单列，绝不计作首幅。
        presents = [row[1]*1_000_000_000//query.frequency for row in raw]
        first_present = min(presents,default=0)
        for row in rows:
            if row["event"]=="Expose" and row["end"]<first_present and row["targets"]:
                row["preparation"],row["targets"] = row["targets"],{}
        events,problems = match(rows,raw,query.frequency,timeline["input"],
                                timeline["stop"],folder/"display.csv")
        issues.extend(problems+app.errors)
        save(folder/"updates.json",dict(rows=rows,unpaired=unpaired,events=events))
        first, index = first_content(events,rows,timeline["input"],timeline["stop"])
        if first is None:
            issues.append("未观测到包含正确读数的首幅呈现")
        if unpaired:
            issues.append("存在无法关联的窗口外提交")
        save(folder/"report.json",dict(key=key,clock=dict(start_ns=launch,stop_ns=timeline["stop"],
             qpc_hz=query.frequency),timeline=timeline,device=device,peak_working_set=peak,proof=proof,
             dpr=dpr,screen=screen.name(),hz=screen.refreshRate(),pyside=__version__,settings=data.settings,
             preparation=sum("preparation" in row for row in rows), first_present_ns=first_present,
             first_ns=first,target_update=index,load_ns=first-timeline["input"] if first else None,
             first_interactive_ns=first-launch if first else None,issues=issues,external_verified=False))
        w.close()


def main():
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds",type=int,default=5)
    parser.add_argument("--child",choices=("B02","B04"))
    parser.add_argument("--output",type=Path)
    parser.add_argument("--launch",type=int)
    args = parser.parse_args()
    if args.child:
        cold(args.child,args.output,args.launch)
        return
    if not 1<=args.rounds<=20:
        parser.error("轮数应在 1 到 20 内")
    from tests.perf.medical_capture import identity
    from tests.perf.medical_display import save
    from tests.perf.media_capture import session_count, lost_events
    from tests.perf.spatial_capture import hardware
    base = identity()
    root = ROOT/"temp/performance"/base["source_sha"]/"realtime"/datetime.now().strftime("charts-cold-%y%m%d-%H%M%S-%f")
    root.mkdir(parents=True)
    print(root.relative_to(ROOT),flush=True)
    save(root/"environment.json",dict(base,hardware=hardware(),passive=True,command=sys.argv))
    before = session_count()
    for n in range(1,args.rounds+1):
        for key in ("B02","B04"):
            path = root/f"{n:02}-{key}"
            cmd = [sys.executable,"-X","faulthandler",__file__,"--child",key,"--output",str(path)]
            subprocess.run(cmd+["--launch",str(now())],check=True,timeout=60)
            report = json.loads((path/"report.json").read_text("utf8"))
            print(path.name,report["first_interactive_ns"],report["load_ns"],
                  report["peak_working_set"],report["issues"],flush=True)
    after = session_count()
    save(root/"collector.json",dict(before=before,after=after))
    for path in root.glob("*/report.json"):
        r = json.loads(path.read_text("utf8"))
        r["lost"] = lost_events(before,after,r["clock"])
        r["external_verified"] = not r["issues"] and r["lost"]==0
        save(path,r)


if __name__=="__main__":
    main()
