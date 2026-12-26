# -*- coding: utf-8 -*-
"""原生空间视图压力执行器。在测试分支从仓库根目录运行 python -m tests.perf.run_spatial_scene。"""

from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import replace
from hashlib import sha256
from math import cos, pi, sin
from pathlib import Path
import sys
from time import perf_counter_ns as now
from uuid import uuid4

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, FrameMeta, GaussianPolicy, RuntimePolicy, SpatialScene, upright
from tests.perf.medical_capture import expose, screen4k
from tests.perf.medical_display import NS, UHD, save
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import Recorder, device, environment, observe
from tests.perf.spatial_control import Control
from tests.perf.spatial_faults import Faults
from tests.perf.spatial_freshness import MS, age_stats, new_content, periods, responsiveness, table
from tests.perf.spatial_inputs import COUNTS, Inputs
from tests.perf.spatial_pages import LoadSequence, Reader, frustum_points, page_camera
from tests.perf.spatial_gaussians import GAUSSIANS, gaussian_camera, gaussian_report
from tests.perf.spatial_host import Simulation, Workbench, click
from tests.perf.spatial_stream import Stream, dynamic_scene, scan_ring


SCENES = ("S1", "L1", "S2", "S3", "S4", "R1", "F1", "L2-near", "L2-cross", *GAUSSIANS,
          *("R1+"+g for g in GAUSSIANS))


def trace_camera(camera, case, t):
    """60 秒回路。全量俯视段也持续改变位置，不能用静止画面提高计数。"""
    if case.removeprefix("R1+") in GAUSSIANS:
        return gaussian_camera(camera, case, t)
    t = t % 60.
    if case.startswith("L2-"):
        return page_camera(camera, case, t)
    if case == "L1" and t < 15:
        return replace(camera, target=(.2*sin(t), .08*cos(t), 1.65), basis=upright(.06*sin(t), pi/2))
    if t < 15:
        return camera.orbit(68*t, 55*sin(t*.45))
    if t < 30:
        f = (t-15)/15
        return replace(camera, zoom=1+2.6*sin(pi*f)**2, target=(4*sin(2*pi*f), .4*cos(pi*f), 1.4))
    if t < 45:
        return replace(camera.view(2), robot_xy=(4*cos(t*.34), 3*sin(t*.34)),
                       robot_z=.5, basis=upright(.2*t, .57))
    return camera.orbit(36*(60-t), 45*sin((60-t)*.56))


def trace_hash(home, case):
    """固定时间格点的计划轨迹摘要独立于每轮实测输入数量和时钟原点。"""
    digest = sha256()
    for tick in range(600):
        cam = trace_camera(home, case, tick*.1)
        digest.update(np.asarray((cam.width, cam.height, cam.zoom, *cam.center, *cam.span), "<f8"))
        digest.update(np.asarray(cam.basis, "<f8"))
    return digest.hexdigest()


def coverage(cam, blocks):
    """在计时区间外逐行验证显示过的峰值候选相机，避免以整块包围盒冒充入锥点数。"""
    n = 0
    matrix = np.array(cam.basis[:2])
    half = np.array((cam.width, cam.height))/(2*cam.scale)
    for block in blocks:
        xy = matrix @ (np.asarray(block.origin)-cam.center)
        n += np.count_nonzero(np.all(np.abs(block.xyz @ matrix.T+xy) <= half, axis=1))
    return int(n)


