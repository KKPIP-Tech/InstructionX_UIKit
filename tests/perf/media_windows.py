# -*- coding: utf-8 -*-
"""动态原生 4K 视频的窗口操作。使用真实屏幕、程序驱动的几何变化和独立实显追踪。"""

from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns as now

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PySide6 import __version__
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit import ThemeManager
from tests.perf.media_capture import MediaRecorder, observe
from tests.perf.media_video import Video
from tests.perf.medical_capture import expose, identity, screen4k
from tests.perf.medical_display import NS, UHD, save
from tests.perf.qt_frame_probe import device_info
from tests.perf.qt_workspace import dispose
from tests.perf.spatial_capture import hardware
from tests.perf.spatial_windows import CORNERS, SIDES, WindowRecorder, geometry


CASES = ("move", *SIDES, *CORNERS, "cross", "maximize")


class Recorder(WindowRecorder, MediaRecorder):
    """记录几何变化时嵌套在窗口事件中的同步提交。"""

    def boundary(self):
        if self.current and self.current.get("geometry"):
            tick = now()
            self.current["end"] = tick
            self.rows.append(self.current)
            self.current = dict(begin=tick, targets={}, geometry=True)

    def notify(self, receiver, event):
        if self.rows is not None and receiver is self.window.windowHandle() and event.type() in (
                QEvent.Expose, QEvent.Resize, QEvent.Move, QEvent.WindowStateChange, QEvent.DevicePixelRatioChange):
            with self.mutation():
                # 嵌套窗口系统事件可同步触发仅合成无新视频的 Present，按真实事件划分。
                self.boundary()
                try:
                    return MediaRecorder.notify(self, receiver, event)
                finally:
                    self.boundary()
        return MediaRecorder.notify(self, receiver, event)

    def _record(self, receiver, event):
        if self.current is not None and self.current.get("geometry"):
            return QApplication.notify(self, receiver, event)
        return super()._record(receiver, event)


class WindowVideo(Video):
    def __init__(self, app, main, other, case):
        super().__init__(app, "A2", 60)
        self.case = case
        self.home = main.geometry()
        self.other = other.geometry() if other else None
        self.screens = [main.name()]
        if case == "cross":
            self.screens.append(other.name())
        self.operations = []
        self.last = None
        self.expected = {}
        self.clicks = []
        self.viewer.pointer_clicked.connect(self.clicks.append)

    def launch(self, origin, start, stop):
        self.start, self.stop = start, stop
        super().launch(origin, start, stop)

    def advance(self, n, image, arrival):
        t = now()
        if self.start <= t < self.stop:
            elapsed = (t-self.start)/NS
            rect = geometry(self.case, elapsed, self.home, self.other)
            maximize = self.case == "maximize" and bool(int(elapsed*2) % 2)
            key = rect.getRect(), maximize
            if key != self.last:
                self.last = key
                w = self.viewer
                with self.app.mutation():
                    if maximize:
                        w.showMaximized()
                    else:
                        if w.isMaximized():
                            w.showNormal()
                            self.app.boundary()
                        if w.geometry() != rect:
                            w.setGeometry(rect)
                self.operations.append(dict(at_ns=t, requested=key, done_ns=now(), actual=w.geometry().getRect(),
                                            screen=w.screen().name(), dpr=w.devicePixelRatioF()))
        self.expected[n] = arrival
        if len(self.expected) > 16:
            del self.expected[next(iter(self.expected))]
        super().advance(n, image, arrival)

    def painted(self, frame):
        if self.origin is None:
            return
        w = self.viewer
        surface = w._picture.surface
        if w.render_stats()["backend"] != "rhi":
            self.app.errors.append("操作期间退回软件")
            return
        actual = surface.renderTarget().pixelSize().toTuple()
        v = w.viewport()
        expected = (v.size()*v.devicePixelRatioF()).toTuple()
        size = v.size().toTuple()
        center = size[0]/2, size[1]/2
        hit = w.map_to_source(center)
        valid = (actual == expected and w.size() == v.size() and w._shown.viewport == size and hit
                 and hit.pixel == (1920, 1080) and hit.frame_id == frame.frame_id)
        self.app.submit("video", frame.frame_id, arrival=self.expected.get(frame.frame_id),
                        pts_ns=self.origin+int(frame.pts*NS), logical=size, actual=actual, expected=expected,
                        screen=w.screen().name(), dpr=v.devicePixelRatioF(), valid=bool(valid),
                        maximized=w.isMaximized(), geometry=w.geometry().getRect())

    def conclude(self):
        super().conclude()
        w = self.viewer
        if w.isMaximized():
            w.showNormal()
        w.setGeometry(self.home)
        QTest.qWait(350)
        self.check_pixel()

    def check_pixel(self):
        """Qt 实际鼠标事件经过控件输入路径，不移动系统指针。"""
        w = self.viewer
        v = w.viewport()
        pos = v.rect().toRectF().center()
        frame = w.displayed_frame
        for kind, held in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
            self.app.sendEvent(v, QMouseEvent(kind, pos, v.mapToGlobal(pos), Qt.LeftButton, held, Qt.NoModifier))
        if (frame is None or len(self.clicks) != 1 or self.clicks[0].frame_id != frame.frame_id
                or self.clicks[0].pixel != (1920, 1080)):
            self.app.errors.append("恢复后的实际点击没有命中当前帧中心")
        if w.screen().name() != self.screens[0] or device_info(w._picture.surface)["target_pixels"] != UHD:
            self.app.errors.append("恢复后设备尺寸或屏幕异常")

    def result(self):
        result = super().result()
        result.update(action=self.case, operations=len(self.operations), expected_screens=self.screens,
                      restore_hits=[(hit.frame_id, hit.pixel) for hit in self.clicks])
        return result


