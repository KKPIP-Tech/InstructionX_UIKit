# -*- coding: utf-8 -*-
"""真实桌面空间视口的几何变化与鼠标手势。几何由程序驱动，绝不占用系统指针或前台焦点。"""

from __future__ import annotations

from argparse import ArgumentParser
from contextlib import contextmanager
from math import cos, pi, sin
from pathlib import Path
import sys
from time import perf_counter_ns as now
from uuid import uuid4

from PySide6.QtCore import QEvent, QRect, QTimer, Qt
from PySide6.QtTest import QTest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from InstructionX_UIKit import ThemeManager
from InstructionX_UIKit.components import SpatialView
from InstructionX_UIKit.spatial import Camera, FrameMeta, RuntimePolicy
from tests.perf.medical_capture import expose, screen4k
from tests.perf.medical_display import NS, UHD, save
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import Recorder, device, environment, observe
from tests.perf.spatial_freshness import MS, new_content, periods, responsiveness, table
from tests.perf.spatial_host import pointer
from tests.perf.spatial_inputs import Inputs
from tests.perf.spatial_stream import Stream, dynamic_scene, scan_ring


SIDES = ("left", "top", "right", "bottom")
CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
CASES = ("drag", "move", *SIDES, *CORNERS, "maximize", "shape", "cross")


def geometry(case, seconds, primary, other=None):
    """由同一条四秒往复曲线驱动各边与角，固定边始终在同一位置。"""
    a = seconds*pi/2
    w, h = primary.width(), primary.height()
    snap = lambda x: round(x/4)*4
    dx = snap(w*.25*(1-cos(a))*.5)
    dy = snap(h*.30*(1-cos(a))*.5)
    if case == "drag":
        return QRect(primary)
    if case == "move":
        x, y = snap(.2*w), snap(.2*h)
        return QRect(primary.x()+snap(x*(1+sin(a))*.5), primary.y()+snap(y*(1+cos(a))*.5), w-x, h-y)
    if case == "shape":
        height = snap(h*.30)-dy
        return primary.adjusted(snap(dx*.5), snap(height*.5), -snap(dx*.5), -snap(height*.5))
    if case == "maximize":
        return primary.adjusted(snap(w*.1), snap(h*.1), -snap(w*.1), -snap(h*.1))
    if case == "cross":
        if other is None:
            raise ValueError("需要另一块真实显示屏")
        width = snap(.8*min(w, other.width()))
        height = snap(.75*min(h, other.height()))
        t = (1-cos(a))*.5
        x = primary.center().x()*(1-t)+other.center().x()*t
        y = primary.center().y()*(1-t)+other.center().y()*t
        return QRect(snap(x-width*.5), snap(y-height*.5), width, height)
    if case not in SIDES+CORNERS:
        raise ValueError("操作不存在")
    return primary.adjusted(dx if "left" in case else 0, dy if "top" in case else 0,
                            -dx if "right" in case else 0, -dy if "bottom" in case else 0)


class WindowRecorder(Recorder):
    """为几何变化产生的同步绘制记录边界。没有目标提交的几何事件不能计作视口新帧。"""

    @contextmanager
    def mutation(self):
        if self.rows is None or self.current is not None:
            yield
            return
        self.current = dict(begin=now(), targets={}, geometry=True)
        try:
            yield
        finally:
            self.current["end"] = now()
            self.rows.append(self.current)
            self.current = None

    def submit(self, name, version, **evidence):
        super().submit(name, version, **evidence)
        if self.current and self.current.get("geometry"):
            # 同一次最大化或还原可触发多轮同步显示。每次提交立即封闭时间段，
            # 剩余区间单独保留。原始呈现若仍有歧义，保持失败。
            boundary = now()
            self.current["end"] = boundary
            self.rows.append(self.current)
            self.current = dict(begin=boundary, targets={}, geometry=True)

    def _record(self, receiver, event):
        if self.current is not None and self.current.get("geometry"):
            return super(Recorder, self).notify(receiver, event)
        if (receiver is self.window.windowHandle() and event.type() in
                (QEvent.Expose, QEvent.Resize, QEvent.Move, QEvent.WindowStateChange, QEvent.DevicePixelRatioChange)):
            with self.mutation():
                return super(Recorder, self).notify(receiver, event)
        return super()._record(receiver, event)

