# -*- coding: utf-8 -*-
"""十六图同屏长稳与资源边界诊断。

测试数据全部由本脚本生成。脚本通过 ``ChartWidget`` 公共 API 创建 4×4
图表，连续刷新指定时长，记录帧信号、同步／绘制耗时和 QWidget 数量。
它用于补齐路线图中的 16 图同屏可复现报告，不替代 PresentMon 或真实 4K
发布门禁。
"""

import argparse
from array import array
import csv
from datetime import datetime, timezone
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
if __name__ == "__main__":
    os.environ.pop("QT_QPA_PLATFORM", None)

import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, Qt, QTimer, qVersion
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGridLayout, QMainWindow, QWidget
from shiboken6 import isValid

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_frame_probe import EventStats, ProfiledApplication, device_info, position_window
from tests.perf.run_realtime import SEED, frame_metrics, process_sample, timing_summary


def make_chart(index: int, parent: QWidget) -> tuple[ChartWidget, list[np.ndarray]]:
    rng = np.random.default_rng(SEED + index)
    x = np.arange(2_000, dtype=np.float64)
    data: list[np.ndarray] = []
    series = []
    for series_index in range(2):
        values = (np.sin(x / (70 + series_index * 13) + index)
                  + 0.25 * np.cos(x / 19 + series_index)
                  + rng.normal(0, 0.015, len(x)))
        data.append(values)
        series.append({"type": "line", "name": f"图 {index + 1}/系列 {series_index + 1}",
                       "data": values, "showSymbol": False})
    chart = ChartWidget(parent)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value", "min": -2, "max": 2},
                      "series": series})
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    chart.setMinimumSize(180, 120)
    return chart, data



def verify_charts(charts, tick):
    """测量区间外检查全部系列与 Canvas 目标，避免把额外抓帧计为提交。"""
    from PySide6.QtCanvasPainter import QCanvasPainterWidget

    contrast = []
    for index, (chart, data) in enumerate(charts):
        series = chart.option()["series"]
        if len(series) != len(data) or not chart.isVisible():
            raise AssertionError(f"图 {index} 可见性或系列数量异常")
        for slot, values in enumerate(data):
            expected = np.roll(values, tick + index + slot) if tick is not None else values
            if not np.array_equal(series[slot]["data"], expected):
                raise AssertionError(f"图 {index} 系列 {slot} 数据与最后一次写入不一致")
        image = QCanvasPainterWidget.grabFramebuffer(chart._viewport)
        if image.isNull():
            raise AssertionError(f"图 {index} 帧缓冲读取失败")
        image = image.convertToFormat(QImage.Format_RGBA8888)
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)
        std = float(pixels[:, :image.width(), :3].std())
        if not math.isfinite(std) or std < 2:
            raise AssertionError(f"图 {index} 帧缓冲接近纯色")
        contrast.append(std)
    return contrast


class FrameSamples:
    """使用连续的双精度缓冲，资源报告单独列出原始采样的有效字节数。"""

    def __init__(self):
        self.data = array("d")

    def append(self, stamp, tick, sync, paint):
        self.data.extend((stamp, tick, sync, paint))

    def __len__(self):
        return len(self.data) // 4

    def __iter__(self):
        it = iter(self.data)
        return zip(it, it, it, it)

    @property
    def start(self):
        return self.data[0]


def summarize_frames(rows, seconds):
    """分别核算每个视口的时间戳，任何单图失败都使本轮失败。"""
    metrics = {}
    for index, frames in enumerate(rows):
        times = [sample[0] for sample in frames]
        summary = frame_metrics(f"chart_{index}", times)
        summary["at_least_100_ms"] = sum((b - a) >= 0.1 for a, b in zip(times, times[1:]))
        summary["requested_span"] = summary.get("seconds", 0) >= seconds
        summary["pass"] = bool(summary["pass"] and summary["requested_span"]
                               and not summary["at_least_100_ms"])
        metrics[str(index)] = summary
    return metrics


