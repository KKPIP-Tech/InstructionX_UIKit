# -*- coding: utf-8 -*-
"""测试进程专用的物理 4K 窗口、Qt 更新区间、系统显示跟踪及版本记录。"""

import hashlib
import json
from pathlib import Path
import platform
import subprocess
from time import perf_counter_ns as now

from PySide6 import __version__
from PySide6.QtCore import QEvent, QEventLoop, QTimer, Qt, qVersion
from PySide6.QtTest import QTest

from tests.perf.medical_display import NS, UHD, match, save
from tests.perf.native_screen import read_window_client
from tests.perf.presentmon_service import trace
from tests.perf.qt_frame_probe import EventStats, ProfiledApplication, device_info
from tests.perf.qt_workspace import passive
from tests.perf.run_realtime import process_sample


class Recorder(ProfiledApplication):
    """一轮更新只容许同一目标更新一次，提交记录携带真实可见数据版本。"""

    window = None
    current = None
    rows = None

    def notify(self, receiver, event):
        if self.rows is None:
            return super().notify(receiver, event)
        start = now()
        try:
            return self._record(receiver, event)
        finally:
            stop = now()
            if start < self.end_ns and stop >= self.start_ns:
                self.maximum = max(self.maximum, stop-start)

    def _record(self, receiver, event):
        if receiver is not self.window or event.type() != QEvent.UpdateRequest:
            return super().notify(receiver, event)
        if self.current is not None:
            self.errors.append("嵌套更新无法唯一定位")
            return super().notify(receiver, event)
        record = dict(begin=now(), targets={})
        self.current = record
        try:
            return super().notify(receiver, event)
        finally:
            record["end"] = now()
            try:
                self.before_flush()
            finally:
                self.rows.append(record)
                self.current = None

    def before_flush(self):
        """可扩展为核对本次事件中完成普通控件重绘的内容。"""

    def submit(self, name, version, **evidence):
        if self.rows is None:
            return
        if self.current is None:
            self.errors.append(f"{name} 提交不在主窗口更新内")
            return
        region = self.current["targets"]
        if name in region:
            self.errors.append(f"{name} 单次更新有多次提交")
        region[name] = dict(submitted=now(), version=version, **evidence)


def _capture_revisions(git):
    """按实际测试分支记录版本，并确认合并后只有 tests 目录允许不同。"""
    # 保留原先分离 HEAD 恰好指向 uniform_test 最新提交的采集方式。
    branch = git("branch", "--show-current") or "uniform_test"
    source = {"uniform_test": "uniform_style", "test": "dev"}.get(branch)
    if source is None:
        raise RuntimeError("实窗采集需要在 uniform_test 或 test 分支运行")
    src, test, head = git("rev-parse", f"refs/heads/{source}", f"refs/heads/{branch}", "HEAD").splitlines()
    if head != test or git("merge-base", src, test) != src:
        raise RuntimeError(f"请先将 {source} 合入 {branch}，再从该测试分支的最新提交采集")
    if git("diff", "--name-only", "--ignore-submodules=none", src, test, "--", ".", ":(exclude)tests"):
        raise RuntimeError(f"{branch} 与 {source} 在 tests 目录外存在差异")
    return src, test


def identity():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()
    src, test = _capture_revisions(git)
    dirty = git("status", "--porcelain", "--untracked-files=all")
    patch = None
    if dirty:
        patch = hashlib.sha256(subprocess.check_output(["git", "diff", "HEAD", "--binary"]))
        for name in git("ls-files", "--others", "--exclude-standard").splitlines():
            patch.update(name.encode())
            patch.update(Path(name).read_bytes())
        patch = patch.hexdigest()
    build = src[:12]+"-"+test[:12]+("-"+patch[:12] if patch else "")
    return dict(source_sha=src, test_sha=test, build_id=build, patch_digest=patch)


