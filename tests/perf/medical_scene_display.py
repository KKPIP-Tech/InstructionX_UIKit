# -*- coding: utf-8 -*-
"""各区域独立核对内容、物理尺寸和实际显示，支持同窗及单视口的固定负载。"""

from argparse import ArgumentParser
from dataclasses import dataclass
import json
import os
from pathlib import Path
from time import perf_counter_ns as now
from uuid import uuid4

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit import ThemeManager
from tests.perf.medical_capture import Recorder, check_view, configuration, expose, observe, screen4k
from tests.perf.medical_display import NS, UHD, metrics, save, timeline
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

HEAVY = {"I01", "W01", "W02", "V01", "V02", "V05", "D02"}


@dataclass(eq=False)
class Region:
    """目标的实际绘制设备及内容读取器。普通控件须指定真正绘制像素的子控件。"""
    name: str
    view: QWidget
    read: object
    paints: tuple = ()

    def bind(self, scene):
        self.scene = scene
        self.last, self.serial = None, 0
        if self.paints:
            for widget in self.paints:
                scene.app.watches.setdefault(widget, []).append(self)
        else:
            self.view.set_submit_observer(self.rendered)

    def rendered(self, version, info):
        app = self.scene.app
        if app.rows is None:
            return
        if (version is None or info["failure"] or info["version"] != version
                or self.view._surface.painted != version):
            app.errors.append(self.name+" 绘制版本与视口不一致")
            return
        self.submit(dict(painted=version, upload=info["uploaded_bytes"], bytes=info["resident_bytes"]))

    def submit(self, device):
        app = self.scene.app
        data = self.read()
        if not self.view.isVisible() or not data:
            app.errors.append(self.name+" 未取得可核验的可见内容")
            return
        if data != self.last:
            self.serial += 1
            self.last = data
        app.submit(self.name, self.serial, state=data, input_id=self.scene.index, **device)
        self.scene.request_next()

    def verify(self, metadata):
        view = self.view
        size = (view.size()*view.devicePixelRatioF()).toTuple()
        if not view.isVisible() or size[0] < 1 or size[1] < 1 or (view if self.paints else view._surface).visibleRegion().isEmpty():
            raise RuntimeError(self.name+" 目标不可见")
        if self.paints:
            return dict(backend="QWidget", target_pixels=size, count=len(self.paints))
        return check_view(view, size, metadata)


class Application(Recorder):
    """直接观测委托所在的 viewport、普通 QWidget 或图像子表面。"""

    def _record(self, receiver, event):
        if self.current is not None and event.type() == QEvent.Paint and receiver in self.watches:
            self.painted.update(self.watches[receiver])
        if receiver is not self.window or event.type() != QEvent.UpdateRequest:
            return super()._record(receiver, event)
        self.painted.clear()
        return super()._record(receiver, event)

    def before_flush(self):
        for region in self.painted:
            region.submit(dict(paints=len(region.paints)))