def validate(folder, report):
    """仅使用实显帧核对屏幕、几何、拾取和还原。"""
    import csv
    import json

    def load(name):
        return json.loads((folder/name).read_text("utf8"))

    updates = load("updates.json")
    clock = load("clock.json")
    marks = []
    with (folder/"display.csv").open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            if not row["update"] or not row["display_ns"]:
                continue
            stamp = int(row["display_ns"])
            if clock["start_ns"] <= stamp < clock["stop_ns"]:
                target = updates[int(row["update"])]["targets"].get("video")
                if target:
                    marks.append(target)
    state = report["scene"]
    missing = sum(not d["valid"] for d in marks)
    dprs = sorted({d["dpr"] for d in marks})
    screens = sorted({d["screen"] for d in marks})
    issues = list(report["issues"])
    if not marks or missing:
        issues.append("没有有效画面或存在尺寸、命中不一致的画面")
    if not set(state["expected_screens"]).issubset(screens):
        issues.append("未经过全部指定屏幕")
    if state["action"] == "cross" and len(dprs) < 2:
        issues.append("未显示两种不同的屏幕密度")
    if state["action"] == "maximize" and {d["maximized"] for d in marks} != {True, False}:
        issues.append("未显示最大化和还原状态")
    if state["operations"] < min(10, int(report["duration_ns"]/NS)):
        issues.append("几何变化次数不足")
    if report["long_tasks"] or report["stalls_100ms"]:
        issues.append("存在至少一次 100 ms 长任务或实显停顿")
    gap = report["display_interval_ns"]
    if (report["displayed_fps"] < 60 or (gap["p95"] or NS) > 16_670_000 or
            (gap["p99"] or NS) > 33_330_000):
        issues.append("实显帧率或间隔超限")
    return dict(action=state["action"], screens=screens, dpr=dprs, operations=state["operations"],
                samples=len(marks), inconsistent=missing, sizes=len({tuple(d["actual"]) for d in marks}),
                fps=report["displayed_fps"], content=report["new_fps"], gaps=gap,
                max_task_ns=report["max_task_ns"], issues=issues, collector_loss=report["collector_loss"])


def screens(app, case):
    main = screen4k(app)
    other = next((s for s in app.screens() if s.devicePixelRatio() != main.devicePixelRatio()), None)
    if case == "cross" and other is None:
        raise ValueError("没有两种不同密度的真实显示器")
    return main, other


def snapshot(win, app, case, folder):
    """离开测量区间再抽取几何变化后的真实客户区，避免截图占用被测时长。"""
    from tests.perf.spatial_capture import capture
    main, other = screens(app, case)
    rect = main.geometry()
    alt = other.geometry() if other else None
    images = []
    for i, phase in enumerate((.5, 2., 3.5)):
        if case == "maximize" and i == 1:
            win.showMaximized()
        else:
            if win.isMaximized():
                win.showNormal()
            win.setGeometry(geometry(case, phase, rect, alt))
        QTest.qWait(300)
        out = capture(win, folder/f"position-{i}.png")
        expected = (win.size()*win.devicePixelRatioF()).toTuple()
        out.update(screen=win.screen().name(), dpr=win.devicePixelRatioF(), expected=expected,
                   valid=out["physical"] == expected and out["std"] > 1 and out["black"] < .99)
        images.append(out)
    save(folder/"positions.json", images)
    return images


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES+("all",))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--warmup", type=float, default=5)
    parser.add_argument("--diagnostic", action="store_true")
    args = parser.parse_args()
    if min(args.seconds, args.warmup, args.rounds) <= 0:
        parser.error("时间和轮数必须为正数")
    if not args.diagnostic and (args.seconds < 30 or args.rounds < 5 or args.warmup < 5):
        parser.error("不足五轮、预热五秒或观测三十秒，仅能用于诊断")
    if __version__ != "6.12.0":
        parser.error("请使用锁定的 PySide6")
    app = Recorder([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    if app.platformName() in ("minimal", "offscreen"):
        parser.error("窗口操作要求真实桌面")
    args.output.mkdir(parents=True, exist_ok=False)
    meta = dict(**identity(), **hardware(), version=__version__, platform=app.platformName(),
                screens=[(s.name(), s.geometry().getRect(), s.devicePixelRatio(), s.refreshRate())
                         for s in app.screens()], command=sys.argv, diagnostic=args.diagnostic)
    save(args.output/"configuration.json", meta)
    summary = []
    for case in CASES if args.case == "all" else (args.case,):
        for i in range(1, args.rounds+1):
            primary, secondary = screens(app, case)
            scene = WindowVideo(app, primary, secondary, case)
            try:
                expose(scene.viewer, primary)
                scene.devices()
                folder = args.output/case/f"round-{i:02d}"
                report = observe(app, scene, folder, round(args.warmup*NS), round(args.seconds*NS))
                save(folder/"geometry.json", scene.operations)
                row = validate(folder, report)
                if i == 1:
                    positions = snapshot(scene.viewer, app, case, folder)
                    if not all(x["valid"] for x in positions):
                        row["issues"].append("几何变化后客户区像素或尺寸异常")
                row.update(round=i, device=report["scene"]["device"])
                summary.append(row)
                save(args.output/"summary.json", summary)
                print(case, i, row["fps"], row["dpr"], row["inconsistent"], row["issues"], flush=True)
            finally:
                dispose(scene.viewer)
    return int(any(row["issues"] for row in summary))


if __name__ == "__main__":
    raise SystemExit(main())
