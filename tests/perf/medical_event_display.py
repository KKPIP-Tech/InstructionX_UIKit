# -*- coding: utf-8 -*-
"""物理 4K 窗口的逐事件首显测试，输入、内部提交与外部可见时刻分开记录。"""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter_ns as now
from uuid import uuid4

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit import ThemeManager
from tests.perf.medical_capture import configuration, expose, observe, screen4k
from tests.perf.medical_display import NS, UHD, save
from tests.perf.medical_event_trace import EventTrace
from tests.perf.medical_scene_display import Application, Region
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose


class InputRegion(Region):
    """只有当前目标实际绘制后才关联批次。重绘同一时隙没有新版本。"""

    def submit(self, evidence):
        s = self.scene
        slot = s.slot
        if slot is None:
            return
        if not self.view.isVisible():
            s.app.errors.append("目标不再可见")
            return
        painted = s.app.drawn
        if self.paints and not all(widget in painted for widget in self.paints):
            s.app.errors.append(f"第 {slot} 批未在同一窗口更新中重绘全部单元")
            return
        data = self.read()
        if not data or data == self.last and slot != self._seen:
            s.app.errors.append(f"第 {slot} 批没有可见变化")
            return
        self._seen = slot
        self.last = data
        s.app.submit(self.name, slot+1, state=data, slot=slot, **evidence)


class EventApplication(Application):
    def _record(self, receiver, event):
        if receiver is self.window and event.type() == QEvent.UpdateRequest:
            self.drawn = set()
        if self.current is not None and event.type() == QEvent.Paint and receiver in self.watches:
            self.drawn.add(receiver)
        return super()._record(receiver, event)


class Trial:
    def __init__(self, app, target, seconds):
        self.app, self.target = app, target
        self.window = QWidget()
        self.window.resize(app.output_screen.geometry().size())
        self.duration = seconds*NS
        self.slot = None
        self.serial = 0
        self.app.watches = {}
        self.app.groups = set()
        self.app.painted = set()
        self.app.drawn = set()
        self.timer = QTimer(self.window)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.runs = []

    def register(self, view, read, move, profile, period, keys, *, paints=(), parameters=None):
        self.keys = tuple(keys)
        self.profile, self.period = profile, period
        self.move = move
        self.parameters = parameters or {}
        self.region = InputRegion(self.target, view, read, tuple(paints))
        self.region._seen = None
        self.region.bind(self)

    def show(self):
        expose(self.window, self.app.output_screen)
        self.device = self.region.verify(self.app.config["platform"])
        if self.target in ("I01", "A03", "D02", "D03") and tuple(self.device["target_pixels"]) != UHD:
            raise ValueError("设备场景须占满物理 4K")
        self.prepare()

    def prepare(self):
        for widget in self.region.paints:
            if not widget.isVisible() or widget.visibleRegion().isEmpty():
                raise RuntimeError("存在不可见的目标")
        if self.region.verify(self.app.config["platform"]) != self.device:
            raise ValueError("设备或显示区域变化")

    def launch(self, origin, start, stop):
        self.clock = start
        self.slot = None
        self.position = -((start-origin)//self.period)
        self.region._seen = self.region.last = None
        self.trace = EventTrace(self.target, self.profile, self.keys, self.period, "lab", 1, self.duration)
        self.log = []
        self.tick()

    def tick(self):
        k = self.position
        due = self.clock+k*self.period
        delta = due-now()
        if delta > 0:
            self.timer.start((delta+999999)//1000000)
            return
        self.serial += 1
        self.slot = k if k >= 0 else None
        keys, arrival, ready = self.move(self.serial)
        self.log.append([k, self.serial, arrival, ready, now()])
        if k >= 0:
            self.trace.delivery(k, keys, arrival-self.clock, ready-self.clock)
        self.position += 1
        if self.position*self.period < self.duration:
            self.timer.start(max(0, (due+self.period-now()+999999)//1000000))

    def conclude(self):
        self.timer.stop()
        self.slot = None
        self.prepare()

    def measure(self, root, count):
        root.mkdir(parents=True, exist_ok=False)
        common = dict(**self.app.config, target=self.target, profile=self.profile, trial="normal",
                      session_id=uuid4().hex, parameters=self.parameters, period_ns=self.period,
                      region_id=self.target+"-main", keys=self.keys, device=self.device,
                      stimulus="测试进程按时隙交付完整输入，按真实绘制内容与系统首显关联")
        key = {k: v for k, v in common.items() if k != "session_id"}
        common["config_id"] = sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()
        for i in range(1, count+1):
            name = f"r{i}"
            rows, frames, base, maximum, end, issues = observe(
                self.app, self.window, root/name, self.duration, prepare=self.prepare,
                launch=self.launch, conclude=self.conclude)
            visible = self.trace.presentations(rows, frames, self.clock)
            issues = issues+self.trace.problems
            base["content_verified"] = not issues
            record = dict(**base, run_id=name, max_app_task_ns=maximum, source_id=self.trace.source,
                          epoch=self.trace.epoch, observed_until_ns=end-self.clock, issues=issues,
                          inputs=self.trace.inputs, presentations=visible)
            self.runs.append(record)
            save(root/name/"delivery.json", dict(columns=["slot", "serial", "arrival", "ready", "returned"],
                                                entries=self.log, problems=issues))
            save(root/"events.json", dict(**common, runs=self.runs))
            submitted = {(k, r): ready for _, k, r, _, ready in record["inputs"]}
            delays = sorted(row[0]-submitted[tuple(pair)] for row in visible for pair in row[-1])
            p95 = delays[(95*len(delays)-1)//100]/1e6 if delays else None
            print(self.target, name, "首显", len(delays), "/", len(submitted), "P95 毫秒", p95,
                  "最长事件毫秒", maximum/1e6, "异常", issues[:3], flush=True)
            if issues:
                raise RuntimeError("时隙或实际呈现证据不完整，已保留未通过记录")

    def close(self):
        self.timer.stop()
        self.app.watches.clear()
        self.app.painted.clear()
        self.app.groups.clear()
        self.app.drawn.clear()
        if (region := getattr(self, "region", None)) is not None and not region.paints:
            region.view.set_submit_observer(None)
        dispose(self.window)


def main():
    from tests.perf.medical_event_scenes import scenarios
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", choices=sorted(scenarios))
    parser.add_argument("--metadata", type=Path, default=Path("temp/medical-platform.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 600 or not 1 <= args.rounds <= 30:
        parser.error("时长或轮次超出采集范围")
    app = EventApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    args.out.mkdir(parents=True, exist_ok=False)
    for target in args.targets:
        with checked_callbacks():
            app.output_screen = screen4k(app)
            app.config = configuration(app, app.output_screen, json.loads(args.metadata.read_text(encoding="utf8")))
            trial = Trial(app, target, args.seconds)
            try:
                scenarios[target](trial)
                trial.show()
                trial.measure(args.out/target, args.rounds)
            finally:
                trial.close()
                QTest.qWait(100)


if __name__ == "__main__":
    main()
