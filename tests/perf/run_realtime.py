# -*- coding: utf-8 -*-
"""真实窗口复杂场景的 Canvas 提交或显式 RHI 交换诊断，未测量系统最终呈现。"""

import argparse
from contextlib import nullcontext
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261114


def build_complex_window():
    import numpy as np
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtWidgets import (
        QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow,
        QProgressBar, QSlider, QVBoxLayout, QWidget,
    )
    from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
    from InstructionX_UIKit.charts import ChartWidget
    from InstructionX_UIKit.layouts import ChatConversation

    rng = np.random.default_rng(SEED)
    window = QMainWindow()
    central = QWidget(window)
    window.setCentralWidget(central)
    grid = QGridLayout(central)
    grid.setContentsMargins(8, 8, 8, 8)
    grid.setSpacing(8)
    charts = []
    series_data = []
    for chart_index in range(2):
        chart = ChartWidget()
        data = []
        options = []
        for series_index in range(4):
            x = np.arange(20000, dtype=np.float64)
            values = (np.sin(x / (700 + series_index * 130) + chart_index)
                      + 0.25 * np.cos(x / 190 + series_index)
                      + rng.normal(0, 0.015, len(x)))
            data.append(values)
            options.append({
                "type": "line", "name": f"图 {chart_index + 1}/系列 {series_index + 1}",
                "data": values, "showSymbol": False,
            })
        chart.set_option({
            "animation": False,
            "xAxis": {"type": "value"},
            "yAxis": {"type": "value", "min": -2, "max": 2},
            "series": options,
        })
        chart.anim.stop()
        chart.anim.set_progress(1.0)
        charts.append(chart)
        series_data.append(data)
        grid.addWidget(chart, 0, chart_index)

    graph = BlueprintGraph()
    nodes = []
    for index in range(12):
        node = BlueprintNode("perf", f"节点 {index + 1}")
        node.pos = QPointF((index % 4) * 220, (index // 4) * 170)
        if index:
            node.add_input("in")
        if index < 11:
            node.add_output("out")
        graph.add_node(node)
        nodes.append(node)
        if index:
            graph.add_edge(nodes[index - 1].id, "out", node.id, "in")
    blueprint = BlueprintCanvas(graph)
    blueprint._execution.set_path([node.id for node in nodes])
    grid.addWidget(blueprint, 1, 0)

    right = QFrame()
    right_layout = QVBoxLayout(right)
    controls = QHBoxLayout()
    slider = QSlider(Qt.Horizontal)
    slider.setRange(0, 100)
    progress = QProgressBar()
    progress.setRange(0, 100)
    check = QCheckBox("保持实时负载")
    check.setChecked(True)
    controls.addWidget(QLabel("普通控件"))
    controls.addWidget(slider, 1)
    controls.addWidget(progress, 1)
    controls.addWidget(check)
    right_layout.addLayout(controls)
    chat = ChatConversation(show_input=False)
    chat.add_message("assistant", "固定种子的实时 Markdown 负载")
    right_layout.addWidget(chat, 1)
    grid.addWidget(right, 1, 1)
    grid.setRowStretch(0, 3)
    grid.setRowStretch(1, 2)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    return window, charts, series_data, blueprint, chat, slider, progress


def _process_sample_windows():
    import ctypes
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [
        ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel32.GetProcessHandleCount.restype = wintypes.BOOL
    kernel32.GetProcessHandleCount.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    user32.GetGuiResources.restype = wintypes.DWORD
    user32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    process = kernel32.GetCurrentProcess()
    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    creation = wintypes.FILETIME()
    exit_time = wintypes.FILETIME()
    kernel = wintypes.FILETIME()
    user = wintypes.FILETIME()
    if not kernel32.GetProcessTimes(process, ctypes.byref(creation), ctypes.byref(exit_time),
                                    ctypes.byref(kernel), ctypes.byref(user)):
        raise ctypes.WinError(ctypes.get_last_error())
    handles = wintypes.DWORD()
    if not kernel32.GetProcessHandleCount(process, ctypes.byref(handles)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {
        "time": time.perf_counter(),
        "working_set": counters.WorkingSetSize,
        "private_bytes": counters.PrivateUsage,
        "page_faults": counters.PageFaultCount,
        "handles": handles.value,
        "gdi_objects": user32.GetGuiResources(process, 0),
        "user_objects": user32.GetGuiResources(process, 1),
        "cpu_seconds": ((kernel.dwLowDateTime | kernel.dwHighDateTime << 32)
                        + (user.dwLowDateTime | user.dwHighDateTime << 32)) / 10_000_000,
    }


def _process_sample_posix():
    import resource

    usage = resource.getrusage(resource.RUSAGE_SELF)
    max_rss = int(usage.ru_maxrss)
    if platform.system() != "Darwin":
        max_rss *= 1024
    handles = None
    proc_fd = Path("/proc/self/fd")
    if proc_fd.is_dir():
        try:
            handles = len(list(proc_fd.iterdir()))
        except OSError:
            handles = None
    return {
        "time": time.perf_counter(),
        "working_set": max_rss,
        "private_bytes": None,
        "page_faults": (usage.ru_minflt + usage.ru_majflt
                        if hasattr(usage, "ru_majflt") and hasattr(usage, "ru_minflt")
                        else None),
        "handles": handles,
        "gdi_objects": None,
        "user_objects": None,
        "cpu_seconds": float(usage.ru_utime + usage.ru_stime),
    }


def process_sample():
    """按平台采集标准字段，无法提供的系统专属字段保留为空。"""
    if platform.system() == "Windows":
        return _process_sample_windows()
    return _process_sample_posix()


class CanvasTrace:
    """逐次记录当前视口是否重绘。折线必须在同步与绘制时使用同一份几何。"""

    def __init__(self, chart=False, first_revision=0):
        self.chart = chart
        self.revision = self.last = first_revision
        self.geometry = ()
        self.painted = False
        self.paint_revision = None
        self.rows = []
        self.fresh = []
        self.errors = []

    def sync(self, models):
        if not self.chart:
            return
        versions = {model._renderer._stream_revision for model in models}
        self.geometry = tuple(model._screen_geometry for model in models)
        if (len(versions) != 1 or len(models) != 4 or any(g is None for g in self.geometry)
                or any(model._renderer._gpu_geometry is not g
                       for model, g in zip(models, self.geometry))):
            self.geometry = ()
            self.errors.append("折线数量、流式版本或屏幕坐标不一致")
            return
        self.revision = versions.pop()

    def paint(self, snapshots):
        self.painted = True
        self.paint_revision = None
        if not self.chart or not self.geometry:
            return
        if len(snapshots) != len(self.geometry) or any(
                snap._screen_geometry is not g for snap, g in zip(snapshots, self.geometry)):
            self.errors.append("实际绘制使用的坐标与最近一次同步不一致")
            return
        self.paint_revision = self.revision

    def submit(self, stamp):
        revision = self.paint_revision
        changed = revision is not None and revision > self.last
        if changed:
            self.fresh.append(stamp)
            self.last = revision
        elif revision is not None and revision < self.last:
            self.errors.append("已提交的折线版本倒退")
        self.rows.append((self.painted, revision, changed))
        self.painted = False
        self.paint_revision = None


class FlowTrace:
    """只在流动层有实际描边且相位变化时计数，空提交不推进动画。"""

    chart = False

    def __init__(self, models):
        self.errors = []
        self.rows = []
        self.flow_rows = []
        self.fresh = []
        self.ticks = {}
        self.latencies = []
        self.painted = False
        self.pending = None
        self.scene = None
        if models:
            self.sync(models)
        self.last = self.offset if self.scene is not None else None

    def sync(self, models):
        self.scene = None
        if len(models) != 1 or not models[0]._visible:
            self.errors.append("流动层缺失或不可见")
            return
        scene = models[0]._scene
        if not any(row[0] == "stroke_pen" and not row[1].isEmpty() for row in scene.commands):
            self.errors.append("流动层缺少虚线描边")
            return
        # 固定场景的 12 个节点串成一条路径，11 条边应同时推进。
        active = scene.key[-1]
        offsets = {offset for _, offset, _ in active}
        if len(active) != 11 or len({row[0] for row in active}) != 11 or len(offsets) != 1:
            self.errors.append("流动边数量或相位不一致")
            return
        self.offset = offsets.pop()
        if not math.isfinite(self.offset):
            self.errors.append("流动偏移不是有限值")
            return
        self.scene = scene

    def paint(self, snapshots):
        self.painted = True
        self.pending = None
        if (self.scene is None or len(snapshots) != 1 or not snapshots[0]._visible
                or snapshots[0]._scene is not self.scene):
            self.errors.append("流动虚线绘制快照与最近一次同步不一致")
            return
        self.pending = self.offset

    def submit(self, stamp):
        offset = self.pending
        changed = False
        latency = None
        if offset is not None:
            if self.last is not None and offset > self.last:
                self.errors.append("已提交的流动虚线偏移倒退")
            else:
                # 虚线周期为 6。即使偏移不同，整周期后画面仍相同。
                changed = self.last is not None and round((self.last - offset) % 6, 9) % 6 != 0
                self.last = offset
                if changed:
                    self.fresh.append(stamp)
                    if offset in self.ticks:
                        latency = (stamp - self.ticks[offset]) * 1000
                        self.latencies.append(latency)
        self.rows.append((self.painted, None, False))
        self.flow_rows.append((offset, changed, latency))
        self.painted = False
        self.pending = None

    def summary(self, start, elapsed):
        stamps = [start, *self.fresh, start + elapsed]
        gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
        timers = list(self.ticks.values())
        return {"changes": len(self.fresh), "per_recorded_second": len(self.fresh) / elapsed,
                "ticks": len(timers),
                "tick_intervals_ms": timing_summary((b - a) * 1000 for a, b in zip(timers, timers[1:])),
                "after_tick_to_submit_ms": timing_summary(self.latencies),
                "intervals_ms": timing_summary(gaps[1:-1]),
                "longest_gap_including_ends_ms": max(gaps)}


def chat_workload(ticks):
    """独立重建已送入对话的最后一轮文本和普通控件值。"""
    if ticks < 1:
        raise ValueError("未收到对话更新")
    end = ticks - 1
    start = end // 240 * 240
    content = "新一轮实时 Markdown 负载" + "".join(
        f" 第 {i} 个 **Markdown 分片**" for i in range(start + 1, min(ticks, start + 239)))
    return content, (end // 4 * 4) % 101


class ChatTrace:
    """只观察对话正文绘制事件及其文档版本，不在采样期间强制排版或刷新。"""

    def __init__(self, revision):
        self.last = revision
        self.rows = []

    def record(self, stamp, revision, characters):
        self.rows.append((stamp, revision, characters, revision != self.last))
        self.last = revision

    def summary(self, ticks, content, markdown, plain_text, pending_offset, slider, progress):
        expected, value = chat_workload(ticks)
        errors = []
        if content != expected:
            errors.append("消息源文本与全部输入不一致")
        if slider != value or progress != value:
            errors.append("滑块或进度条与末次输入不一致")
        # 截止时允许已入队但尚未到合并周期的文本。禁止将未刷新的字符记为已显示。
        if pending_offset is None:
            if markdown != expected:
                errors.append("无待刷新分片但视图源文本仍落后")
        elif not 0 <= pending_offset < len(expected) or markdown != expected[:pending_offset]:
            errors.append("视图源文本与待刷新位置不符")
        if plain_text != markdown.replace("**", ""):
            errors.append("文档正文与已刷新的分片不符")
        changes = [stamp for stamp, _, count, fresh in self.rows if fresh and count > 0]
        if not changes:
            errors.append("本轮没有非空的新版本正文绘制")
        return {
            "paints": len(self.rows), "changed_paints": len(changes),
            "intervals_ms": timing_summary((b - a) * 1000 for a, b in zip(changes, changes[1:])),
            "source_chars": len(content), "markdown_chars": len(markdown),
            "plain_text_chars": len(plain_text), "pending_offset": pending_offset,
            "slider": slider, "progress": progress, "expected_control_value": value,
        }, errors


def frame_metrics(name, frames):
    import numpy as np
    if len(frames) < 2:
        return {"viewport": name, "frames": len(frames), "pass": False}
    intervals = np.diff(frames) * 1000
    elapsed = frames[-1] - frames[0]
    average_fps = (len(frames) - 1) / elapsed if elapsed > 0 else 0
    p95 = float(np.percentile(intervals, 95))
    p99 = float(np.percentile(intervals, 99))
    return {
        "viewport": name,
        "frames": len(frames),
        "seconds": elapsed,
        "average_fps": average_fps,
        "p50_ms": float(np.percentile(intervals, 50)),
        "p95_ms": p95,
        "p99_ms": p99,
        "max_ms": float(intervals.max()),
        "over_16_67_ms": int((intervals > 16.67).sum()),
        "over_33_33_ms": int((intervals > 33.33).sum()),
        "pass": bool(elapsed > 0 and average_fps >= 60
                     and p95 <= 16.67 and p99 <= 33.33),
    }


def timing_summary(samples):
    import numpy as np
    values = list(samples)
    if not values:
        return {}
    return {"count": len(values), "mean_ms": float(np.mean(values)),
            "p95_ms": float(np.percentile(values, 95)), "max_ms": float(max(values))}


def chart_delivery(frames, rows, first_revision, writes):
    """逐帧配对整批折线写完的时刻，区分重复合成、滞后绘制与已合并版本。"""
    from bisect import bisect_right

    if len(frames) != len(rows) or any(a > b for a, b in zip(writes, writes[1:])):
        raise ValueError("帧数不匹配或写入时间倒退")
    details, delays = [], []
    last = first_revision
    old_paints = behind = combined = 0
    for stamp, (painted, version, fresh) in zip(frames, rows):
        latest = first_revision + bisect_right(writes, stamp)
        delay = None
        if version is not None:
            if not painted or version > latest or version < last or fresh != (version > last):
                raise ValueError("绘制版本与写入或提交顺序不符")
            if version < latest:
                old_paints += 1
            if fresh:
                combined += version - last - 1
                delay = (stamp - writes[version - first_revision - 1]) * 1000
                delays.append(delay)
                last = version
        elif fresh:
            raise ValueError("新版本缺少绘制记录")
        lag = latest - last
        behind += int(lag > 0)
        details.append((latest, lag, delay))
    return {
        "write_to_first_submit_ms": timing_summary(delays),
        "stale_paints": old_paints,
        "submissions_behind": behind,
        "combined_revisions": combined,
        "pending_at_end": first_revision + len(writes) - last,
    }, details


def chart_result(name, trace, frames, first_revision, writes, start, elapsed):
    """逐图检查实际绘制的版本、首尾等待和持续节拍，保留可回放的原始统计。"""
    metric = frame_metrics(name, trace.fresh)
    delivery, details = chart_delivery(frames, trace.rows, first_revision, writes)
    errors = []
    if delivery["stale_paints"]:
        errors.append(f"{name} 实际绘制了 {delivery['stale_paints']} 次过期折线版本")
    if not trace.fresh:
        errors.append(f"{name} 本轮没有新版本随绘制提交")
    stamps = [start, *trace.fresh, start + elapsed]
    gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
    if elapsed <= 0 or any(gap < 0 for gap in gaps):
        raise ValueError("新版本提交时间倒退或超出记录范围")
    metric.update(delivery)
    metric["longest_gap_including_ends_ms"] = max(gaps)
    metric["per_recorded_second"] = len(trace.fresh) / elapsed
    if errors or max(gaps) >= 100 or metric["per_recorded_second"] < 60:
        metric["pass"] = False
    return metric, details, errors


def activate_measurement_window(window, app):
    """按平台激活测量窗口，原生输入另由平台专项脚本验收。"""
    if platform.system() == "Windows":
        from native_input import activate_window
        activated = bool(activate_window(window))
        mode = "win32-native"
    else:
        window.activateWindow()
        window.raise_()
        app.processEvents()
        activated = True
        mode = "qt-activation"
    handle = window.windowHandle()
    return activated and handle is not None and handle.isExposed(), mode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--warmup", type=float, default=5)
    parser.add_argument("--label", default="candidate")
    parser.add_argument("--tag", default="formal")
    parser.add_argument("--only", choices=["complex", "charts", "single-chart", "blueprint", "chat", "no-chat"],
                        default="complex")
    parser.add_argument("--enforce", action="store_true")
    parser.add_argument("--backend", choices=["rhi", "raster", "canvas"],
                        default="canvas")
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--source-sha")
    parser.add_argument("--logical-width", type=int, default=2560)
    parser.add_argument("--logical-height", type=int, default=1440)
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--passive", action="store_true", help="无焦点、无框并忽略真实输入，仅用于提交诊断")
    parser.add_argument("--no-resources", action="store_true", help="只测响应节拍，跳过进程资源采样")
    parser.add_argument("--profile-events", action="store_true", help="附加 Qt 事件耗时与线程 CPU 时间")
    parser.add_argument("--profile-composition", action="store_true",
                        help="完整 Canvas 场景附加同窗合成起点与绘制诊断，可能增加分发开销")
    args = parser.parse_args()
    if args.profile_composition:
        if args.only != "complex" or args.backend != "canvas":
            parser.error("合成诊断需要完整 Canvas 场景")
        rules = os.environ.get("QT_LOGGING_RULES", "")
        os.environ["QT_LOGGING_RULES"] = (rules + ";qt.qpa.backingstore.debug=true").lstrip(";")
    if (not math.isfinite(args.seconds) or not math.isfinite(args.warmup)
            or args.seconds <= 0 or args.rounds < 1 or args.warmup < 0):
        parser.error("seconds/rounds/warmup 参数无效")
    if args.logical_width <= 0 or args.logical_height <= 0:
        parser.error("logical-width/logical-height 参数无效")
    if args.source_root is not None and not args.source_sha:
        parser.error("显式 source-root 时必须同时提供 source-sha")
    os.environ.pop("UIKIT_PERF_GPU_DIRECT", None)
    os.environ["UIKIT_CHART_BACKEND"] = args.backend
    os.environ["UIKIT_BLUEPRINT_BACKEND"] = args.backend
    source = args.source_root.resolve() if args.source_root is not None else ROOT
    if not (source / "InstructionX_UIKit").is_dir():
        parser.error(f"source-root 不含 InstructionX_UIKit: {source}")
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(source))
    os.environ.pop("QT_QPA_PLATFORM", None)

    import gc
    import numpy as np
    import PySide6
    from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from shiboken6 import isValid
    from InstructionX_UIKit import __version__
    from InstructionX_UIKit.theme import ThemeManager
    from tests.perf.qt_frame_probe import EventStats, ProfiledApplication, device_info, frame_signal
    from tests.perf.qt_window_check import checked_callbacks

    app_type = ProfiledApplication if args.profile_events else QApplication
    if args.profile_composition:
        from tests.perf.qt_composition import CompositionApplication
        app_type = CompositionApplication
    app = app_type(sys.argv)
    ThemeManager.instance().apply(app)
    window, charts, series_data, blueprint, chat, slider, progress = build_complex_window()
    if args.only not in ("complex", "charts", "single-chart", "no-chat"):
        for chart in charts:
            chart.hide()
    if args.only == "single-chart":
        charts[1].hide()
    if args.only not in ("complex", "blueprint", "no-chat"):
        blueprint.hide()
    if args.only not in ("complex", "chat"):
        chat.parentWidget().hide()
    if args.passive:
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        window.setWindowFlag(Qt.WindowTransparentForInput)
        window.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
        window.setWindowFlag(Qt.FramelessWindowHint)
    window.setScreen(app.primaryScreen())
    window.move(app.primaryScreen().geometry().topLeft())
    window.resize(args.logical_width, args.logical_height)
    if args.windowed:
        window.show()
    else:
        window.showFullScreen()
    if not QTest.qWaitForWindowExposed(window, 5000):
        raise RuntimeError("测量窗口未在桌面显示")
    if args.passive:
        input_mode = "passive"
    else:
        activated, input_mode = activate_measurement_window(window, app)
        if not activated:
            raise RuntimeError("真实性能窗口未取得前台或未暴露，不能开始测量")
    QTest.qWait(250)
    viewports = {}
    if args.only in ("complex", "charts", "single-chart", "no-chat"):
        viewports["chart_left"] = charts[0]._viewport
    if args.only in ("complex", "charts", "no-chat"):
        viewports["chart_right"] = charts[1]._viewport
    if args.only in ("complex", "blueprint", "no-chat"):
        viewports["blueprint"] = blueprint._viewport
    state = {
        "round": 0, "recording": False, "frames": {}, "tasks": [], "resources": [],
        "tick": 0, "failures": [], "rounds": [], "gc": [], "gc_started": None,
        "timings": {}, "profile": None, "traces": {},
    }
    if args.backend == "raster":
        state["failures"].append("raster 仅用于参考，不能用绘制事件冒充真实交换帧")

    class TimingList(list):
        """旁路记录每次既有计时，原列表按原先的容量正常裁剪。"""

        def __init__(self, values, key):
            super().__init__(values)
            self.key = key
            self.name, self.part = key.split(".")

        def append(self, value):
            super().append(value)
            if state["recording"]:
                state["timings"][self.key].append(value)
                state["tasks"].append((self.key, time.perf_counter() - value / 1000, value / 1000))
                trace = state["traces"][self.name]
                viewport = viewports[self.name]
                if self.part == "sync":
                    trace.sync(viewport._line_views)
                else:
                    trace.paint(viewport._canvas_renderer._views)

    signals = {}
    devices = {}
    links = []

    def record_frame(name):
        if state["recording"]:
            stamp = time.perf_counter()
            if args.profile_composition and name == "chart_left":
                app.submit(stamp)
            state["frames"][name].append(stamp)
            if name in state["traces"]:
                state["traces"][name].submit(stamp)

    def fail(message):
        if message not in state["failures"]:
            state["failures"].append(message)

    class ChatPaintObserver(QObject):
        def eventFilter(self, watched, event):  # noqa: N802
            if state["recording"] and event.type() == QEvent.Paint:
                doc = chat_view.document()
                state["chat_trace"].record(
                    time.perf_counter(), doc.revision(), doc.characterCount() - 1)
            return False

    chat_view = None
    if args.only in ("complex", "chat"):
        chat_view = chat._bubbles[0].view
        observer = ChatPaintObserver(chat_view)
        chat_view.viewport().installEventFilter(observer)

    if args.profile_composition:
        app.watch(window, {**viewports, "text": chat_view.viewport(),
                           "slider": slider, "progress": progress})

    for name, viewport in viewports.items():
        signal = frame_signal(viewport)
        signals[name] = signal
        if signal:
            links.append(getattr(viewport, signal).connect(lambda name=name: record_frame(name)))
        else:
            fail(f"{name} 缺少提交或交换信号")
        if args.backend == "canvas" and signal != "frameSubmitted":
            fail(f"{name} 未实际使用直接 Canvas")
        if signal == "frameSubmitted":
            devices[name] = device_info(viewport)
            links.append(viewport.renderFailed.connect(lambda name=name: fail(f"{name} 渲染失败")))
            viewport.sync_times = TimingList(viewport.sync_times, name + ".sync")
            renderer = viewport._canvas_renderer
            renderer.paint_times = TimingList(renderer.paint_times, name + ".paint")

    if signals.get("blueprint") == "frameSubmitted":
        first_edge = next(iter(blueprint._edge_widgets.values()))

        def record_flow_tick():
            if state["recording"]:
                # 在画布既有槽之后触发。只配对本轮已观察到的偏移，预热遗留不补零。
                trace = state["traces"]["blueprint"]
                stamp = time.perf_counter()
                offset = first_edge._dash_offset
                if offset in trace.ticks:
                    fail("流动定时器重复触发却未推进偏移")
                trace.ticks[offset] = stamp

        links.append(blueprint._flow_timer.timeout.connect(record_flow_tick))

    state["persistent_failures"] = list(state["failures"])

    def gc_event(phase, info):
        if not state["recording"]:
            return
        if phase == "start":
            state["gc_started"] = time.perf_counter()
        elif phase == "stop" and state["gc_started"] is not None:
            state["gc"].append((state["gc_started"],
                                time.perf_counter() - state["gc_started"],
                                info.get("generation")))
            state["gc_started"] = None

    def sample_resource():
        if state["recording"]:
            if not args.no_resources:
                try:
                    state["resources"].append(process_sample())
                except Exception as exc:
                    fail(f"资源采样失败 {exc!r}")
            if not window.windowHandle().isExposed() or not all(v.isVisible() for v in viewports.values()):
                fail("测量时窗口或部分视口不可见")
            if window.screen() is not app.primaryScreen() or window.devicePixelRatioF() != initial_dpr:
                fail("测量时屏幕或缩放发生变化")
            if not args.passive and not window.isActiveWindow():
                fail("窗口失去前台")

    def apply_load():
        tick = state["tick"]
        shift = tick * 17
        started = time.perf_counter()
        if args.only in ("complex", "charts", "single-chart", "no-chat"):
            for chart_index, chart in enumerate(charts):
                if args.only == "single-chart" and chart_index:
                    continue
                for series_index, values in enumerate(series_data[chart_index]):
                    updated = np.roll(values, shift + series_index)
                    if not chart.set_stream_data(updated, series=series_index):
                        fail("set_stream_data 返回 False")
            if state["recording"]:
                state["tasks"].append(("load.charts", started, time.perf_counter() - started))
        if args.only in ("complex", "chat"):
            started = time.perf_counter()
            chunk = f" 第 {tick} 个 **Markdown 分片**"
            if tick % 240 == 239:
                chat.finish_message(0)
            elif tick % 240 == 0:
                chat.update_message(0, "新一轮实时 Markdown 负载")
            else:
                chat.append_to_message(0, chunk)
            if state["recording"]:
                state["tasks"].append(("load.chat", started, time.perf_counter() - started))
        if args.only in ("complex", "chat") and tick % 4 == 0:
            started = time.perf_counter()
            value = tick % 101
            slider.setValue(value)
            split = time.perf_counter()
            progress.setValue(value)
            if state["recording"]:
                end = time.perf_counter()
                state["tasks"].extend((("load.controls", started, end - started),
                                       ("load.slider", started, split - started),
                                       ("load.progress", split, end - split)))
        state["tick"] += 1

    def update_load():
        started = time.perf_counter()
        try:
            apply_load()
        finally:
            if state["recording"]:
                state["tasks"].append(("load", started, time.perf_counter() - started))

    load_timer = QTimer(window)
    load_timer.setTimerType(Qt.PreciseTimer)
    load_timer.setInterval(16)
    load_timer.timeout.connect(update_load)
    resource_timer = QTimer(window)
    resource_timer.setInterval(250)
    resource_timer.timeout.connect(sample_resource)
    load_timer.start()
    resource_timer.start()

    source_sha = args.source_sha or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True, cwd=source).strip()
    if args.source_root is not None:
        source_dirty = None
    else:
        source_dirty = subprocess.run(
            ["git", "diff", "--quiet", source_sha, "--", "InstructionX_UIKit", "demo"],
            cwd=ROOT).returncode != 0
    if source_dirty is True and args.enforce:
        failure = "工作区源码与声明 SHA 不一致"
        state["persistent_failures"].append(failure)
        state["failures"].append(failure)
    destination = ROOT / "temp" / "performance" / source_sha / "realtime" / args.tag
    test_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip()
    if destination.exists() and any(destination.glob("round_*.json")):
        parser.error("报告目录已有采样，请用新的 --tag 保留先前结果")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "script_snapshot.py").write_text(
        Path(__file__).read_text(encoding="utf-8"), encoding="utf-8")

    def finish_round():
        sample_resource()
        state["recording"] = False
        load_timer.stop()
        resource_timer.stop()
        if args.profile_events:
            app.profiler = None
        elapsed = time.perf_counter() - state["start"]
        round_index = state["round"]
        metrics = [frame_metrics(name, state["frames"][name]) for name in viewports]
        fresh = []
        # 写入起点和结束时间与导出的 ui_tasks.csv 一致，不用定时器回调末尾
        # 代替入图时刻。进度条可能在本轮回调返回之前已经触发了整窗提交。
        writes = [start + duration for label, start, duration in state["tasks"]
                  if label == "load.charts"]
        deliveries = {}
        flow = None
        for name, trace in state["traces"].items():
            for error in set(trace.errors):
                fail(f"{name} {error}")
            if trace.chart:
                try:
                    metric, deliveries[name], errors = chart_result(
                        name, trace, state["frames"][name], state["initial_tick"], writes,
                        state["start"], elapsed)
                    for error in errors:
                        fail(error)
                    if len(writes) != state["tick"] - state["initial_tick"]:
                        fail(f"{name} 缺少入图时刻")
                except ValueError as exc:
                    fail(f"{name} {exc}")
                    metric = frame_metrics(name, trace.fresh)
                    metric["pass"] = False
                fresh.append(metric)
            else:
                flow = trace.summary(state["start"], elapsed)
                flow["timer_interval_ms"] = blueprint._flow_timer.interval()
                if not trace.ticks:
                    fail("蓝图本轮流动定时器未推进")
                if not trace.fresh:
                    fail("蓝图本轮没有流动相位变化随绘制提交")
                elif not trace.latencies:
                    fail("蓝图没有本轮定时器推进后实际提交的新相位")
        profile = state["profile"]
        # load 已包含各项子任务，同一处阻塞只计一次。
        long_tasks = [task for task in state["tasks"]
                      if task[2] >= 0.1 and not task[0].startswith("load.")]
        dpr = window.devicePixelRatioF()
        physical = [window.width() * dpr, window.height() * dpr]
        expected = [args.logical_width * dpr, args.logical_height * dpr]
        physical_matches = all(abs(actual - target) <= 1.0
                               for actual, target in zip(physical, expected))
        if not physical_matches:
            fail("窗口尺寸与指定尺寸不同")
        if state["tick"] == state["initial_tick"]:
            fail("测量期间没有产生新数据")
        conversation = None
        if chat_view is not None and state["tick"]:
            if not all(w.isVisible() for w in (chat_view, slider, progress)):
                fail("对话或普通控件未显示")
            if 0 in chat._pending_offsets and chat._pending_offsets[0] is None:
                fail("可见对话有未执行的整条替换")
            messages = chat.messages()
            if len(messages) != 1:
                fail("对话消息数量不匹配")
            else:
                conversation, errors = state["chat_trace"].summary(
                    state["tick"], messages[0]["content"], chat_view.markdown(), chat_view.toPlainText(),
                    chat._pending_offsets.get(0), slider.value(), progress.value())
                for message in errors:
                    fail(message)
        for metric in metrics:
            name = metric["viewport"]
            metric["signal"] = signals[name]
            if metric.get("seconds", 0) < args.seconds:
                fail(f"{name} 未记录到请求时长")
            if metric.get("max_ms", 0) >= 100:
                metric["pass"] = False
            if signals[name] == "frameSubmitted":
                if not state["timings"][name + ".sync"] or not state["timings"][name + ".paint"]:
                    fail(f"{name} 缺少同步或绘制样本")
        for index, name in enumerate(("chart_left", "chart_right")):
            if name not in viewports:
                continue
            actual = charts[index].option()["series"]
            if len(actual) != len(series_data[index]):
                fail(f"{name} 最终选项的系列数量不匹配")
                continue
            for slot, values in enumerate(series_data[index]):
                latest = np.roll(values, (state["tick"] - 1) * 17 + slot)
                if not np.array_equal(actual[slot]["data"], latest):
                    fail(f"{name} 第 {slot} 个系列与末次写入不一致")
        round_name = f"round_{round_index + 1:02d}"
        if args.profile_composition:
            updates, composition = app.finish_trace()
            (destination / f"{round_name}_composition.json").write_text(
                json.dumps(updates, ensure_ascii=False), encoding="utf-8")
            if composition["overflow"] or not composition["groups"]:
                fail("合成记录溢出或无法配对，缺失样本不能计为有效帧")
            stamps = [row["submit"] for row in updates if "submit" in row]
            if stamps != state["frames"]["chart_left"] or composition["unmatched"]:
                fail("顶层刷新、合成起点与左图原始提交没有逐一配对")
        passed = (bool(metrics) and all(metric["pass"] for metric in metrics)
                  and all(metric["pass"] for metric in fresh)
                  and (flow is None or flow["longest_gap_including_ends_ms"] < 100)
                  and not long_tasks and physical_matches and not state["failures"]
                  and (profile is None or profile.longest < 100)
                  and all(event[1] < 0.1 for event in state["gc"]))
        report = {
            "source_sha": source_sha,
            "test_sha": test_sha,
            "source_dirty": source_dirty,
            "source_root": str(source),
            "package_version": __version__,
            "pyside6": PySide6.__version__,
            "python": sys.version,
            "os": platform.platform(),
            "seed": SEED,
            "label": args.label,
            "tag": args.tag,
            "only": args.only,
            "backend": args.backend,
            "input_mode": input_mode,
            "render_loop": os.environ.get("QSG_RENDER_LOOP"),
            "rhi_apis": {name: viewport.rhi_api()
                         for name, viewport in viewports.items()
                         if hasattr(viewport, "rhi_api")},
            "devices": devices, "signals": signals,
            "profile_events": args.profile_events,
            "process_sampling": not args.no_resources,
            "longest_event_ms": profile.longest if profile is not None else None,
            "slow_events": list(profile.events) if profile is not None else [],
            "round": round_index + 1,
            "requested_seconds": args.seconds, "elapsed_seconds": elapsed,
            "start_counter": state["start"],
            "producer_ticks": state["tick"] - state["initial_tick"],
            "initial_tick": state["initial_tick"],
            "producer_work_ms": timing_summary(t[2] * 1000 for t in state["tasks"] if t[0] == "load"),
            "producer_parts_ms": {
                part: timing_summary(t[2] * 1000 for t in state["tasks"] if t[0] == "load." + part)
                for part in ("charts", "chat", "controls", "slider", "progress")
            },
            "screen": window.screen().name(),
            "refresh_rate": window.screen().refreshRate(),
            "logical_size": [window.width(), window.height()],
            "dpr": dpr,
            "physical_size": physical,
            "physical_4k": physical == [3840, 2160],
            "viewport_types": {name: type(viewport).__name__
                               for name, viewport in viewports.items()},
            "data_series": [len(values) for chart in series_data for values in chart],
            "data_sha256": [hashlib.sha256(values.tobytes()).hexdigest()
                            for chart in series_data for values in chart],
            "metrics": metrics,
            "fresh_chart_metrics": fresh,
            "blueprint_flow": flow,
            "conversation": conversation,
            "submissions_with_paint": {
                name: sum(row[0] for row in trace.rows) for name, trace in state["traces"].items()
            },
            "paint_times_ms": {name: timing_summary(state["timings"][name + ".paint"])
                               for name in viewports},
            "sync_times_ms": {name: timing_summary(state["timings"][name + ".sync"])
                              for name in viewports},
            "long_tasks_ms": [task[2] * 1000 for task in long_tasks],
            "gc_times_ms": timing_summary([event[1] * 1000 for event in state["gc"]]),
            "failures": list(state["failures"]), "functional_pass": not state["failures"],
            "pass": passed, "external_presentation_verified": False,
            "measurement": "直接 Canvas 记录 frameSubmitted，显式 RHI 记录 frameSwapped。"
                           "直接折线另核对四条曲线同步版本与绘制快照，只计本轮新版本首次提交。"
                           "旧版本实际绘制记为失败。按整批写入至首次提交计算延迟，"
                           "另检查新版本间隔及轮次首尾的最长等待。"
                           "蓝图另计实际描边相位变化，含首尾的最长停顿单独检查。"
                           "正文统计 Paint 事件及其文档版本，截止时另核对源文本、视图和待刷新分片。"
                           "任务耗时可重叠，不能相加。未测量系统最终呈现。",
        }
        if args.profile_composition:
            report["composition"] = composition
        (destination / f"{round_name}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        with (destination / f"{round_name}_frames.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["viewport", "frame", "timestamp", "interval_ms",
                             "painted", "chart_revision", "fresh_chart",
                             "latest_written", "revisions_behind", "write_to_first_submit_ms",
                             "flow_offset", "fresh_flow", "after_flow_tick_to_submit_ms"])
            for name, frames in state["frames"].items():
                previous = None
                trace = state["traces"].get(name)
                for index, timestamp in enumerate(frames):
                    extra = trace.rows[index] if trace is not None else ("", "", "")
                    delivery = deliveries[name][index] if name in deliveries else ("", "", "")
                    flow_row = trace.flow_rows[index] if isinstance(trace, FlowTrace) else ("", "", "")
                    writer.writerow([name, index, timestamp,
                                     "" if previous is None else (timestamp - previous) * 1000,
                                     *extra, *delivery, *flow_row])
                    previous = timestamp
        if chat_view is not None:
            with (destination / f"{round_name}_chat_paints.csv").open(
                    "w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(["timestamp", "document_revision", "characters", "changed"])
                writer.writerows(state["chat_trace"].rows)
        if flow is not None:
            with (destination / f"{round_name}_flow_ticks.csv").open(
                    "w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(["flow_offset", "timestamp"])
                writer.writerows(state["traces"]["blueprint"].ticks.items())
        with (destination / f"{round_name}_ui_tasks.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["source", "started", "duration_ms"])
            writer.writerows((source, started, duration * 1000)
                             for source, started, duration in state["tasks"])
        with (destination / f"{round_name}_gc.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["started", "duration_ms", "generation"])
            writer.writerows((started, duration * 1000, generation)
                             for started, duration, generation in state["gc"])
        if not args.no_resources:
            with (destination / f"{round_name}_resources.csv").open("w", newline="", encoding="utf-8") as stream:
                fields = ["time", "working_set", "private_bytes", "page_faults", "handles",
                          "gdi_objects", "user_objects", "cpu_seconds"]
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                writer.writerows(state["resources"])
        state["rounds"].append(report)
        print(json.dumps({"round": round_index + 1, "pass": passed,
                          "metrics": metrics,
                          "long_tasks_ms": report["long_tasks_ms"],
                          "failures": state["failures"]}, ensure_ascii=False), flush=True)
        if round_index + 1 < args.rounds:
            state["round"] += 1
            start_timer.start(0)
        else:
            summary = {"source_sha": source_sha, "test_sha": test_sha,
                       "rounds": state["rounds"], "external_presentation_verified": False,
                       "all_pass": all(item["pass"] for item in state["rounds"])}
            (destination / "summary.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            app.exit(0 if summary["all_pass"] or not args.enforce else 2)

    def check_span():
        elapsed = time.perf_counter() - state["start"]
        if elapsed < args.seconds:
            check_timer.start(max(1, math.ceil(1000 * (args.seconds - elapsed))))
            return
        missing = [name for name, frames in state["frames"].items()
                   if signals[name] and (len(frames) < 2 or frames[-1] - frames[0] < args.seconds)]
        if missing and elapsed < args.seconds + 15:
            check_timer.start(10)
            return
        finish_round()

    def start_round():
        state["frames"] = {name: [] for name in viewports}
        state["timings"] = {name + suffix: [] for name in viewports for suffix in (".sync", ".paint")}
        state["tasks"] = []
        state["resources"] = []
        state["gc"] = []
        state["gc_started"] = None
        if state["round"]:
            state["failures"] = list(state["persistent_failures"])
        state["initial_tick"] = state["tick"]
        if chat_view is not None:
            state["chat_trace"] = ChatTrace(chat_view.document().revision())
        state["traces"] = {
            name: (CanvasTrace(True, state["initial_tick"]) if name.startswith("chart_")
                   else FlowTrace(viewports[name]._line_views))
            for name in viewports if signals[name] == "frameSubmitted"
        }
        state["profile"] = EventStats() if args.profile_events else None
        if args.profile_events:
            app.profiler = state["profile"]
        state["start"] = time.perf_counter()
        if args.profile_composition:
            app.start_trace()
        state["recording"] = True
        sample_resource()
        load_timer.start()
        resource_timer.start()
        check_timer.start(math.ceil(args.seconds * 1000))

    initial_dpr = window.devicePixelRatioF()
    start_timer, check_timer = QTimer(window), QTimer(window)
    for timer, callback in ((start_timer, start_round), (check_timer, check_span)):
        timer.setSingleShot(True)
        timer.setTimerType(Qt.PreciseTimer)
        timer.timeout.connect(callback)
    start_timer.start(math.ceil(args.warmup * 1000))
    print(json.dumps({"source": str(source), "source_sha": source_sha,
                      "screen": window.screen().name(),
                      "refresh": window.screen().refreshRate(),
                      "logical": [window.width(), window.height()],
                      "signals": signals, "devices": devices, "dpr": initial_dpr,
                      "rounds": args.rounds, "seconds": args.seconds,
                      "output": str(destination)}, ensure_ascii=False), flush=True)
    gc.callbacks.append(gc_event)
    try:
        with checked_callbacks(), (app.recording() if args.profile_composition else nullcontext()):
            result = app.exec()
    finally:
        gc.callbacks.remove(gc_event)
        state["recording"] = False
        for timer in (load_timer, resource_timer, start_timer, check_timer):
            timer.stop()
        for link in links:
            QCoreApplication.disconnect(link)
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
    if len(state["rounds"]) != args.rounds or isValid(window):
        raise AssertionError("脚本提前结束或窗口未释放")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
