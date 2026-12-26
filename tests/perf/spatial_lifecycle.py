# -*- coding: utf-8 -*-
"""真实视口生命周期和长期混合流。固定节拍回放与逐帧放行分别计时。"""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import replace
from math import ceil, sin
from pathlib import Path
from threading import Event
from time import perf_counter_ns as now, sleep
import gc
import sys
from uuid import uuid4
import weakref

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import FrameMeta, RuntimePolicy, SpatialEvent, SpatialFrame
from tests.perf.medical_capture import expose, screen4k
from tests.perf.medical_display import NS, UHD, save
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import Recorder, Resources, capture, device, environment
from tests.perf.spatial_freshness import MS, periods, table
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_journal import Journal, analyze, stability
from tests.perf.qt_frame_probe import EventStats
from tests.perf.spatial_stream import Stream, dynamic_scene, position, scan_ring


def wait(check, seconds=3.):
    deadline = now()+round(seconds*NS)
    while now() < deadline:
        QApplication.processEvents()
        if check():
            return True
        sleep(.002)
    raise RuntimeError("视口未在时限内完成状态切换")


def setup(screen, blocks, mode):
    v = SpatialView()
    v.set_runtime_policy(RuntimePolicy(mode=mode, synchronized=True, history=4096))
    v.set_config(point_size=2, color_mode="height", height_range=(0., 4.))
    for layer in ("axes", "ground", "legend", "scale"):
        v.set_layer_visible(layer, True)
    v.set_scene(dynamic_scene(FrameMeta(source="lifetime", session=uuid4().hex), blocks, robot=True))
    # Qt 在上一个顶层窗口销毁时可能同时替换 QScreen 的 Python 包装。
    # 重新枚举并核对实屏身份，禁止持有已销毁的对象或静默切换显示器。
    target = screen4k(QApplication.instance())
    if target.name() != screen:
        raise RuntimeError("生命周期测试显示器发生变化")
    expose(v, target)
    return v


def stamp(v, seq, stamp_ns, scans):
    return SpatialFrame(replace(v.scene.meta, sequence=seq, received_at=now()/NS), stamp_ns, v.scene.revision,
                        pose=position(seq/30), scans=(scans[seq % len(scans)],))


def one_window(screen, blocks, scans, cycles, rows, number):
    v = setup(screen, blocks, "simulation")
    surface = v._surface
    vref, sref = weakref.ref(v), weakref.ref(surface)
    inbox = v.open_inbox()
    first = now()
    assert inbox.publish(stamp(v, 1, first, scans))
    wait(lambda: (v.diagnostics()["last_submission"] or {}).get("pose_ns") == first)
    initial = device(v)
    assert initial["target_pixels"] == UHD
    assert v.backend == "rhi"
    for i in range(cycles):
        v.hide()
        wait(lambda: not v.diagnostics()["active"])
        assert not v._page_timer.isActive() and not v._timer.isActive()
        previous = v.diagnostics()["frames"]
        for n in range(6):
            seq = 2+6*i+n
            t = now()
            assert inbox.publish(stamp(v, seq, t, scans))
        QTest.qWait(20)
        assert previous == v.diagnostics()["frames"]
        moment = now()
        v.show()
        wait(lambda: (v.diagnostics()["last_submission"] or {}).get("pose_ns") == t)
        d = v.diagnostics()
        assert d["last_submission"]["physical"] == UHD and not d["failure"]
        assert d["last_submission"]["sequence"] == seq
        assert d["inbox"]["frames"] == 0 and d["inbox"]["superseded"] >= (i+1)*5
        rows.append(dict(window=number, cycle=i, hidden_at_ns=moment, resumed_ns=now(), frames=d["frames"],
                         sequence=seq, generation=d["generation"], resident_bytes=d["resident_bytes"]))
    obsolete = stamp(v, 6*cycles+2, now(), scans)
    dispose(v)
    assert not isValid(v) and not isValid(surface)
    assert inbox.status()["closed"] and not inbox.publish(obsolete)
    return vref, sref


