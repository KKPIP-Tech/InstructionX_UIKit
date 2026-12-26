# -*- coding: utf-8 -*-
"""独立于绘制节拍的仿真输入。取样、发布、消费、呈现以同一单调时钟记录。"""

from __future__ import annotations

from dataclasses import replace
from math import cos, sin
from threading import Event, Thread
from time import perf_counter_ns as now, sleep

import numpy as np

from InstructionX_UIKit.spatial import CloudBlock, Pose, Route, SceneDelta, SpatialEvent, SpatialFrame, SpatialScene
from tests.perf.spatial_freshness import MS, NS, periods, table
from tests.perf.spatial_inputs import twin

RATE = 10*MS
DELTA = 50_000
SCAN = 120_000


def dynamic_scene(meta, blocks, *, robot):
    """把一个输入块分成固定区和更新区。初始总点数、强度和原始 ID 不变。"""
    first, *rest = blocks
    if len(first.xyz) < DELTA:
        raise ValueError("需要至少五万个静态点")
    changing = CloudBlock("changed", first.xyz[:DELTA], origin=first.origin,
                          intensity=first.intensity[:DELTA], source_offset=first.source_offset)
    if len(first.xyz) > DELTA:
        rest.insert(0, CloudBlock(first.block_id, first.xyz[DELTA:], origin=first.origin,
                                  intensity=first.intensity[DELTA:], source_offset=first.source_offset+DELTA))
    assets, entities = twin() if robot else ((), ())
    return SpatialScene(meta, revision=1, clouds=(changing, *rest), meshes=assets, entities=entities)


def scan_ring():
    rng = np.random.default_rng(2507)
    # 每帧均覆盖作业空间，避免靠视锥外的空转模拟扫描。
    return tuple(CloudBlock("scan", rng.uniform((-8, -5, .3), (8, 5, 2.3), (SCAN, 3)), revision=i,
                            intensity=rng.random(SCAN, dtype=np.float32), layer="scan")
                 for i in range(8))


def planned(start_ns):
    """给出全程参考轨迹，独立于实时采样和回环。"""
    t = np.linspace(0., 60., 121)
    return Route("plan", np.column_stack((4.2*np.cos(t*.34), 3*np.sin(t*.34), t*0+.5)),
                 "planned", start_ns+np.rint(t*NS).astype(np.int64))


def position(t):
    return Pose((4*cos(t*.34), 3*sin(t*.34), .5), (0., 0., sin(t*.17), cos(t*.17)))