def write_trace(path, frames, started, ticks):
    """按视口、提交时间写逐帧记录，数据生产节拍单列。"""
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("chart", "frame", "submission_ms", "gap_ms", "latest_producer_tick",
                         "last_sync_ms", "last_paint_ms"))
        for index, samples in enumerate(frames):
            previous = None
            for number, (stamp, tick, sync, paint) in enumerate(samples):
                gap = (stamp - previous) * 1000 if previous is not None else ""
                writer.writerow((index, number, (stamp - started) * 1000, gap, int(tick), sync, paint))
                previous = stamp
    producer = path.with_suffix(".ticks.csv")
    with producer.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("tick", "start_ms", "work_ms"))
        for tick, stamp, duration in ticks:
            writer.writerow((tick, (stamp - started) * 1000, duration))
    result = {}
    for file in (path, producer):
        with file.open("rb") as stream:
            result[file.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


class WallRun:
    """同一组图贯穿所有测量轮次，轮间清理采样，不重建视口。"""

    def __init__(self, window, charts, args):
        self.window, self.charts, self.args = window, charts, args
        self.tick = 0
        self.recording = False
        self.producer = QTimer(window)
        self.producer.setTimerType(Qt.PreciseTimer)
        self.producer.setInterval(args.interval)
        self.producer.timeout.connect(self.update)
        self.resources = QTimer(window)
        self.resources.setInterval(1000)
        self.resources.timeout.connect(self.sample)
        self.loop = QEventLoop(window)
        self.guard = QTimer(window)
        self.guard.setSingleShot(True)
        self.guard.timeout.connect(self.loop.quit)
        self.errors = []
        self.links = []
        for index, (chart, _) in enumerate(charts):
            view = chart._viewport
            self.links.append(view.frameSubmitted.connect(
                lambda i=index: self.frame(i)))
            self.links.append(view.renderFailed.connect(
                lambda i=index: self.errors.append(f"图 {i} 提交失败")))

    def update(self):
        start = time.perf_counter()
        for index, (chart, data) in enumerate(self.charts):
            for series_index, values in enumerate(data):
                array = np.roll(values, self.tick + index + series_index)
                if not chart.set_stream_data(array, series=series_index):
                    raise AssertionError(f"图 {index} 系列 {series_index} 更新被拒绝")
        if self.recording:
            self.ticks.append((self.tick, start, (time.perf_counter() - start) * 1000))
        self.tick += 1

    def frame(self, index):
        if not self.recording:
            return
        now = time.perf_counter()
        view = self.charts[index][0]._viewport
        sync, paint = view.sync_times, view.paint_times
        samples = self.frames[index]
        samples.append(now, self.tick - 1, sync[-1] if sync else math.nan,
                       paint[-1] if paint else math.nan)
        if now - samples.start >= self.args.seconds:
            self.finished.add(index)
            if len(self.finished) == len(self.charts):
                self.loop.quit()

    def sample(self):
        sample = process_sample()
        sample["widgets"] = len(self.window.findChildren(QWidget))
        sample["exposed"] = self.window.windowHandle().isExposed()
        sample["visible"] = sum(chart.isVisible() for chart, _ in self.charts)
        sample["producer_tick"] = self.tick
        sample["size"] = self.window.size().toTuple()
        sample["dpr"] = self.window.devicePixelRatioF()
        sample["screen"] = self.window.screen().name()
        sample["frame_trace_bytes"] = sum(len(row.data) * row.data.itemsize for row in self.frames)
        self.samples.append(sample)

    def close(self):
        self.producer.stop()
        self.resources.stop()
        self.guard.stop()
        for link in self.links:
            QCoreApplication.disconnect(link)
        self.links.clear()

    def run(self, index, trace):
        self.frames = [FrameSamples() for _ in self.charts]
        self.ticks, self.samples = [], []
        self.finished = set()
        self.errors.clear()
        self.sample()
        start = time.perf_counter()
        app = QApplication.instance()
        profile = EventStats() if self.args.profile_events else None
        if profile is not None:
            app.profiler = profile
        self.recording = True
        self.guard.start(math.ceil((self.args.seconds + 15) * 1000))
        self.resources.start()
        self.producer.start()
        try:
            self.loop.exec()
        finally:
            if profile is not None:
                app.profiler = None
            self.recording = False
            self.guard.stop()
            self.resources.stop()
            self.producer.stop()
        elapsed = time.perf_counter() - start
        self.sample()
        if len(self.finished) != 16:
            self.errors.append("超时或提前结束，部分视口记录跨度不足")
        if not self.ticks:
            self.errors.append("没有测量期内的数据更新")
        counts = [s["widgets"] for s in self.samples]
        stable = len(set(counts)) == 1
        if not stable:
            self.errors.append("窗口内 QWidget 数量发生变化")
        if any(not s["exposed"] or s["visible"] != 16 for s in self.samples):
            self.errors.append("窗口或部分视口在测量期间不可见")
        screen = app.primaryScreen()
        if any(s["size"] != (1600, 1000) or s["dpr"] != screen.devicePixelRatio()
               or s["screen"] != screen.name() for s in self.samples):
            self.errors.append("窗口尺寸、屏幕或 DPR 与预定条件不同")
        metrics = summarize_frames(self.frames, self.args.seconds)
        if not all(m["requested_span"] for m in metrics.values()):
            self.errors.append("视口采样跨度不足")
        # 此处为结束后检查，不计入测量。先保留原始数据，即使核对失败也能复查。
        digests = write_trace(trace, self.frames, start, self.ticks)
        contrast = []
        try:
            QTest.qWait(80)
            contrast = verify_charts(self.charts, self.tick - 1)
        except (AssertionError, RuntimeError) as exc:
            self.errors.append(str(exc))

        def timings(column):
            return {str(i): timing_summary(row[column] for row in frames
                                           if math.isfinite(row[column]))
                    for i, frames in enumerate(self.frames)}

        work = timing_summary(t[2] for t in self.ticks)
        functional = not self.errors
        performance = (all(m["pass"] for m in metrics.values())
                       and (profile is None or profile.longest < 100)
                       and work.get("max_ms", math.inf) < 100)
        result = {
            "round": index, "record_seconds": self.args.seconds, "elapsed_seconds": elapsed,
            "producer_ticks": len(self.ticks), "producer_work": work,
            "producer_interval_ms": self.args.interval,
            "longest_event_ms": profile.longest if profile is not None else None,
            "slow_events": profile.events if profile is not None else [],
            "metrics": metrics, "trace": trace.name, "sha256": digests,
            "sync_timing_ms": timings(2), "paint_timing_ms": timings(3),
            "all_frame_samples": sum(m["frames"] for m in metrics.values()),
            "resources": self.samples, "widget_before": counts[0], "widget_after": counts[-1],
            "widget_stable": stable, "target_rgb_std": contrast, "errors": list(self.errors),
            "functional_pass": functional, "performance_pass": performance,
            "pass": functional and performance,
        }
        self.frames.clear()
        self.ticks.clear()
        gc.collect()
        result["after_trace_release"] = process_sample()
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warmup", type=float, default=1.0)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--interval", type=int, default=16)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--profile-events", action="store_true", help="记录最长的 Qt 事件和线程 CPU 时间")
    parser.add_argument("--output", type=Path, help="报告路径，逐轮 CSV 写到同一目录")
    args = parser.parse_args()
    if (not math.isfinite(args.warmup) or not math.isfinite(args.seconds)
            or args.warmup < 0 or args.seconds <= 0 or args.interval <= 0 or args.rounds < 1):
        parser.error("预热必须非负，采样时长、间隔和轮数必须为正且有限")
    app_type = ProfiledApplication if args.profile_events else QApplication
    app = QApplication.instance() or app_type([])
    if args.profile_events and not isinstance(app, ProfiledApplication):
        raise RuntimeError("事件诊断需独立进程")
    ThemeManager.instance().apply(app)
    app.setQuitOnLastWindowClosed(False)
    source = subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip()
    test = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    stamp = datetime.now(timezone.utc)
    path = args.output or (ROOT / "temp" / "performance" / source / "multi-chart-wall"
                           / stamp.strftime("%Y%m%dT%H%M%S%f") / "report.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or any(path.with_suffix(f".{i:02}.csv").exists()
                            or path.with_suffix(f".{i:02}.ticks.csv").exists()
                            for i in range(1, args.rounds + 1)):
        parser.error("输出文件已经存在，请指定新的报告名以保留先前记录")
    report = {
        "source_sha": source, "test_sha": test, "time_utc": stamp.isoformat(),
        "os": platform.platform(), "python": platform.python_version(),
        "qpa": app.platformName(), "qt": qVersion(), "seed": SEED,
        "scope": "4×4 同屏，每图两条折线，每条 2000 点，按视口分别记录 frameSubmitted",
        "note": "每次提交附最近的同步和绘制记录。数据生产编号不证明该帧已经呈现。"
                "不测外部呈现、物理鼠标和 GPU 利用率。",
        "warmup_seconds": args.warmup, "record_seconds": args.seconds,
        "profile_events": args.profile_events,
        "rounds": args.rounds, "producer_interval_ms": args.interval,
        "cases": [], "status": "incomplete", "pass": False,
    }

    def save():
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"原始报告 {path}", flush=True)
    save()
    window = QMainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.setWindowFlag(Qt.WindowTransparentForInput)
    window.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    central = QWidget(window)
    layout = QGridLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    window.setCentralWidget(central)
    charts = [make_chart(i, central) for i in range(16)]
    for i, (chart, _) in enumerate(charts):
        layout.addWidget(chart, i // 4, i % 4)
    position_window(window, app.primaryScreen(), 1600, 1000)
    window.show()
    runner = None
    try:
        if not QTest.qWaitForWindowExposed(window, 5000):
            raise RuntimeError("窗口未在桌面实际显示")
        QTest.qWait(250)
        if window.screen() is not app.primaryScreen() or window.size().toTuple() != (1600, 1000):
            position_window(window, app.primaryScreen(), 1600, 1000)
            QTest.qWait(250)
        if window.screen() is not app.primaryScreen() or window.size().toTuple() != (1600, 1000):
            raise RuntimeError("测量前无法在主屏幕建立 1600 × 1000 的窗口")
        if any(chart._viewport.active_backend() != "canvas-widget" for chart, _ in charts):
            raise RuntimeError("该项只记录自动选择 API 的直接 Canvas 视口")
        report.update({
            "window": window.size().toTuple(), "dpr": window.devicePixelRatioF(),
            "screen": window.screen().geometry().getRect(), "hz": window.screen().refreshRate(),
            "devices": [device_info(chart._viewport) for chart, _ in charts],
            "initial_target_rgb_std": verify_charts(charts, None),
        })
        save()
        runner = WallRun(window, charts, args)
        if args.warmup:
            runner.producer.start()
            QTest.qWait(math.ceil(args.warmup * 1000))
            runner.producer.stop()
            QTest.qWait(75)
            if runner.errors:
                raise RuntimeError("预热阶段出现渲染错误")
        for i in range(1, args.rounds + 1):
            case = runner.run(i, path.with_suffix(f".{i:02}.csv"))
            report["cases"].append(case)
            save()
            metrics = list(case["metrics"].values())
            slowest = min(m.get("average_fps", 0) for m in metrics)
            worst = max(m.get("p95_ms", math.inf) for m in metrics)
            print(f"第 {i} 轮更新 {case['producer_ticks']} 次，最慢视口每秒提交 {slowest:.2f} 次，"
                  f"最差 P95 {worst:.2f} 毫秒，功能 {case['functional_pass']}，"
                  f"提交节拍 {case['performance_pass']}，错误 {case['errors']}", flush=True)
    finally:
        if runner is not None:
            runner.close()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        gc.collect()
        report["released"] = not isValid(window) and all(not isValid(c) for c, _ in charts)
        report["after_close"] = process_sample()
        save()

    cases = report["cases"]
    if len(cases) == 1:
        # 保留历史单轮调用方读取的顶层字段。
        report.update(cases[0])
    report["functional_pass"] = (len(cases) == args.rounds and report["released"]
                                 and all(c["functional_pass"] for c in cases))
    report["performance_pass"] = (len(cases) == args.rounds
                                  and all(c["performance_pass"] for c in cases))
    report["pass"] = report["functional_pass"] and report["performance_pass"]
    report["status"] = "passed" if report["pass"] else "failed"
    save()
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
