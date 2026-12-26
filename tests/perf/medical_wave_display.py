# -*- coding: utf-8 -*-
"""真实显示连续波形的同轮帧率、新鲜度和原始轨迹。Windows + PresentMon 3.3。"""

from argparse import ArgumentParser
import json
from pathlib import Path
from threading import Event, Thread, current_thread
from time import perf_counter_ns as now, sleep
from uuid import uuid4

import numpy as np
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from InstructionX_UIKit import ThemeManager, medical as m
from InstructionX_UIKit.medical.ecg import LEADS
from tests.perf.medical_capture import Recorder, check_view, configuration, expose, observe, screen4k
from tests.perf.medical_display import NS, UHD, first_display, metrics, save, timeline
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose

STEP = 10_000_000


class LaneSet:
    """同一原子块内的通道拥有相同的采集和入队时刻。逐次检查所有轨道的首尾序号。"""

    def __init__(self, app, target, parent, seconds):
        self.app, self.target = app, target
        self.view = (m.WaveformView if target == "W01" else m.EcgView)(parent, clock=self.clock)
        self.keys = LEADS if target == "W02" else tuple(f"C{i:02d}" for i in range(16))
        self.channels = tuple(m.Channel(k, "mV", .0005) for k in self.keys)
        x = np.arange(1000 * (seconds + 20))[:, None]
        self.values = np.rint(1400*np.sin(x*.017+np.arange(len(self.keys))[None, :]) +
                              200*np.cos(x*.131) + 100*np.sin(x*.255)).astype(np.int16)
        self.view.visible_range_changed.connect(self.changed)
        self.view.set_submit_observer(self.receive)
        self.frames, self.freshness = [], []

    def clock(self):
        # 记录接收函数进入环形缓冲区的时刻，不把生产线程的调度误差算成绘制延迟。
        t = now()
        if getattr(self, "pending", None) is not None and self.pending is current_thread():
            self.enqueued = t
        return t

    def changed(self, event):
        self.latest = event

    def receive(self, version, info):
        v = self.view
        if self.app.rows is None or not v.document:
            return
        blocks = v.document.blocks
        a, b = blocks[0].first_seq, blocks[-1].end_seq - 1
        span = v.visible_range
        lanes = v._plots
        if (v._surface.painted != version or version != info["version"] or info["failure"]
                or info["backend"] != "rhi" or v.viewing_mode != "live"
                or len(blocks) != 1000 or b-a != 9999 or self.latest["token"] != self.token
                or self.latest["span"] != span or span != (a*1_000_000, (b+1)*1_000_000)
                or {lane.name for lane in lanes} != set(self.keys)
                or any(lane.span != span or lane.rect.isEmpty() for lane in lanes)
                or self.latest["samples"] != dict.fromkeys(self.keys, (a, b))):
            self.app.errors.append(f"{self.target} 窗口内容与提交不一致")
        self.app.submit(self.target, b, first=a, blocks=len(blocks), span=span, samples=self.latest["samples"],
                        serial=version, uploaded=info["uploaded_bytes"], resident=info["resident_bytes"])

    def bind(self, epoch, fire):
        self.fire = fire
        self.token = m.SourceToken("continuous-" + self.target, epoch)
        self.arrivals = []
        self.push = self.view.bind_source(self.token, clock_map=m.ClockMap(10*NS, fire, 0),
                                          history_seconds=10, capacity=1000)
        self.view.set_window(10)
        for i in range(1000):
            self.accept(i)
        self.view._tick()

    def accept(self, i):
        block = m.SignalBlock(self.token, self.channels, self.values[10*i:10*i+10], 1000, 10*i, i*STEP)
        source = self.fire+(i-1000)*STEP+9_000_000
        self.pending = current_thread()
        self.enqueued = None
        try:
            if not self.push(block) or self.enqueued is None:
                raise RuntimeError("受控流数据未入队")
        finally:
            self.pending = None
        if i >= 1000:
            self.arrivals.append([block.end_seq-1, source, self.enqueued])

    def report(self, folder, common, size, result):
        rows, events, base, maximum, finished, issues = result
        key = self.target
        name = base["app_trace"].split("/")[0]
        start, duration = base["start_ns"], base["duration_ns"]
        stop = start + duration
        counters = self.view.stream_status()["counters"]
        if any(counters[k] for k in ("overflow", "missing", "rejected")):
            raise ValueError("连续流存在丢失")
        metadata = dict(**common, target=key, region_id=key+"-trace", channels=self.keys,
                        expected_viewport_px=size, device=check_view(self.view, size, common["platform"]))
        output = folder/key
        output.mkdir(exist_ok=True)
        record = dict(**base, epoch=self.token.epoch, source_id=self.token.source_id)
        for path in ("app_trace", "display_trace"):
            record[path] = "../"+record[path]
        save(output/(name+"-blocks.json"), dict(**metadata, **record, counters=counters, fire_ns=self.fire,
                                               sample_rate=1000, arrivals=self.arrivals))
        first, visible = timeline(rows, events, key, start, stop)
        data = first_display(first, visible, self.arrivals, start, stop)
        self.frames.append(dict(**record, window_px=UHD, viewport_px=size, render_px=size, max_app_task_ns=maximum,
                                run_id=name, initial_version=first[1], frames=[f for f in visible if f[0] < duration]))
        self.freshness.append(dict(**record, id=name, observed_until_ns=finished-start,
                                   clock_trace="../"+name+"/clock.json", clock_error_ns=1000,
                                   data=dict.fromkeys(self.keys, data)))
        save(output/"frames.json", dict(**metadata, runs=self.frames))
        save(output/"freshness.json", dict(**metadata, runs=self.freshness))
        delays = sorted(t-q for _, _, q, t in data if 0 <= q < duration)
        print(name, key, metrics(first, visible, duration), "入队到显示 P95 毫秒",
              delays[(95*len(delays)-1)//100]/1e6, "最长事件毫秒", maximum/1e6,
              "异常", issues[:3], flush=True)


def round_trip(app, window, streams, options, root, common, size, epoch):
    kill = Event()
    failures, workers = [], []

    def feed(fire):
        i = 1000
        try:
            while not kill.is_set():
                wait = fire+(i-999)*STEP-now()
                if wait > 0:
                    sleep(min(wait/NS, .01))
                    continue
                for stream in streams:
                    stream.accept(i)
                i += 1
        except Exception as error:
            failures.append(error)

    def prepare():
        for stream in streams:
            check_view(stream.view, size, common["platform"])

    def launch(origin, start, stop):
        fire = origin + 300_000_000
        for stream in streams:
            stream.bind(epoch, fire)
        worker = Thread(target=feed, args=(fire,))
        worker.start()
        workers.append(worker)

    def conclude():
        kill.set()
        for worker in workers:
            worker.join()
        if failures:
            raise failures[0]

    result = observe(app, window, root/f"r{epoch}", options.seconds*NS,
                     prepare=prepare, launch=launch, conclude=conclude)
    for stream in streams:
        stream.report(root, common, size, result)
    if result[-1]:
        raise RuntimeError("无法完整关联实际显示，保留本轮原始记录")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("W01", "W02", "both"), default="both")
    parser.add_argument("--metadata", type=Path, default=Path("temp/medical-platform.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    opts = parser.parse_args()
    if not 1 <= opts.seconds <= 600 or not 1 <= opts.rounds <= 30:
        parser.error("轮次或时长不在采集预算内")
    app = Recorder([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    screen = screen4k(app)
    mixed = opts.target == "both"
    meta = json.loads(opts.metadata.read_text(encoding="utf8"))
    common = dict(**configuration(app, screen, meta), session_id=uuid4().hex,
                  mode="mixed" if mixed else "single", heavy_fullscreen=not mixed,
                  workload_id="continuous-1k-10ms-10s", scenario="连续同步波形与真实显示",
                  stimulus="进程内生成的可复现测试波形，采样时基与本机 QPC 同源")
    opts.out.mkdir(parents=True, exist_ok=False)
    size = (3840, 1080) if mixed else UHD
    window = QWidget() if mixed else None
    keys = ("W01", "W02") if mixed else (opts.target,)
    streams = [LaneSet(app, name, window, opts.seconds) for name in keys]
    if mixed:
        width, height = screen.geometry().size().toTuple()
        for i, stream in enumerate(streams):
            stream.view.setGeometry(0, i*height//2, width, height//2)
    else:
        window = streams[0].view
    with checked_callbacks():
        try:
            expose(window, screen)
            for stream in streams:
                stream.bind(0, now())
            QTest.qWait(200)
            for epoch in range(1, opts.rounds+1):
                round_trip(app, window, streams, opts, opts.out, common, size, epoch)
        finally:
            for stream in streams:
                stream.view.set_submit_observer(None)
            dispose(window)


if __name__ == "__main__":
    main()