class Scene:
    """按统一步号驱动真实的组件 API。区域版本仅由实际状态变化产生。"""

    def __init__(self, app, target):
        self.app, self.target = app, target
        self.window = QWidget()
        self.window.resize(app.output_screen.geometry().size())
        self.index = 0
        self.regions = {}
        self.inputs = []
        self.timer = QTimer(self.window)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update)
        self.app.watches = {}
        self.app.painted = set()
        self.records = {}

    def register(self, key, view, read, paints=()):
        if key in self.regions:
            raise ValueError("区域键重复")
        region = self.regions[key] = Region(key, view, read, tuple(paints))
        region.bind(self)
        self.records[key] = []

    def update(self):
        if self.index and now() >= self.until:
            self.timer.stop()
            return
        start = now()
        self.index += 1
        self.move(self.index)
        self.inputs.append([self.index, start, now()])
        if not self.timer.isActive():
            self.timer.start(500)

    def show(self):
        self.move(0)
        expose(self.window, self.app.output_screen)
        self.devices = {k: v.verify(self.app.config["platform"]) for k, v in self.regions.items()}
        if self.target in HEAVY and self.devices[self.target]["target_pixels"] != UHD:
            raise RuntimeError(self.target+" 主视口须占满物理 4K")

    def launch(self, origin, start, stop):
        self.inputs.clear()
        self.until = stop+NS//4
        self.update()

    def request_next(self):
        if self.app.rows is not None and self.timer.remainingTime() != 0:
            self.timer.start(0)

    def prepare(self):
        for key, region in self.regions.items():
            if region.verify(self.app.config["platform"]) != self.devices[key]:
                raise RuntimeError(key+" 视口或设备改变")

    def conclude(self):
        self.timer.stop()
        self.prepare()

    def close(self):
        self.timer.stop()
        self.app.watches.clear()
        self.app.painted.clear()
        for region in self.regions.values():
            if not region.paints:
                region.view.set_submit_observer(None)
        dispose(self.window)

    def measure(self, root, options):
        common = dict(**self.app.config, session_id=uuid4().hex, workload_id=self.target,
                      scenario=self.description, stimulus="固定可复现负载", parameters=self.parameters)
        root.mkdir(parents=True, exist_ok=False)
        save(root/"workload.json", dict(**common, devices=self.devices))
        for n in range(1, options.rounds+1):
            name = f"r{n}"
            duration = options.seconds*NS
            rows, events, base, maximum, finished, issues = observe(
                self.app, self.window, root/name, duration, prepare=self.prepare, launch=self.launch,
                conclude=self.conclude, warmup=options.warmup*NS)
            save(root/name/"inputs.json", self.inputs)
            for key in self.regions:
                device = self.devices[key]
                size = device["target_pixels"]
                start = base["start_ns"]
                first, visible = timeline(rows, events, key, start, start+duration)
                record = dict(**base, epoch=1, source_id=self.target, window_px=UHD, viewport_px=size, render_px=size,
                              max_app_task_ns=maximum, run_id=name, initial_version=first[1],
                              frames=[f for f in visible if f[0] < duration])
                self.records[key].append(record)
                mixed = len(self.regions) > 1
                doc = dict(**common, target=key, region_id=key+"-main", mode="mixed" if mixed else "single",
                           device=device, heavy_fullscreen=key in HEAVY and not mixed,
                           expected_viewport_px=size, runs=self.records[key])
                save(root/(key+".json"), doc)
                print(self.target, key, name, metrics(first, visible, duration), "最长事件毫秒", maximum/1e6,
                      "异常", issues[:3], flush=True)
            if issues:
                raise RuntimeError("存在未关联的更新，请检查实际显示轨迹")


def main():
    from tests.perf.medical_scenes import builders
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("targets", choices=sorted(builders), nargs="+")
    parser.add_argument("--metadata", type=Path, default=Path("temp/medical-platform.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--mpr-layout", choices=("grid", "linked", "axial"), default="linked")
    options = parser.parse_args()
    if not (1 <= options.seconds <= 600 and 1 <= options.rounds <= 30 and 1 <= options.warmup <= 30):
        parser.error("时长、轮次或预热不符合采集要求")
    app = Application([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    meta = json.loads(options.metadata.read_text(encoding="utf8"))
    meta.update(qt_widgets_rhi=os.getenv("QT_WIDGETS_RHI"))
    options.out.mkdir(parents=True, exist_ok=False)
    for key in options.targets:
        with checked_callbacks():
            # 上一顶层销毁后，Qt 可能重建 QScreen 的 Python 包装，逐场重新确认屏幕与配置。
            app.output_screen = screen4k(app)
            app.config = configuration(app, app.output_screen, meta)
            scene = Scene(app, key)
            scene.layout = options.mpr_layout
            try:
                builders[key](scene)
                scene.show()
                scene.measure(options.out/key, options)
            finally:
                scene.close()
                QTest.qWait(120)


if __name__ == "__main__":
    main()
