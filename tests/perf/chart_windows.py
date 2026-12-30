# -*- coding: utf-8 -*-
"""A03 整窗取证。只移动本进程被动测试窗，不发送全局鼠标或键盘事件。"""

from time import perf_counter_ns as now

from PySide6.QtTest import QTest

from tests.perf.chart_wall_scene import Wall
from tests.perf.media_capture import MediaRecorder
from tests.perf.media_windows import CASES, Recorder, screens, snapshot
from tests.perf.medical_display import NS, save
from tests.perf.spatial_windows import geometry


def operation(key):
    name = key.removeprefix("A03_").replace("_", "-")
    if key != "A03_"+name.replace("-", "_") or name not in CASES:
        raise ValueError("请使用 A03_move、A03_left、A03_top_left、A03_cross 或 A03_maximize 等操作")
    return name


def placement(name, seconds, home, other):
    return geometry(name, seconds, home, other), name=="maximize" and bool(int(seconds*2)%2)


def check_frames(records, case, names):
    faults = []
    if not records:
        return ["未记录窗口操作中的绘制"]
    if any(not r["visible"] for r in records):
        faults.append("窗口不可见")
    if any(r["pixels"]!=r["expected"] for r in records):
        faults.append("图表物理像素不符")
    if len({tuple(r["rect"]) for r in records})<2:
        faults.append("没有不同窗口几何的绘制")
    if case=="maximize" and len({r["maximized"] for r in records})!=2:
        faults.append("缺少最大化或还原")
    if case=="cross" and (set(names)-{r["screen"] for r in records}
                          or len({r["dpr"] for r in records})<2):
        faults.append("未在两块不同密度屏幕上绘制")
    return faults


class WindowRecorder(Recorder):
    """两张图使用同一窗口交换链，每次同步呈现按整窗封闭。"""

    def submit(self, name, version, **evidence):
        if self.rows is not None and self.current is not None:
            if name in self.current["targets"] and self.current.get("geometry"):
                self.boundary()
            self.scene.note(name)
        MediaRecorder.submit(self,name,version,**evidence)


class WindowScene(Wall):
    def __init__(self,app,key,folder):
        case = operation(key)
        main, other = screens(app,case)
        super().__init__("A01","data16")
        self.app, self.case, self.folder = app, case, folder
        self.home = main.geometry()
        self.other = other.geometry() if case=="cross" else None
        self.names = [main.name()]+([other.name()] if case=="cross" else [])
        self.settings.update(key="A03", operation=case, profile="window", screens=self.names,
                             input="Qt 几何及窗口状态事件", audio="场景无音频，未测量系统声音")
        self.operations = []
        self.frames = {name:[] for name in self.targets}
        self.last = None

    def launch(self,origin,start,stop):
        self.start,self.stop = start,stop
        super().launch(origin,start,stop)

    def note(self,name):
        t = now()
        if self.start<=t<self.stop:
            w = self.window
            port = self.probes[name].port
            target = port.renderTarget()
            self.frames[name].append(dict(time=t,rect=w.geometry().getRect(),maximized=w.isMaximized(),
                visible=w.isVisible() and w.windowHandle().isExposed() and port.isVisible(),
                screen=w.screen().name(),dpr=w.devicePixelRatioF(),
                expected=(port.size()*port.devicePixelRatioF()).toTuple(),
                pixels=target.pixelSize().toTuple() if target is not None else None))

    def write(self,number,stamp):
        t = now()
        if self.start<=t<self.stop:
            rect,maximized = placement(self.case,(t-self.start)/NS,self.home,self.other)
            key = rect.getRect(),maximized
            if key!=self.last:
                self.last = key
                w = self.window
                with self.app.mutation():
                    if maximized:
                        w.showMaximized()
                    else:
                        if w.isMaximized():
                            w.showNormal()
                            self.app.boundary()
                        if w.geometry()!=rect:
                            w.setGeometry(rect)
                self.operations.append(dict(at=t,done=now(),requested=key,rect=w.geometry().getRect(),
                                            screen=w.screen().name(),dpr=w.devicePixelRatioF()))
        super().write(number,stamp)

    def restore(self):
        if self.window.isMaximized():
            self.window.showNormal()
        self.window.setGeometry(self.home)
        QTest.qWait(300)

    def conclude(self):
        super().conclude()
        self.restore()
        for name,records in self.frames.items():
            self.faults.extend(name+" "+s for s in check_frames(records,self.case,self.names))
        self.settings.update(operations=len(self.operations),frames={k:len(v) for k,v in self.frames.items()})
        save(self.folder/"window.json",dict(operations=self.operations,frames=self.frames))

    def positions(self,report):
        images = snapshot(self.window,self.app,self.case,self.folder)
        if not all(o["valid"] for o in images):
            report["faults"].append("窗口操作客户区抽查异常")
        self.restore()