def lifecycle(screen, blocks, scans, folder, count, cycles):
    rows = []
    probes = []
    for index in range(count):
        n = cycles//count+int(index < cycles % count)
        probes.extend(one_window(screen, blocks, scans, n, rows, index))
        if index % 10 == 9:
            print(f"[生命周期] 已创建销毁 {index+1} 次，显隐恢复 {len(rows)} 次", flush=True)
    QTest.qWait(120)
    # 循环收集只发生在生命周期核验结束后，不参与帧率测量。
    gc.collect()
    retained = sum(ref() is not None for ref in probes)
    table(folder/"lifecycle.csv", rows)
    return dict(windows=count, restored=len(rows), retained_wrappers=retained,
                restore=periods([r["resumed_ns"]-r["hidden_at_ns"] for r in rows]),
                passed=count >= 50 and len(rows) >= 100 and retained == 0)

class PacedStream(Stream):
    """固定每秒三十条或等待每个有效序号独立完成一次绘制。"""

    def __init__(self, *args, gated):
        super().__init__(*args)
        self.gated = gated
        self.permit = Event()
        self.expected = 0
        self.complete = 0

    def acknowledge(self, sequence):
        if self.gated and self.expected and self.expected == sequence:
            self.complete = sequence
            self.permit.set()

    def finish(self):
        self.stop_request.set()
        self.permit.set()
        super().finish()

    def produce(self):
        seq = alert = 0
        while not self.stop_request.is_set():
            due = self.start_ns if self.gated else self.start_ns+seq*NS//30
            if due >= self.stop_ns:
                break
            delay = due-now()
            if delay > 0:
                sleep(delay/NS)
            if self.stop_request.is_set():
                break
            stamp_ns = now() if self.gated else due
            if stamp_ns >= self.stop_ns:
                break
            seq += 1
            self.permit.clear()
            self.expected = seq
            entry = dict(sequence=seq, sample_ns=stamp_ns, source_start_ns=now(), scan=120000)
            if (seq-1) % 30 == 0:
                alert += 1
                event = SpatialEvent(*self.scene.scope[:3], alert, "alert", {"sample_ns": stamp_ns})
                if not self.inbox.publish(event):
                    raise RuntimeError("告警未能发布")
                entry["alert"] = alert
            received = now()
            meta = replace(self.scene.meta, sequence=seq, received_at=received/NS)
            frame = SpatialFrame(meta, stamp_ns, self.scene.revision, pose=position(seq/30),
                                 scans=(self.scans[seq % len(self.scans)],),
                                 joint_values={f"joint{i}": sin(.1*seq+i*.3) for i in range(11)})
            ok = self.inbox.publish(frame)
            self.log.append(dict(entry, published=ok, published_ns=now(), received_ns=received, revision=self.revision))
            if not ok:
                raise RuntimeError("遥测未能发布")
            if self.gated and not self.permit.wait(3):
                raise RuntimeError("等待对应的绘制超时")