class Action:
    def __init__(self, app, screen, other, view, case, blocks, scans):
        self.app, self.screen, self.other = app, screen, other
        self.v, self.case, self.scans = view, case, scans
        self.scene = dynamic_scene(FrameMeta(source="window", session=uuid4().hex), blocks, robot=True)
        self.full = screen.geometry()
        self.target = other.geometry() if other else None
        self.inputs, self.operations = [], []
        self.last_geometry = self.last = None
        self.version = self.wrong_pixels = 0
        self.drag = self.held = None
        self.bad_release = []
        self.step_timer = QTimer(view)
        self.step_timer.setSingleShot(True)
        self.step_timer.setTimerType(Qt.PreciseTimer)
        self.step_timer.timeout.connect(self.advance)
        self.stream = None
        view.activate_session(self.scene.meta.source, self.scene.meta.session)
        view.set_scene(self.scene)
        view.set_camera(Camera(view.width(), view.height()))
        if not view.isVisible():
            expose(view, screen)
        QTest.qWait(100)
        self.home = Camera(view.width(), view.height())
        self.device = device(view)
        view.frame_submitted.connect(self.submitted)

    def launch(self, origin, start, stop):
        self.start, self.stop = start, stop
        self.stream = Stream(self.v.open_inbox(), self.scene, self.scans, start, stop)
        self.v.event_received.connect(self.stream.receive)
        self.stream.start()
        self.step_timer.start(0)

    def submitted(self, pair):
        app = self.app
        if app.rows is None:
            return
        v = self.v
        record = v.diagnostics()["last_submission"]
        assert (record["version"], record["submitted_ns"]) == pair
        record.update(geometry=v.geometry().getRect(), screen=v.screen().name(), maximized=v.isMaximized(),
                      logical=v.size().toTuple(), actual_dpr=v.devicePixelRatioF(), active=v.isVisible())
        correct = (record["physical"] == (v.size()*v.devicePixelRatioF()).toTuple()
                   and record["logical"] == (v.camera.width, v.camera.height) and v._surface.geometry() == v.rect())
        record["consistent"] = correct
        if self.start <= pair[1] < self.stop and not correct:
            self.wrong_pixels += 1
        key = tuple(record[k] for k in ("camera_revision", "revision", "pose_ns", "scan_ns", "physical", "dpr"))
        if key != self.last:
            self.last = key
            self.version += 1
        app.submit("spatial", self.version, state=record)
        if self.step_timer.remainingTime() != 0:
            self.step_timer.start(0)

    def abort_drag(self):
        if self.drag is not None:
            pointer(self.v, QEvent.MouseButtonRelease, self.x, self.y, Qt.MiddleButton, Qt.NoButton)
            self.drag = None

    def gesture(self, t):
        """释放与上一移动事件坐标不同。释放后停留至少 120 ms 供验证精确修订。"""
        v = self.v
        if self.held is not None and t < self.held:
            return
        if self.drag is None:
            if t > (self.stop-self.start)/NS-.25:
                return
            self.x, self.y = v.width()//2, v.height()//2
            self.drag, self.before = t, v.camera
            pointer(v, QEvent.MouseButtonPress, self.x, self.y, Qt.MiddleButton, Qt.MiddleButton)
        dt = t-self.drag
        release = dt >= .72 or self.stop-now() < 220*MS
        if release:
            dx, dy = 192, -60
        else:
            dx, dy = round(dt*225)+1, round(62*sin(dt*5))
        event, button, held = ((QEvent.MouseButtonRelease, Qt.MiddleButton, Qt.NoButton) if release else
                               (QEvent.MouseMove, Qt.NoButton, Qt.MiddleButton))
        stamp = now()
        pointer(v, event, self.x+dx, self.y+dy, button, held)
        expected = self.before.orbit(dx, dy)
        equal = v.camera.basis == expected.basis and v.camera.center == expected.center
        if not equal or release and v._drag is not None:
            self.bad_release.append((t, dx, dy))
        if release:
            self.held = t+.12
            self.drag = None
        self.inputs.append(dict(input_ns=stamp, camera_revision=v._camera_revision, scope=self.scene.scope,
                                release=release, valid=equal, dx=dx, dy=dy))

    def advance(self):
        stamp = now()
        if stamp > self.stop+600*MS:
            return
        # 几何变化可能在同一次调用中发出提交，返回后保留其零延时下一帧。
        self.step_timer.start(200)
        v = self.v
        t = (stamp-self.start)/NS
        if self.case == "drag":
            if t < 0:
                v.set_camera(self.home.orbit(t*120, 0))
            else:
                self.gesture(t)
            return
        if t >= 0 and stamp < self.stop:
            rect = geometry(self.case, t, self.full, self.target)
            maximize = self.case == "maximize" and int(t*2) % 2 == 1
            key = (rect.getRect(), maximize)
            if key != self.last_geometry:
                self.last_geometry = key
                with self.app.mutation():
                    if maximize:
                        v.showMaximized()
                    else:
                        if v.isMaximized():
                            v.showNormal()
                        v.setGeometry(rect)
                self.operations.append(dict(input_ns=stamp, action=self.case, geometry=rect.getRect(),
                                            maximized=maximize, observed=v.geometry().getRect(),
                                            screen=v.screen().name(), done_ns=now()))
        v.set_camera(self.home.orbit(67*t, 75*sin(t*.42)))
        self.inputs.append(dict(input_ns=stamp, camera_revision=v._camera_revision, scope=self.scene.scope))

    def conclude(self):
        self.step_timer.stop()
        self.step_timer.deleteLater()
        self.v.frame_submitted.disconnect(self.submitted)
        self.abort_drag()
        if self.stream:
            self.stream.finish()
            self.v.drain_inbox()
            self.v.event_received.disconnect(self.stream.receive)
        if self.v.isMaximized():
            self.v.showNormal()
        self.v.setGeometry(self.full)
        QTest.qWait(350)
        assert self.v.screen() is self.screen
        assert device(self.v)["target_pixels"] == UHD

    def run(self, folder, args, env):
        folder.mkdir(parents=True)
        save(folder/"environment.json", dict(env, device=self.device, case=self.case, theme=args.theme,
                      input="local Qt mouse" if self.case == "drag" else "programmatic geometry",
                      other_screen=None if self.other is None else self.other.name(), real_pointer=False))
        info, rows, events, clock = observe(self.app, self.v, folder, self, args.seconds, args.warmup,
                                            external=not args.qt_only)
        table(folder/"operations.csv", self.operations)
        table(folder/"inputs.csv", self.inputs)
        start, stop = clock["start_ns"], clock["stop_ns"]
        errors = info["issues"]
        info["producer"] = self.stream.summary(folder)
        errors.extend(info["producer"]["issues"])
        info.update(wrong_pixels=self.wrong_pixels, incorrect_positions=self.bad_release[:10], case=self.case,
                    operations=len(self.operations), passed=False, seconds=(stop-start)/NS)
        if self.bad_release:
            errors.append("位置与手势总位移不一致")
        if self.wrong_pixels:
            errors.append("相机、表面或物理尺寸不一致")
        if self.case != "drag" and len(self.operations) < min(10, int(args.seconds)):
            errors.append("几何变更不足")
        if not events:
            save(folder/"summary.json", info)
            return info
        data, tail, stats = new_content(rows, events, start, stop)
        table(folder/"display_joined.csv", data)
        info["display"] = stats
        if not stats["initial_available"] or not stats["frames"]:
            errors.append("缺少首帧或实显数据")
        screens = sorted({r["screen"] for r in data})
        info.update(screens=screens, dpr=sorted({r["dpr"] for r in data}),
                    inconsistent_frames=sum(not r["consistent"] for r in data),
                    physical_sizes=len({r["physical"] for r in data}))
        if self.case == "cross" and (self.other.name() not in screens or self.screen.name() not in screens):
            errors.append("未在两块屏幕均出现有效画面")
        if self.case == "maximize" and {r["maximized"] for r in data} != {True, False}:
            errors.append("最大化或还原未显示")
        response = info["feedback"] = responsiveness(self.inputs, data+tail, start, stop)
        if self.case == "drag":
            releases = [r for r in self.inputs if r.get("release")]
            report = info["release"] = responsiveness(releases, data+tail, start, stop)
            if (report["outcomes"].get("exact", 0) != report["count"]
                    or report["outcomes"].get("unseen") or report["count"] < int(args.seconds*.85)):
                errors.append("释放落点未精确呈现")
        else:
            info["mutation"] = periods([r["done_ns"]-r["input_ns"] for r in self.operations])
        if response["outcomes"].get("unseen"):
            errors.append("输入缺少可见响应")
        info["rate_ok"] = bool(stats["fps"] >= 60 and stats["intervals"]["p95_ms"] <= 16.67
                              and stats["intervals"]["p99_ms"] <= 33.33 and info["max_event_ms"] < 100)
        info["eligible"] = not env["patch_digest"] and args.seconds >= 30 and args.limit is None
        info["passed"] = bool(info["eligible"] and not errors and info["rate_ok"])
        save(folder/"summary.json", info)
        return info


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("actions", nargs="+", choices=(*CASES, "all"))
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--warmup", type=float, default=5)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--out", type=Path, default=Path("temp/spatial-evidence"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--qt-only", action="store_true")
    args = parser.parse_args()
    if min(args.seconds, args.warmup, args.rounds) <= 0:
        parser.error("时长与轮数必须为正数")
    app = WindowRecorder.instance() or WindowRecorder([])
    if app.platformName() in ("offscreen", "minimal"):
        raise RuntimeError("请使用实际桌面")
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    ThemeManager.instance().set_mode(args.theme)
    source = Inputs("S1", limit=args.limit)
    blocks, digest = source.static()
    scans = scan_ring()
    primary = screen4k(app)
    other = next((s for s in app.screens() if s is not primary), None)
    env = dict(environment(app, args.theme, primary, source), hash=digest, count=source.count)
    view = SpatialView()
    view.set_runtime_policy(RuntimePolicy(mode="simulation", synchronized=True))
    view.set_config(point_size=2, color_mode="height", height_range=(0., 4.))
    for layer in ("axes", "ground", "scale", "legend"):
        view.set_layer_visible(layer, True)
    failed = []
    with checked_callbacks():
        try:
            for case in CASES if "all" in args.actions else args.actions:
                if case == "cross" and other is None:
                    failed.append(case)
                    print("[未覆盖] 需要第二块显示器", flush=True)
                    continue
                for i in range(args.rounds):
                    directory = args.out/f"{case}-{i+1:02}-{uuid4().hex[:8]}"
                    print(f"[开始] {directory}", flush=True)
                    action = Action(app, primary, other, view, case, blocks, scans)
                    info = action.run(directory, args, env)
                    if not info["passed"]:
                        failed.append(directory.name)
                    print(f"[完成] {case} {info.get('display', {}).get('fps')} FPS，"
                          f"最长 {info['max_event_ms']:.1f} ms，问题 {info['issues'][:4]}", flush=True)
        finally:
            dispose(view)
    if failed:
        print(f"[未验收] {failed}", flush=True)
    return int(bool(failed) and args.limit is None and args.seconds >= 30 and not args.qt_only)


if __name__ == "__main__":
    raise SystemExit(main())