def configuration(app, screen, metadata):
    dpr = screen.devicePixelRatio()
    hz = screen.refreshRate()
    if not all(metadata.get(name) for name in ("cpu", "gpu", "driver", "graphics_api", "power")):
        raise ValueError("需要记录实际设备和供电配置")
    meta = {**metadata, "python": platform.python_version(), "pyside": __version__, "qt": qVersion(),
            "os": platform.platform(), "platform": app.platformName(), "dpr": dpr,
            "theme": "light", "size": UHD, "hz": hz}
    key = hashlib.sha256(json.dumps(meta, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return dict(config_id="physical-"+key, platform=meta, refresh_millihz=round(1000*hz),
                hardware=meta["gpu"]+" / "+meta["cpu"], **identity())


def screen4k(app):
    for screen in app.screens():
        if (screen.geometry().size()*screen.devicePixelRatio()).toTuple() == UHD:
            return screen
    raise RuntimeError("没有物理 3840×2160 屏幕，拒绝缩小测试")


def expose(window, screen):
    window.setWindowFlag(Qt.FramelessWindowHint)
    passive(window)
    window.setWindowFlag(Qt.WindowStaysOnBottomHint)
    window.setScreen(screen)
    window.setGeometry(screen.geometry())
    window.show()
    assert QTest.qWaitForWindowExposed(window, 4000)
    QTest.qWait(150)
    assert window.screen() is screen
    assert (window.size()*window.devicePixelRatioF()).toTuple() == UHD


def capture(window, path):
    image = read_window_client(window)
    if image.size().toTuple() != UHD or not image.save(str(path)):
        raise ValueError("无法确认测试窗口完整物理尺寸")
    return image


def check_view(view, expected, platform_info=None):
    state = view.render_info()
    if state["backend"] not in ("rhi", "canvas") or state["failure"]:
        raise ValueError("没有实际设备视口")
    device = device_info(view._surface)
    assert tuple(device["target_pixels"]) == expected == (view.size()*view.devicePixelRatioF()).toTuple()
    if platform_info and (device["device"] != platform_info["gpu"] or device["api"] != platform_info["graphics_api"]):
        raise ValueError("实际设备与预登记配置不一致")
    return device


def observe(app, window, directory, duration, *, prepare, launch, conclude, warmup=2*NS, drain=NS):
    """对每轮独立启动跟踪，留出预热和排空区间。结束后再解码和落盘。"""
    rows = []
    resources = []
    directory.mkdir(parents=True, exist_ok=False)
    capture(window, directory/"initial.png")
    loop = QEventLoop()
    sampler = QTimer()
    sampler.timeout.connect(lambda: resources.append(process_sample()))
    end_timer = QTimer()
    end_timer.setTimerType(Qt.PreciseTimer)
    end_timer.setSingleShot(True)
    end_timer.timeout.connect(loop.quit)
    profiler = EventStats()
    with trace() as query:
        prepare()
        resources.append(process_sample())
        app.window = window
        app.errors = []
        app.profiler = profiler
        origin = now()
        start = origin + warmup
        stop = start + duration
        app.maximum = 0
        app.start_ns, app.end_ns = start, stop
        app.rows = rows
        sampler.timeout.connect(query.drain)
        try:
            sampler.start(1000)
            end_timer.start((warmup + duration + drain + 999999)//1000000)
            launch(origin, start, stop)
            loop.exec()
        finally:
            sampler.stop()
            end_timer.stop()
            app.profiler = app.window = app.rows = None
            conclude()
        finished = now()
        if finished < stop:
            raise RuntimeError("提前退出测量")
        resources.append(process_sample())
        query.finish(window, finished)
        capture(window, directory/"final.png")
        events, issues = match(rows, query.frames(), query.frequency, start, stop, directory/"display.csv")
        issues.extend(app.errors)
        if not window.isVisible() or window.isMinimized() or not window.windowHandle().isExposed():
            issues.append("窗口已不可见")
        if (window.size()*window.devicePixelRatioF()).toTuple() != UHD:
            issues.append("窗口尺寸改变")
        clock = dict(qpc_hz=query.frequency, pid=query.pid, api=query.revision,
                     origin_ns=origin, start_ns=start, stop_ns=stop, finished_ns=finished,
                     clock="perf_counter_ns=QPC", source_resolution_ns=(NS+query.frequency-1)//query.frequency)
    save(directory/"clock.json", clock)
    save(directory/"app.json", dict(updates=rows, slow=profiler.events, resources=resources, issues=issues))
    base = dict(start_ns=start, duration_ns=duration, clock_id="QPC", capture="external_display",
                content_verified=not issues, full_quality=not issues,
                display_trace=directory.name+"/display.csv", app_trace=directory.name+"/app.json")
    return rows, events, base, app.maximum, finished, issues