class Monitor:
    """每秒记录 Qt 诊断，单独记录每次绘制的源序号，避免测试日志占满内存。"""

    def __init__(self, v, stream, folder, start, stop):
        self.view = v
        self.start_ns = start
        self.stop_ns = stop
        self.stream = stream
        self.home = v.camera
        self.previous = 0
        self.sample = QTimer(v)
        self.sample.timeout.connect(self.probe)
        self.sample.setTimerType(Qt.PreciseTimer)
        self.motion = QTimer(v)
        self.motion.timeout.connect(self.move)
        self.motion.setTimerType(Qt.PreciseTimer)
        self.source = stream.log = Journal(folder/"producer.csv",
                "tick sample_ns source_start_ns received_ns delay_ns scan delta loop alert published_ns published "
                "sequence revision scan_ns")
        self.alerts = stream.delivered = Journal(folder/"alerts.csv", "sequence kind source_ns received_ns scope")
        self.frames = Journal(folder/"paint.csv", "sequence pose_ns scan_ns start_ns recorded_ns submitted_ns "
                          "revision camera_revision generation")
        self.state = Journal(folder/"state.csv", "stamp_ns sequences frames history timers frame_queue event_queue "
                               "delta_queue superseded resident_bytes resident_blocks active_callbacks")
        self.next_report = start+60*NS

    def start(self):
        self.view.event_received.connect(self.stream.receive)
        self.view.frame_submitted.connect(self.paint)
        self.sample.start(1000)
        if not isinstance(self.stream, PacedStream):
            self.motion.start(16)
        self.stream.start()

    def move(self):
        seconds = (now()-self.start_ns)/NS
        self.view.set_camera(self.home.orbit(seconds*57, 85*sin(seconds*.32)))

    def probe(self):
        stamp = now()
        if self.stream.problem:
            raise RuntimeError(self.stream.problem)
        d = self.view.diagnostics()
        queue = d["inbox"]
        assert d["active"] and not d["failure"] and not d["resync"] and d["history"] <= 4096
        assert not d["rejected"] and not queue["overflow"] and queue["frames"] <= 1
        timers = self.view.findChildren(QTimer)
        self.state.append(dict(stamp_ns=stamp, sequences=self.previous, frames=d["frames"], history=d["history"],
                               timers=len(timers), active_callbacks=sum(t.isActive() for t in timers),
                               frame_queue=queue["frames"], event_queue=queue["events"], delta_queue=queue["deltas"],
                               superseded=queue["superseded"], resident_bytes=d["resident_bytes"],
                               resident_blocks=d["resident_blocks"]))
        if stamp >= self.next_report:
            print(f"[进行中] {(stamp-self.start_ns)/NS:.1f} 秒，序号 {self.previous}，历史 {d['history']}，"
                  f"告警 {self.alerts.count}，提交 {d['frames']}", flush=True)
            self.next_report += 60*NS

    def paint(self, pair):
        d = self.view.diagnostics()["last_submission"]
        if d["sequence"] is None:
            return
        assert (d["version"], d["submitted_ns"]) == pair
        assert d["physical"] == UHD and d["scope"] == self.stream.scene.scope
        assert d["sequence"] >= self.previous
        self.previous = d["sequence"]
        self.frames.append({k: d[k] for k in self.frames.names})
        if isinstance(self.stream, PacedStream):
            self.stream.acknowledge(self.previous)

    def close(self):
        self.sample.stop()
        self.motion.stop()
        self.stream.finish()
        try:
            self.view.drain_inbox()
            QTest.qWait(200)
            self.probe()
        finally:
            self.view.event_received.disconnect(self.stream.receive)
            self.view.frame_submitted.disconnect(self.paint)
            for journal in (self.source, self.alerts, self.frames, self.state):
                journal.close()

    def report(self):
        report = analyze(self.source, self.frames, self.alerts, self.start_ns, self.stop_ns)
        issues = report["issues"]
        if self.stream.problem:
            issues.append(self.stream.problem)
        states = list(self.state.read())
        report["buffers"] = metrics = {}
        for k in ("timers", "active_callbacks", "resident_blocks", "resident_bytes", "history",
                  "delta_queue", "frame_queue", "event_queue", "superseded"):
            values = [int(row[k]) for row in states]
            metrics[k] = dict(first=values[0], peak=max(values), last=values[-1])
        if self.previous != report["last"]:
            issues.append("未绘制流末帧")
        if metrics["timers"]["last"] > metrics["timers"]["first"]:
            issues.append("定时器数量增加")
        if metrics["resident_blocks"]["last"] > metrics["resident_blocks"]["first"]:
            issues.append("驻留块数量增加")
        if isinstance(self.stream, PacedStream):
            if self.stream.gated:
                if report["combined_or_missing"]:
                    issues.append("逐帧放行出现丢帧")
            elif (report["issued"] != ceil((self.stop_ns-self.start_ns)*30/NS)
                  or report["receive_to_recorded"].get("p95_ms", float("inf")) > 100):
                issues.append("固定频率回放未达到三十赫兹或接收至绘制超期")
        elif report["issued"] != ceil((self.stop_ns-self.start_ns)*100/NS):
            issues.append("混合流输入缺失")
        return report