class Scene:
    def __init__(self, app, screen, case, args, source):
        self.app, self.case, self.args, self.source = app, case, args, source
        self.host = Workbench(args.seconds) if case == "S4" else None
        self.window = self.host.board if self.host else SpatialView()
        self.view = self.window.view if self.host else self.window
        self.view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True, quality=args.quality))
        self.view.set_config(color_mode="height", point_size=2, height_range=(0, 4))
        for key in ("axes", "ground", "scale", "legend"):
            self.view.set_layer_visible(key, True)
        self.meta = FrameMeta(source="benchmark", session=uuid4().hex)
        self.inputs, self.cameras, self.actions = [], {}, []
        self.reader = Reader(source, self.view) if source.paged else None
        if self.reader:
            self.source_blocks, self.digest = (), self.reader.files.meta["sha256"]
        else:
            self.source_blocks, self.digest = source.static()
        self.dynamic = case in {"S2", "S3", "S4", "R1", "F1"} or case.startswith("R1+")
        self.cloud_hash = None
        if source.gs:
            self.view.set_gaussian_policy(GaussianPolicy(record_limit=(32 if case.endswith("G1") else 64) << 20))
            if self.dynamic:
                self.source_blocks, self.cloud_hash = Inputs("S1").static()
        self.stream = None
        if self.dynamic:
            self.scans = scan_ring()
            self.scene = dynamic_scene(self.meta, self.source_blocks, robot=case != "S2")
        else:
            self.scene = SpatialScene(self.meta, revision=1, clouds=self.source_blocks)
        self.view.set_scene(self.scene)
        self.faults = Faults(self) if case == "F1" else None
        self.simulation = Simulation(self.view) if case.startswith("R1") else None
        if self.host:
            self.host.step(0)
        self.timer = QTimer(self.view)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)
        self.view.frame_submitted.connect(self.submitted)
        expose(self.window, screen)
        self.home = Camera(self.view.width(), self.view.height())
        self.view.set_camera(self.home.view(1))
        QTest.qWait(200)
        self.view.set_camera(self.home)
        QTest.qWait(250)
        if self.reader:
            if self.source.gs:
                self.reader.warm_route(self.home, self.case)
            self.reader.prepare(trace_camera(self.home, case, 0))
            QTest.qWait(300)
        self.device = device(self.view)
        self.start_uploads = 0
        self.last = None
        self.serial = 0

    def state(self):
        d = self.view.diagnostics()
        record = d["last_submission"].copy()
        pages, gs = d["pages"], d["gaussians"]
        record.update(upload=d["uploaded_bytes"], dynamic_upload=d["dynamic_uploaded_bytes"],
                      mesh_upload=d["mesh_upload_bytes"], mesh_triangles=d["mesh_triangles"],
                      mesh_instances=d["mesh_instances"], page_bytes=d["page_upload_bytes"],
                      resident_bytes=d["resident_bytes"]+gs.get("device_bytes", 0),
                      resident=pages.get("resident"), target=pages.get("target"), visible=pages.get("visible"),
                      holes=len(pages.get("holes", ())), coarse=len(pages.get("coarse", ())),
                      exhausted=pages.get("exhausted", False), failures=len(pages.get("failures", {})),
                      pressure=pages.get("pressure", 0), levels=pages.get("levels"), pending=pages.get("pending"),
                      rejected=d["rejected"], resync=d["resync"], quality=d["quality"],
                      gs_upload=gs.get("uploaded_bytes"), gs_error=gs.get("failure"))
        record.update({k: gs.get(k) for k in ("N", "R", "V", "K", "longest", "contributions", "contribution_version",
                                              "overflow", "invalid", "path", "device_bytes", "temporary_bytes",
                                              "tile_histogram")})
        return record

    def submitted(self, pair):
        if self.app.rows is None:
            return
        row = self.state()
        if (row["version"], row["submitted_ns"]) != pair:
            self.app.errors.append("提交标识不一致")
        # 只有相机、世界内容或有效观测变化才算新内容。更新文字、年龄或重绘同一快照不计数。
        key = tuple(row[k] for k in ("camera_revision", "revision", "pose_ns", "scan_ns", "visible"))
        if key != self.last:
            self.serial += 1
            self.last = key
        self.app.submit("spatial", self.serial, state=row)
        if self.timer.remainingTime() != 0:
            self.timer.start(0)

    def launch(self, origin, start, stop):
        self.start_ns, self.stop_ns = start, stop
        self.loads = LoadSequence(self.view, self.case, start)
        if self.control is not None:
            self.control.launch(start, stop)
        self.inputs.clear()
        self.actions.clear()
        self.tracked = []
        if self.simulation:
            self.simulation.reset()
        self.cameras.clear()
        self.last = None
        self.serial = 0
        self.start_uploads = self.view.diagnostics()["uploaded_bytes"]
        if self.faults:
            self.faults.launch(start, stop)
        elif self.dynamic:
            self.stream = Stream(self.view.open_inbox(), self.scene, self.scans, start, stop)
            self.view.event_received.connect(self.stream.receive)
            self.connected = True
            self.stream.start()
        self.timer.start(0)

    def step(self):
        stamp = now()
        if stamp > self.stop_ns+600*MS:
            return
        t = (stamp-self.start_ns)/NS
        duration = (self.stop_ns-self.start_ns)/NS
        # 短轮仅验证采集链路，完整轮保持各段原始时间。
        t = t*(60/duration if duration < 60 and t >= 0 else 1)
        self.loads.step(t)
        camera = trace_camera(self.home, self.case, t)
        if self.case in {"S3", "S4", "R1"}:
            key = "joint3" if 32 <= t < 37 else "joint7" if 37 <= t < 42 else None
            if key != self.view.follow_target:
                assert self.view.set_follow_target(key)
                self.tracked.append(dict(at_s=t, target=key, revision=self.view.scene.revision))
        self.view.set_camera(camera)
        camera = self.view.camera
        if self.faults:
            self.faults.step((stamp-self.start_ns)/NS)
        if self.host:
            self.host.step((stamp-self.start_ns)/NS)
        if self.simulation:
            self.simulation.step((stamp-self.start_ns)/NS, accepting=stamp < self.stop_ns)
            camera = self.view.camera
        revision = self.view._camera_revision
        self.inputs.append(dict(input_ns=stamp, camera_revision=revision, scope=self.view.scene.scope, seconds=t))
        self.cameras[revision] = camera
        if 30 <= t < 60 and self.case != "L1" and not self.reader and not self.faults:
            self.interact(t)
        # 覆盖窗口暂时停绘后的恢复，用超时重试而非连续产生积压输入。
        self.timer.start(250)

    def interact(self, t):
        if (self.actions and t-self.actions[-1]["seconds"] < 3.) or t >= 54:
            return
        start = now()
        x, y = self.view.width()*.5, self.view.height()*.5
        if t < 45:
            self.view.set_tool("select")
            click(self.view, x, y)
            hit = self.view.selection
            kind = "pick"
        else:
            self.view.set_tool("ground")
            click(self.view, x-50, y)
            click(self.view, x+50, y)
            hit = self.view.measurement
            kind = "measure"
        self.actions.append(dict(seconds=t, kind=kind, success=hit is not None, elapsed_ms=(now()-start)/MS))

    def conclude(self):
        self.timer.stop()

        if self.stream is not None and self.stream.is_alive():
            self.stream.finish()
        if self.stream is not None and self.connected:
            self.view.drain_inbox()
            self.view.event_received.disconnect(self.stream.receive)
            self.connected = False

    def close(self):
        self.conclude()
        if self.reader:
            self.reader.close()
        dispose(self.window)
        if self.host:
            self.host.directory.cleanup()

    def run(self, folder, env):
        if self.reader and self.inputs:
            self.reader.reset()
        if self.dynamic and self.stream is not None:
            self.meta = replace(self.meta, session=uuid4().hex)
            self.view.activate_session(self.meta.source, self.meta.session)
            self.scene = replace(self.scene, meta=self.meta)
            self.view.set_scene(self.scene)
            self.view.set_camera(self.home)
            QTest.qWait(200)
        if self.reader and self.inputs:
            if self.source.gs:
                self.reader.warm_route(self.home, self.case)
            self.reader.prepare(trace_camera(self.home, self.case, 0))
            QTest.qWait(200)
        folder.mkdir(parents=True, exist_ok=False)
        save(folder/"environment.json", dict(env, scene=self.case, device=self.device, n=self.source.count,
                                          data_hash=self.digest, cloud_hash=self.cloud_hash,
                                          dpi=self.view.devicePixelRatioF(), diameter=2,
                                          quality=self.args.quality, input="scripted camera", warmup=self.args.warmup))
        self.control = Control(self.args.period_us, self.args.deadline_us) if self.args.control else None
        try:
            info, rows, shown, clock = observe(self.app, self.window, folder, self, self.args.seconds, self.args.warmup,
                                              external=not self.args.qt_only)
            if self.control is not None:
                info["control"] = self.control.report(folder)
                save(folder/"control.json", info["control"])
        finally:
            if self.control is not None:
                self.control.close()
                self.control = None
        start, stop = clock["start_ns"], clock["stop_ns"]
        table(folder/"inputs.csv", self.inputs)
        table(folder/"actions.csv", self.actions)
        table(folder/"tracking.csv", self.tracked)
        if self.case in {"S3", "S4", "R1"} and [i["target"] for i in self.tracked[:3]] != ["joint3", "joint7", None]:
            info["issues"].append("跟随目标切换不完整")
        table(folder/"quality_changes.csv", self.loads.log)
        observed = [s["targets"]["spatial"]["state"] for s in rows if "spatial" in s["targets"]
                    and start <= s["begin"] < stop]
        errors = info["issues"]
        errors.extend(self.loads.verify(observed))
        if not observed:
            errors.append("缺少有效视口提交")
        first_upload = observed[0]["upload"] if observed else None
        last_upload = observed[-1]["upload"] if observed else None
        fixed = self.case in ("S1", "L1")
        if self.simulation:
            info["simulation"] = self.simulation.report(folder, self.args.seconds)
            errors.extend(info["simulation"]["issues"])
        if self.host:
            info["panels"] = self.host.panels()
            info["viewport"] = self.device["target_pixels"]
            if not all(info["panels"].values()):
                errors.append("工作台没有同时显示全部面板")
        if self.faults:
            info["faults"] = self.faults.summary(folder)
            errors.extend(info["faults"]["issues"])
        elif self.stream:
            info["producer"] = self.stream.summary(folder)
            errors.extend(info["producer"]["issues"])
            if observed:
                info["peak_instances"] = max(r["mesh_instances"] for r in observed)
                info["peak_triangles"] = max(r["mesh_triangles"] for r in observed)
                info["scan_upload"] = observed[-1]["dynamic_upload"]-observed[0]["dynamic_upload"]
                if self.case != "S2" and (info["peak_instances"] != 112 or info["peak_triangles"] != 400000):
                    errors.append("实例或三角面峰值不足")
                if any(r["resync"] for r in observed) or observed[-1]["rejected"] != observed[0]["rejected"]:
                    errors.append("正常轮出现重同步或遥测拒收")
        if not self.faults and not self.reader and self.case != "L1" and (not all(x["success"] for x in self.actions)
                                  or {x["kind"] for x in self.actions} != {"pick", "measure"}):
            errors.append("拾取或测量操作覆盖不足")
        if fixed and first_upload != last_upload:
            errors.append("纯相机运动重传静态块")
        if self.case != "S4" and any(s["physical"] != UHD for s in observed):
            errors.append("渲染目标未保持物理 4K")
        info.update(case=self.case, duration_s=(stop-start)/NS, qt_submissions=len(observed),
                    qt_submit_rate=len(observed)*NS/(stop-start), quality=self.args.quality,
                    bytes_after_warmup=(last_upload-first_upload if observed else None),
                    render_record=periods([r["recorded_ns"]-r["start_ns"] for r in observed]),
                    update=periods([s["end"]-s["begin"] for s in rows if start <= s["begin"] < stop]),
                    actions=self.actions, source_n=self.source.count, source=self.source.source)
        if not shown:
            info["passed"] = False
            save(folder/"summary.json", info)
            return info
        data, tail, stats = new_content(rows, shown, start, stop)
        table(folder/"display_joined.csv", data)
        info["display"] = stats
        if self.faults:
            info["fault_display"] = self.faults.displayed(folder, data)
            errors.extend(info["fault_display"]["issues"])
        if self.reader:
            info["paging"] = self.reader.report(folder, data, start, stop)
            errors.extend(info["paging"]["issues"])
        if self.source.gs:
            info["gaussian"] = gaussian_report(folder, self.case, rows, data)
            errors.extend(info["gaussian"]["issues"])
        if not stats["initial_available"] or not stats["frames"]:
            errors.append("缺少首帧或完整显示区间")
        active = [r for r in data if r["camera_revision"] in self.cameras]
        if active and self.case.startswith("L2-"):
            sample = max(active, key=lambda row: row["visible"])
            info["verified_frustum"] = frustum_points(self.reader.files, self.cameras[sample["camera_revision"]])
            info["sample_revision"] = sample["camera_revision"]
            info["recovery"] = self.loads.recovery(data, start, stop)
            if self.loads.active and (info["recovery"].get("recovered_ns") is None or
                                      info["recovery"].get("displayed_levels") != list(range(5))):
                errors.append("系统未显示全部负载等级或未恢复")
        if active and (fixed or self.dynamic):
            candidates = [self.cameras[r["camera_revision"]] for r in active]
            if self.source.gs:
                # 密集侧视段和靠墙放大段方向不同。选择居中且视野最大的一帧，逐点复核底图。
                center = min(candidates, key=lambda c: (c.zoom, sum(abs(x) for x in c.center[:2])))
            else:
                center = max(candidates, key=lambda c: (c.basis[2][2], -c.zoom, -abs(c.basis[0][1])))
            info["verified_frustum"] = coverage(center, self.source_blocks)
            expected = min(self.source.count, 2_000_000) if self.case != "L1" else self.source.count
            if info["verified_frustum"] < expected:
                errors.append("入锥覆盖不足")
        response = responsiveness(self.inputs, data+tail, start, stop)
        if self.simulation:
            gestures = info["gestures"] = responsiveness(self.simulation.inputs, data+tail, start, stop)
            if (gestures["outcomes"].get("unseen") or gestures.get("p95_ms", float("inf")) > 33.33
                    or gestures.get("p99_ms", float("inf")) > 50):
                errors.append("窗口内手势反馈未满足目标")
        info["feedback"] = response
        freshness = dict(feedback=response)
        if self.dynamic:
            for name, lo, hi in (("pose", 50, 80), ("scan", 150, 200)):
                age = age_stats(data, start, stop, name+"_ns", hi)
                freshness[name] = info[name] = age
                if not self.faults and (age["unavailable_ms"] or age.get("p95_ms", float("inf")) > lo
                        or age.get("p99_ms", float("inf")) > hi):
                    errors.append(f"{name} 实显年龄或可用性未满足目标")
        if not self.faults and (response["outcomes"].get("unseen") or response.get("p95_ms", float("inf")) > 33.33
                or response.get("p99_ms", float("inf")) > 50):
            errors.append("本地交互反馈未满足目标")
        save(folder/"freshness.json", freshness)
        info["camera_trace_hash"] = trace_hash(self.home, self.case)
        info["measured_trace_hash"] = sha256((folder/"inputs.csv").read_bytes()).hexdigest()
        info["fault_ok"] = bool(self.faults and not errors)
        info["eligible"] = bool(not self.faults and not env['patch_digest'] and self.args.seconds >= 60 and self.args.warmup >= 5
                                and self.source.count == COUNTS[self.source.case] and self.case != "S4")
        info["rate_ok"] = (stats["fps"] >= 60 and stats["intervals"].get("p95_ms", float("inf")) <= 16.67
                           and stats["intervals"].get("p99_ms", float("inf")) <= 33.33)
        info["workbench_ok"] = bool(self.host and not errors and info["rate_ok"] and info["max_event_ms"] < 100)
        info["rate_required"] = not self.source.gs
        info["passed"] = bool(info["eligible"] and not errors and (self.source.gs or info["rate_ok"])
                              and info["max_event_ms"] < 100)
        save(folder/"summary.json", info)
        return info


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("scene", nargs="+", choices=SCENES)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--warmup", type=float, default=5)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--quality", choices=("fixed", "realtime"), default="fixed")
    parser.add_argument("--limit", type=int, help="仅通路验证，不参加正式判定")
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence"))
    parser.add_argument("--control", action="store_true", help="附加独立仿真时钟，不接触任何控制器")
    parser.add_argument("--period-us", type=int, default=10000)
    parser.add_argument("--deadline-us", type=int, default=10000)
    parser.add_argument("--qt-only", action="store_true", help="跳过 PresentMon，结果不作为实显依据")
    args = parser.parse_args()
    if args.seconds <= 0 or args.rounds <= 0 or args.warmup < 0:
        parser.error("测量时长、预热或轮数无效")
    if "F1" in args.scene and args.seconds < 12:
        parser.error("故障轮至少需 12 秒")
    app = Recorder.instance() or Recorder([])
    if app.platformName() in {"offscreen", "minimal"}:
        raise RuntimeError("必须使用真实桌面")
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode(args.theme)
    app.setQuitOnLastWindowClosed(False)
    failures = []
    with checked_callbacks():
        for case in args.scene:
            workload = "L2" if case.startswith("L2-") else "S1" if case in {"S2", "S3", "S4", "R1", "F1"} else case
            source = Inputs(workload.removeprefix("R1+"), limit=args.limit)
            screen = screen4k(app)
            env = environment(app, args.theme, screen, source)
            load = Scene(app, screen, case, args, source)
            try:
                for i in range(args.rounds):
                    folder = args.out/f"{case}-{args.theme}-{args.quality}-{i+1:02}-{uuid4().hex[:8]}"
                    print(f"[开始] {folder} {load.device['device']} {load.device['target_pixels']}", flush=True)
                    result = load.run(folder, env)
                    print(f"[完成] {result.get('display')} "
                          f"最长事件 {result['max_event_ms']:.2f} ms，问题 {result['issues'][:6]}", flush=True)
                    if not result["passed"] and not result.get("workbench_ok") and not result.get("fault_ok"):
                        failures.append(folder.name)
            finally:
                load.close()
                del load
    if failures:
        print(f"[未验收] {failures}", flush=True)
        if args.seconds >= 60 and not args.limit and not args.qt_only:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
