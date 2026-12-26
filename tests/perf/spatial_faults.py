# -*- coding: utf-8 -*-
"""隔离仿真链路的积压、断流、时钟跳变、会话变化、晚回执、GUI 暂停与设备重建。"""

from dataclasses import replace
from time import perf_counter_ns as now, sleep
from uuid import uuid4

import numpy as np

from InstructionX_UIKit.spatial import Pose
from tests.perf.spatial_freshness import table, MS, NS
from tests.perf.spatial_stream import Stream


class Faults:
    """独立于常规轮。故障计时不随演示时长缩放，不连接任何设备。"""

    def __init__(self, scene):
        self.scene = scene
        self.view = v = scene.view
        v.set_runtime_policy(replace(v.runtime_policy, pose_age_ns=80*MS, scan_age_ns=200*MS))
        v.set_config(read_only=False)
        self.sent = []
        v.pose_requested.connect(self.sent.append)
        self.actions = []
        self.failures = []
        self.streams = []
        self.late = None
        self.covered = set()

    def issue(self, name, valid, **data):
        if name in self.covered:
            return
        self.covered.add(name)
        self.actions.append(dict(at_ns=now(), kind=name, success=bool(valid), **data))
        if not valid:
            self.failures.append(name)

    def launch(self, start, stop):
        self.sent.clear()
        self.actions.clear()
        self.covered.clear()
        self.failures.clear()
        self.streams.clear()
        self.start, self.stop = start, stop
        self.late = None
        self.generation = self.view.diagnostics()["generation"]
        self.add_stream(start, start+6*NS, True)

    def add_stream(self, start, stop, initial):
        worker = Stream(self.view.open_inbox(), self.view.scene, self.scene.scans, start, stop, fault=initial)
        self.scene.stream = worker
        self.scene.connected = True
        self.view.event_received.connect(worker.receive)
        self.streams.append(worker)
        worker.start()

    def send(self):
        v = self.view
        if not v.authorize_intents("fault-test", "base", valid_until_ns=now()+NS, timeout_ns=100*MS):
            return None
        prev = v.pose
        assert v.preview_pose(Pose((1., 1., .5)))
        request = v.submit_intent()
        assert v.pose is prev
        return request

    def step(self, t):
        v = self.view
        if t < 0 or t >= (self.stop-self.start)/NS:
            return
        if 2.55 <= t < 2.90 and "request" not in self.covered:
            self.late = self.send()
            if self.late:
                self.issue("request", len(self.sent) == 1, request_id=self.late.request_id)
        if t >= 3.25 and self.late and "stale_ack" not in self.covered:
            rejected = not v.resolve_request(self.late, "accepted")
            self.issue("stale_ack", rejected and now() >= self.late.deadline_ns and not v.pending_intent)
        if 4.25 <= t < 4.46 and "loss_guard" not in self.covered:
            v.refresh_sources()
            self.issue("loss_guard", not self.send() and v.pose is not None)
        if t >= 6.08 and "clock_jump" not in self.covered:
            v.drain_inbox()
            old = v.frame
            if old is None:
                self.issue("clock_jump", False)
            else:
                v.refresh_sources(old.stamp_ns-NS)
                d = v.diagnostics()
                self.issue("clock_jump", d["resync"] and d["sync_reason"] == "clock" and not d["authorized"],
                           sample_ns=old.stamp_ns)
        if t >= 6.45 and "session_change" not in self.covered:
            worker = self.streams[0]
            worker.finish()
            v.drain_inbox()
            v.event_received.disconnect(worker.receive)
            self.scene.connected = False
            before = v.scene.scope
            old = v.frame
            meta = replace(self.scene.meta, session=uuid4().hex)
            v.activate_session(meta.source, meta.session, epoch=1)
            v.set_scene(replace(self.scene.scene, meta=meta, epoch=1))
            expired = bool(old and not v.set_frame(old) and not worker.inbox.publish(old))
            ok = bool(self.late and not v.resolve_request(self.late, "executed") and not v.submit_intent())
            self.issue("session_change", before != v.scene.scope and expired and ok and v.pose is None,
                       before=before, after=v.scene.scope)
            self.add_stream(self.start+6500*MS, self.stop, False)
        if t >= 7.25 and "GUI_pause" not in self.covered:
            begin = now()
            sleep(.25)
            elapsed = now()-begin
            self.issue("GUI_pause", elapsed >= 250*MS, pause_ns=elapsed, begin_ns=begin)
        if t >= 9.25 and "GPU_reinit" not in self.covered:
            generation = v.diagnostics()["generation"]
            v.rebuild_surface()
            after = v.diagnostics()["generation"]
            self.issue("GPU_reinit", after > generation, before=generation, after=after)
            self.generation = after
        if t >= 10.25 and "recovered" not in self.covered:
            d = v.diagnostics()
            self.issue("recovered", bool(d["generation"] == self.generation and v.backend == "rhi"
                                        and not d["resync"] and not d["failure"] and d["last_submission"]
                                        and d["states"]["pose"].current and not d["authorized"]
                                        and len(self.sent) == 1))

    def summary(self, folder):
        table(folder/"faults.csv", self.actions)
        reports = []
        for i, worker in enumerate(self.streams):
            part = folder/f"epoch-{i}"
            part.mkdir()
            reports.append(worker.summary(part))
        problems = [err for item in reports for err in item["issues"]]
        required = {"request", "stale_ack", "loss_guard", "clock_jump", "session_change", "GUI_pause",
                    "GPU_reinit", "recovered"}
        if required != self.covered or self.failures:
            problems.append("故障注入失败或缺失 " + str(sorted(required-self.covered)+self.failures))
        log = self.streams[0].log
        delayed = [r["published_ns"]-r["sample_ns"] for r in log if r.get("delay_ns")]
        loss = sum(r.get("drop") == "loss" for r in log)
        if len(delayed) != 100 or min(delayed) < 250*MS or loss != 50:
            problems.append("输入积压或断流覆盖失败")
        if len(self.sent) != 1 or len(self.streams) != 2:
            problems.append("旧意图重发或会话切换不完整")
        return dict(issues=problems, sessions=reports, intents=len(self.sent), actions=self.actions,
                    lost_samples=loss, backlog_count=len(delayed),
                    backlog_median_ms=float(np.median(delayed)/MS) if delayed else None)

    def displayed(self, folder, shown):
        # 仅以实显采样核对冻结与恢复，不用 UI 内部时钟作为屏幕证据。
        checks = []
        errors = []
        for name, begin, end in (("backlog", 1., 2.25), ("loss", 4., 4.5),
                                 ("clock", 6.08, 6.45), ("pause", 7.25, 7.50), ("device", 9.25, 9.25)):
            lo, hi = self.start+int(begin*NS), self.start+int(end*NS)
            frames = [r for r in shown if lo <= r["display_ns"] < hi]
            fresh = next((r for r in shown if hi <= r["display_ns"] < hi+NS and r["pose_ns"]
                          and r["pose_ns"] >= hi and r["pose_quality"] == "valid"), None)
            stale = [r for r in frames if r["pose_quality"] in {"invalid", "stale"}]
            if not fresh or (name in ("backlog", "loss", "clock") and not stale):
                errors.append(name+" 缺少过期提示或恢复画面")
            if name == "loss" and stale and len({r["pose_ns"] for r in stale}) != 1:
                errors.append("断流时最后可信位姿未冻结")
            checks.append(dict(kind=name, presented=len(frames), stale=len(stale),
                               before_ns=lo, after_ns=hi, first_fresh_ns=fresh["display_ns"] if fresh else None,
                               recovery_ms=(fresh["display_ns"]-hi)/MS if fresh else None))
        table(folder/"fault_display.csv", checks)
        return dict(issues=errors, windows=checks)
