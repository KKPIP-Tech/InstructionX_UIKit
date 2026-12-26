# -*- coding: utf-8 -*-
"""隔离仿真。按同一单调时钟分别记录收件、确认、独立采样和组件采纳，不接入设备。"""

from argparse import ArgumentParser
from dataclasses import replace
from math import sin
from pathlib import Path
from queue import Queue
import sys
from threading import Thread
from time import monotonic_ns as now, sleep
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import FrameMeta, Pose, RuntimePolicy, SpatialFrame, SpatialScene
from tests.perf.spatial_freshness import MS, periods, table


def observe(tag, meta, revision, delay):
    """观测端只收到关联标识，独立产生实际位置。不能把目标或收件回执当作位姿。"""
    request_id, object_id = tag
    sleep(delay)
    stamp = now()
    return SpatialFrame(meta, stamp, revision, observed_object=object_id, observed_request=request_id,
                        pose=Pose((sin(stamp/1.e9), .25, 0.)))


def summarize(rows):
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("请求标识缺失或重复")
    cols = ("issued", "received", "approved", "sampled", "observed")
    result = {key: periods([r[key]-r["issued"] for r in rows if key in r]) for key in cols[1:]}
    invalid = 0
    for r in rows:
        ordered = [r[k] for k in cols if k in r]
        if (len(ordered) != len(cols) or ordered != sorted(ordered) or ordered[-1] >= r["deadline"]
                or not r.get("confirmed") or not r.get("duplicate_blocked") or not r.get("binding_checked")):
            invalid += 1
    return dict(result, requests=len(rows), invalid=invalid, passed=not invalid)


class Trial(QObject):
    """在 GUI 线程核对对象状态。两个工作线程都不能直接接触视图。"""

    accepted = Signal(object, object)
    measured = Signal(object, object)

    def __init__(self, view, count, delay):
        super().__init__()
        self.view, self.count, self.delay = view, count, delay
        self.meta = FrameMeta(source="isolated", session=uuid4().hex)
        self.scene = SpatialScene(self.meta, revision=1)
        self.host, self.sensor = Queue(2), Queue(2)
        self.loop = QEventLoop(self)
        self.guard = QTimer(self)
        self.guard.setSingleShot(True)
        self.guard.timeout.connect(self.loop.quit)
        self.accepted.connect(self.confirm, Qt.QueuedConnection)
        self.measured.connect(self.receive, Qt.QueuedConnection)
        self.rows = []

    def listen(self):
        scene = self.scene
        while (req := self.host.get()) is not None:
            stamp = now()
            if (req.scope == scene.scope and req.revision == scene.revision and stamp < req.deadline_ns
                    and req.mode == "simulation" and req.object_id == "base" and req.context == "trial"):
                self.accepted.emit(req, stamp)

    def read(self):
        meta, revision, delay = self.meta, self.scene.revision, self.delay
        while (tag := self.sensor.get()) is not None:
            self.measured.emit(tag[0], observe(tag, meta, revision, delay))

    def submit(self, req):
        self.rows.append(dict(id=req.request_id, issued=req.issued_ns, deadline=req.deadline_ns))
        self.host.put_nowait(req)

    @Slot(object, object)
    def confirm(self, req, stamp):
        v, row = self.view, self.rows[-1]
        row["received"] = stamp
        if row["id"] != req.request_id or not v.resolve_request(req, "accepted"):
            self.loop.quit()
            return
        row["approved"] = now()
        row["unchanged"] = v.pose == self.original and v.resolve_request(req, "executed") and v.pose == self.original
        self.sensor.put_nowait((req.request_id, req.object_id))

    @Slot(object, object)
    def receive(self, request_id, frame):
        v, row = self.view, self.rows[-1]
        req = v.pending_intent
        row["sampled"] = frame.stamp_ns
        if req is None or row["id"] != request_id or req.request_id != request_id:
            self.loop.quit()
            return
        bad = replace(frame, observed_request="other")
        row["binding_checked"] = not v.resolve_request(req, "applied", snapshot=bad) and v.pose == self.original
        if v.resolve_request(req, "applied", snapshot=frame):
            row["observed"] = now()
            row["confirmed"] = (row["unchanged"] and v.frame is frame and v.pose == frame.pose != req.target
                                and v.intent_state.phase == "applied" and v.pending_intent is None)
            row["duplicate_blocked"] = not v.resolve_request(req, "applied", snapshot=frame)
        self.loop.quit()

    def run(self):
        v = self.view
        v.set_scene(self.scene)
        v.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True))
        v.set_config(read_only=False)
        if not v.set_frame(SpatialFrame(self.meta, now(), self.scene.revision, pose=Pose())):
            raise RuntimeError("初始观测被拒绝")
        connection = v.pose_requested.connect(self.submit)
        workers = [Thread(target=target, daemon=True) for target in (self.listen, self.read)]
        for worker in workers:
            worker.start()
        try:
            for i in range(self.count):
                if not v.authorize_intents("trial", "base", valid_until_ns=now()+2000*MS, timeout_ns=1500*MS):
                    break
                self.original = v.pose
                if not v.preview_pose(Pose((i*.02, -.25, 0.))) or v.submit_intent() is None:
                    break
                self.guard.start(2000)
                self.loop.exec()
                self.guard.stop()
                if not self.rows[-1].get("confirmed"):
                    break
        finally:
            v.pose_requested.disconnect(connection)
            v.revoke_intents()
            for q in (self.host, self.sensor):
                q.put_nowait(None)
            for worker in workers:
                worker.join(timeout=2)
                if worker.is_alive():
                    raise RuntimeError("仿真线程未关闭")
        result = summarize(self.rows)
        result["passed"] &= len(self.rows) == self.count
        return result


def main():
    from tests.perf.medical_display import save
    from tests.perf.spatial_capture import identity, device
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--delay-ms", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence"))
    args = parser.parse_args()
    if not (1 <= args.count <= 10000 and 0 <= args.delay_ms <= 1000):
        parser.error("样本数须在 1–10000 之间，采样延迟应在 0–1000 ms 之间")
    out = args.out/("observation-"+uuid4().hex[:8])
    out.mkdir(parents=True)
    app = QApplication([])
    v = SpatialView()
    v.setWindowFlags(v.windowFlags() | Qt.WindowStaysOnBottomHint | Qt.WindowDoesNotAcceptFocus
                     | Qt.WindowTransparentForInput)
    v.setAttribute(Qt.WA_ShowWithoutActivating)
    v.resize(960, 540)
    v.show()
    app.processEvents()
    trial = Trial(v, args.count, args.delay_ms/1000)
    try:
        result = trial.run()
        save(out/"summary.json", dict(**identity(), **result, requested=args.count, delay_ms=args.delay_ms,
                                      platform=app.platformName(), backend=v.backend,
                                      device=device(v) if v.backend == "rhi" else None))
        print(out, result)
        return int(not result["passed"])
    finally:
        table(out/"requests.csv", trial.rows)
        v.close()
        v.deleteLater()


if __name__ == "__main__":
    raise SystemExit(main())