def continuous(app, screen, blocks, scans, folder, case, seconds):
    view = setup(screen, blocks, "playback" if case != "soak" else "simulation")
    summary = dict(device=device(view), before=capture(view, folder/"before.png"))
    QTest.qWait(300)
    start = now()+500*MS
    stop = start+round(seconds*NS)
    params = view.open_inbox(), view.scene, scans, start, stop
    stream = Stream(*params) if case == "soak" else PacedStream(*params, gated=case == "gated")
    monitor = Monitor(view, stream, folder, start, stop)
    resources = Resources()
    loop = QEventLoop()
    end = QTimer(view)
    end.setSingleShot(True)
    end.setTimerType(Qt.PreciseTimer)
    end.timeout.connect(loop.quit)
    profile = EventStats()
    resources.start()
    monitor.start()
    try:
        end.start(max(1, ceil((stop-now())/MS))+500)
        app.profiler = profile
        loop.exec()
        finished = now()
    finally:
        app.profiler = None
        end.stop()
        try:
            monitor.close()
        finally:
            rows = resources.finish()
            table(folder/"resources.csv", rows)
            save(folder/"slow.json", dict(events=profile.events, longest_ms=profile.longest))
    summary.update(start_ns=start, stop_ns=stop, end_ns=finished, seconds=seconds, max_event_ms=profile.longest,
                   after=capture(view, folder/"after.png"), inbox=stream.inbox.status(), resources=stability(rows, start, stop))
    dispose(view)
    assert not isValid(view) and stream.inbox.status()["closed"]
    summary.update(monitor.report())
    issues = summary["issues"]
    if resources.problem:
        issues.append(resources.problem)
    if finished < stop:
        issues.append("观测提前结束")
    if profile.longest >= 100:
        issues.append("出现百毫秒事件")
    if any(summary[k]["std"] < 1 or summary[k]["black"] >= .99 for k in ("before", "after")):
        issues.append("空白或黑帧")
    if case == "soak":
        bounds = {"handles": 8, "threads": 1, "gdi_objects": 2, "user_objects": 2, "working_set": 64 << 20,
                  "private_bytes": 64 << 20, "dedicated_bytes": 64 << 20, "shared_bytes": 64 << 20}
        summary["review_thresholds"] = bounds
        for key, value in bounds.items():
            delta = summary["resources"]["metrics"][key]["delta"]
            if delta is None or delta > value:
                issues.append(key+" 采样缺失或增长须复核")
    summary["passed"] = not issues and seconds >= (3600 if case == "soak" else 600)
    return summary


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="+", choices=("lifecycle", "replay", "gated", "soak"))
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--windows", type=int, default=50)
    parser.add_argument("--cycles", type=int, default=100)
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence"))
    args = parser.parse_args()
    if not 0 < args.windows <= args.cycles or (args.seconds is not None and args.seconds < 1):
        parser.error("至少一秒、一个视口且每个视口至少一次显隐")
    app = Recorder.instance() or Recorder([])
    if app.platformName() in ("offscreen", "minimal"):
        raise RuntimeError("需在真实桌面运行")
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode(args.theme)
    screen = screen4k(app)
    source = Inputs("S1", limit=args.limit)
    blocks, digest = source.static()
    scans = scan_ring()
    env = environment(app, args.theme, screen, source)
    screen = screen.name()
    errors = []
    with checked_callbacks():
        for case in args.cases:
            folder = args.out/f"{case}-{uuid4().hex[:8]}"
            folder.mkdir(parents=True, exist_ok=False)
            save(folder/"environment.json", dict(env, case=case, points=source.count, scene_hash=digest))
            print(f"[开始] {folder}，{source.count} 点", flush=True)
            if case == "lifecycle":
                summary = lifecycle(screen, blocks, scans, folder, args.windows, args.cycles)
                if summary["retained_wrappers"]:
                    errors.append(case)
            else:
                seconds = args.seconds or (3600 if case == "soak" else 600)
                summary = continuous(app, screen, blocks, scans, folder, case, seconds)
                if summary["issues"]:
                    errors.append(case)
            summary.update(case=case, path=str(folder), points=source.count, presentation=False)
            if env["patch_digest"] or args.limit is not None:
                summary["passed"] = False
            save(folder/"summary.json", summary)
            print(f"[完成] {case} 达标 {summary['passed']}，"
                  f"时延 {summary.get('receive_to_recorded', summary.get('restore'))}，"
                  f"问题 {summary.get('issues', [])}", flush=True)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