class Stream(Thread):
    """每个 10 ms 时刻发一份姿态，沿用最近完整扫描。即使 GUI 卡顿仍记录原采样时刻。"""

    def __init__(self, inbox, scene, scans, start, stop, *, fault=False):
        super().__init__(name="spatial-input", daemon=True)
        self.inbox = inbox
        self.scene = scene
        self.scans = scans
        self.start_ns, self.stop_ns = start, stop
        self.fault = fault
        self.revision = scene.revision
        self.stop_request = Event()
        self.log = []
        self.problem = ""
        self.delivered = []

    def run(self):
        try:
            self.produce()
        except Exception as error:
            self.problem = repr(error)

    def produce(self):
        scene = self.scene
        block = scene.clouds[0]
        tick = min(-1, (now()-self.start_ns)//RATE)
        first = tick
        scan_at = None
        delta = alert = 0
        routes = (planned(self.start_ns),) if scene.entities else ()
        while not self.stop_request.is_set():
            stamp = self.start_ns+tick*RATE
            if stamp >= self.stop_ns:
                break
            backlog = 250*MS if self.fault and 100 <= tick < 200 else 0
            delay = stamp+backlog-now()
            # Windows 普通事件等待可能按系统粗时钟量化。仅对当前线程使用 Python 高精度睡眠。
            if delay > 0:
                sleep(delay/NS)
            if self.stop_request.is_set():
                break
            t = tick*.01
            entry = dict(tick=tick, sample_ns=stamp, source_start_ns=now())
            if backlog:
                entry["delay_ns"] = backlog
            if self.fault and 400 <= tick < 450:
                self.log.append(dict(entry, drop="loss"))
                tick += 1
                continue
            pose = position(t)
            if tick % 10 == 0 or scan_at is None:
                scan_at = stamp
                scan = self.scans[(tick//10) % len(self.scans)]
                entry["scan"] = len(scan.xyz)
            meta = replace(scene.meta, sequence=tick-first+1, received_at=now()/NS)
            entry["received_ns"] = round(meta.received_at*NS)
            change = None
            if tick % 20 == 0 and not backlog:
                delta += 1
                patch = replace(block, revision=self.revision+1, xyz=block.xyz+(0., 0., .04*sin(.3*delta)))
                change = SceneDelta(self.revision, self.revision+1, stamp, meta, epoch=scene.epoch,
                                    clouds=(patch,), loop_closure=tick == 3700)
                entry.update(delta=len(patch.xyz), loop=change.loop_closure)
            if tick >= 0 and tick % 100 == 15:
                alert += 1
                msg = SpatialEvent(*scene.scope[:3], alert, "alert", {"sample_ns": stamp})
                if not self.inbox.publish(msg):
                    raise RuntimeError("可靠事件被拒绝")
                entry["alert"] = alert
            joints = {f"joint{i}": sin(t*2+i*.3) for i in range(11)} if scene.entities else {}
            revision = change.revision if change else self.revision
            frame = SpatialFrame(meta, stamp, revision, epoch=scene.epoch,
                                 pose=pose, scans=(scan,), scan_stamp_ns=scan_at, joint_values=joints, routes=routes)
            available = self.inbox.publish(frame, delta=change)
            if change:
                if not available:
                    raise RuntimeError("地图和动态帧被拒绝")
                self.revision = revision
            self.log.append(dict(entry, published_ns=now(), published=available, sequence=meta.sequence,
                                 revision=self.revision, scan_ns=scan_at))
            tick += 1

    def receive(self, event):
        self.delivered.append(dict(sequence=event.sequence, kind=event.kind, source_ns=event.payload["sample_ns"],
                                   received_ns=now(), scope=event.scope))

    def finish(self):
        self.stop_request.set()
        self.join(timeout=3)
        if self.is_alive():
            self.problem = "仿真输入线程未退出"

    def summary(self, folder):
        table(folder/"producer.csv", self.log)
        table(folder/"alerts.csv", self.delivered)
        items = [i for i in self.log if self.start_ns <= i["sample_ns"] < self.stop_ns]
        poses = [i for i in items if i.get("published")]
        alerts = [i["alert"] for i in items if i.get("alert")]
        correct = [i["sequence"] for i in self.delivered if i["scope"] == self.scene.scope] == alerts
        faults = []
        if self.problem:
            faults.append(self.problem)
        if not correct:
            faults.append("告警丢失、重复或次序异常")
        if any(not entry.get("published") and not entry.get("drop") for entry in items):
            faults.append("遥测发布失败")
        expected = (self.stop_ns-self.start_ns+RATE-1)//RATE
        if len(poses)+sum(bool(i.get("drop")) for i in items) != expected:
            faults.append("动态负载未覆盖全部输入时刻")
        stats = self.inbox.status()
        return dict(poses=len(poses), scans=sum(bool(i.get("scan")) for i in items),
                    deltas=sum(bool(i.get("delta")) for i in items),
                    loop_closures=sum(bool(i.get("loop")) for i in items),
                    scan_size=SCAN, changed_points=DELTA, alerts=len(alerts), received=len(self.delivered),
                    publication_delay=periods([i["published_ns"]-i["sample_ns"] for i in poses]),
                    elapsed_s=(self.stop_ns-self.start_ns)/NS, inbox=stats, issues=faults)
