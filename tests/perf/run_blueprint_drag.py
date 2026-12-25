# -*- coding: utf-8 -*-
"""用 Qt 事件或 Windows 原生指针拖动主 Demo 节点，核验落点与 Qt 提交帧。"""

import argparse
import csv
import gc
import json
import math
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, qVersion
from PySide6.QtGui import QCursor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_frame_probe import EventStats, ProfiledApplication, device_info, position_window
from tests.perf.run_realtime import process_sample
from tests.perf.memory_trace import memory_trace


class DeactivatedDrag(Exception):
    """外部失焦触发了画布回滚，整轮无效，不能作为性能样本。"""



class Diagnostics(EventStats):
    """区分应用事件、同步、绘制、垃圾回收与测试驱动线程调度。"""

    def __init__(self):
        super().__init__()
        self.worst = {"event_loop": 0.0, "sleep": 0.0, "gc": 0.0}
        self.gc_start = 0.0
        self.gc_generation = None
        self.gc_callback = self._on_gc
        self.last_sample = None
        self.slow_pumps = []

    def _on_gc(self, phase, info):
        if phase == "start":
            self.gc_start = time.perf_counter()
        elif self.gc_start:
            elapsed = (time.perf_counter() - self.gc_start) * 1000
            if elapsed > self.worst["gc"]:
                self.worst["gc"] = elapsed
                self.gc_generation = info["generation"]
            self.gc_start = 0.0

    def pump(self):
        started = time.perf_counter()
        QApplication.processEvents()
        ready = time.perf_counter()
        span = (ready - started) * 1000
        self.worst["event_loop"] = max(self.worst["event_loop"], span)
        if self.last_sample is not None and (span >= 40 or ready - self.last_sample["time"] >= 1):
            current = process_sample()
            if span >= 40 and len(self.slow_pumps) < 24:
                self.slow_pumps.append({
                    "at_ms": (started - self.started) * 1000,
                    "duration_ms": span, "before": self.last_sample, "after": current,
                })
            self.last_sample = current
            ready = time.perf_counter()
        time.sleep(0.0005)
        self.worst["sleep"] = max(self.worst["sleep"], (time.perf_counter() - ready) * 1000)


class Trace(QObject):
    """记录输入及相应绘制坐标，不改变控件的事件处理顺序。"""

    def __init__(self, canvas, target):
        super().__init__(target)
        self.canvas = canvas
        self.target = target
        self.initial = canvas.scene_to_view(target.node.pos)
        self.press = None
        self.release = None
        self.final_frame = None
        self.moves = []
        self.frames = []
        self.interruptions = []
        self.connection = canvas._viewport.frameSubmitted.connect(self.record_frame)
        target.installEventFilter(self)
        canvas._viewport.installEventFilter(self)
        canvas.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (self.press is not None and self.release is None
                and event.type() in (QEvent.WindowDeactivate, QEvent.Hide, QEvent.UngrabMouse)):
            self.interruptions.append((type(obj).__name__, event.type().name))
        if obj is self.canvas:
            return False
        if event.type() not in (QEvent.MouseButtonPress, QEvent.MouseMove,
                                QEvent.MouseButtonRelease):
            return False
        now = time.perf_counter()
        position = self.canvas.view_pos_of_event(obj, event)
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self.press = position
        elif self.press is not None and self.release is None:
            predicted = self.initial + position - self.press
            if event.type() == QEvent.MouseButtonRelease:
                self.release = now, predicted
            elif event.buttons() & Qt.LeftButton:
                if not self.moves or predicted != self.moves[-1][1]:
                    self.moves.append((now, predicted))
            else:
                self.interruptions.append((type(obj).__name__, "无按键移动"))
        return False

    def record_frame(self):
        scene = self.canvas._viewport._canvas_renderer._component_scene
        if scene is None or not self.moves:
            return
        now = time.perf_counter()
        points = {(round(c[1].x(), 4), round(c[1].y(), 4))
                  for c in scene.commands if c[0] == "translate"}
        if self.release is not None and self.final_frame is None:
            point = self.release[1]
            if (round(point.x(), 4), round(point.y(), 4)) in points:
                self.final_frame = now
        last = self.frames[-1][0] if self.frames else -1
        for index in range(len(self.moves) - 1, last, -1):
            stamp, point = self.moves[index]
            if (round(point.x(), 4), round(point.y(), 4)) in points:
                self.frames.append((index, now, (now - stamp) * 1000))
                break

    def detach(self):
        self.target.removeEventFilter(self)
        self.canvas._viewport.removeEventFilter(self)
        self.canvas.removeEventFilter(self)
        self.canvas._viewport.disconnect(self.connection)
        self.deleteLater()


def drag(window, page, node_id, zoom, native=False, seconds=1.1, trace_path=None,
         *, resources=True):
    if native:
        from tests.perf.native_input import (
            client_to_physical, cursor_pos, is_foreground, left_button,
        )
        from ctypes import WinDLL
        user32 = WinDLL("user32", use_last_error=True)

    def move_to(x, y):
        # 指针若被使用者移动，立即放弃，不重试或覆盖外部输入。
        if not user32.SetCursorPos(x, y) or cursor_pos() != (x, y):
            raise RuntimeError("系统指针不可控，已停止本轮输入")
        return x, y

    def send(kind, point):
        local = target.mapFrom(canvas, point)
        event = QMouseEvent(
            kind, QPointF(local), QPointF(canvas.mapToGlobal(point)),
            Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
            Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(target, event)

    canvas = page.canvas
    canvas.set_zoom(zoom)
    canvas.center_on(node_id)
    QTest.qWait(240)
    target = canvas.node_widget(node_id)
    initial = QPointF(target.node.pos)
    start = target.pos() + QPoint(round(52 * zoom), round(14 * zoom))
    origin = cursor_pos() if native else None
    current = origin
    pressed = False
    resources_before = process_sample() if resources else None
    trace = Trace(canvas, target)
    history = tuple(page.graph._undo_stack), tuple(page.graph._redo_stack)

    def check_active():
        if canvas._drag is not None or native:
            return
        if ("BlueprintCanvas", "WindowDeactivate") not in trace.interruptions:
            raise AssertionError(f"拖动意外结束：{trace.interruptions[:8]}")
        assert target.node.pos == initial, "失焦未还原节点"
        assert (QPointF(target.pos()) - trace.initial).manhattanLength() < 2, "失焦未还原节点热区"
        assert history == (tuple(page.graph._undo_stack), tuple(page.graph._redo_stack)), (
            "失焦错误地改变了命令历史")
        raise DeactivatedDrag(trace.interruptions[:8])

    diagnostics = Diagnostics()
    gc.callbacks.append(diagnostics.gc_callback)
    try:
        if native:
            QTest.qWait(180)
            if (not is_foreground(window) or QApplication.mouseButtons() != Qt.NoButton
                    or cursor_pos() != origin or QApplication.keyboardModifiers() != Qt.NoModifier):
                raise RuntimeError("Demo 未取得前台或已有按键按下")
            current = move_to(*client_to_physical(canvas, start))
            QTest.qWait(45)
            if (not is_foreground(window) or cursor_pos() != current
                    or QApplication.widgetAt(QCursor.pos()) is not target):
                raise RuntimeError("未命中待测节点，终止原生输入")
            left_button(True)
            pressed = True
        else:
            send(QEvent.MouseButtonPress, start)
        QTest.qWait(60)
        check_active()
        assert trace.press is not None and canvas._drag is not None, "未收到按下事件"
        viewport = canvas._viewport
        viewport.sync_times.clear()
        viewport.paint_times.clear()
        max_sync = max_paint = max_send = 0.0
        began = time.perf_counter()
        diagnostics.started = began
        if isinstance(QApplication.instance(), ProfiledApplication):
            QApplication.instance().profiler = diagnostics
            diagnostics.last_sample = resources_before
        cycles = max(1, round(seconds / 1.1))
        previous = start
        sent = []
        while True:
            check_active()
            t = min(1.0, (time.perf_counter() - began) / seconds)
            point = start + QPoint(round(120 * math.sin(3 * math.pi * t * cycles) + 80 * t),
                                   round(12 * math.sin(4 * math.pi * t * cycles)))
            if point != previous:
                assert canvas.rect().contains(point)
                sending = time.perf_counter()
                if native:
                    if not is_foreground(window) or cursor_pos() != current:
                        raise RuntimeError("检测到外部输入或焦点变化，终止拖动")
                    current = move_to(*client_to_physical(canvas, point))
                else:
                    send(QEvent.MouseMove, point)
                previous = point
                sent.append(time.perf_counter())
                max_send = max(max_send, (sent[-1] - sending) * 1000)
            if t >= 1.0:
                break
            deadline = time.perf_counter() + 0.008
            while time.perf_counter() < deadline:
                diagnostics.pump()
            max_sync = max(max_sync, max(viewport.sync_times, default=0.0))
            max_paint = max(max_paint, max(viewport.paint_times, default=0.0))
        released = time.perf_counter()
        if native:
            left_button(False)
            pressed = False
        else:
            send(QEvent.MouseButtonRelease, point)
        while canvas._drag is not None and time.perf_counter() - released < 0.5:
            QApplication.processEvents()
        ended = time.perf_counter()
        assert canvas._drag is None and trace.release, "松手未结束拖动"
        final = canvas.scene_to_view(target.node.pos)
        assert (final - trace.release[1]).manhattanLength() < 0.001, (
            final, trace.release, trace.interruptions[:8], "拖动被中断或落点错误")
        assert (final - trace.initial - QPointF(80, 0)).manhattanLength() <= 2
        assert (QPointF(target.pos()) - final).manhattanLength() < 2
        # 最后一次移动可能已提交。没有后续变化时无需等待重复帧。
        if (trace.frames and trace.frames[-1][0] == len(trace.moves) - 1
                and trace.moves[-1][1] == final and trace.frames[-1][1] <= released):
            trace.final_frame = released
        while trace.final_frame is None and time.perf_counter() - released < 0.5:
            QApplication.processEvents()
            time.sleep(0.0005)
        assert trace.final_frame is not None, "松手后未提交最终位置"
        scene = canvas._viewport._canvas_renderer._component_scene
        assert any((c[1] - final).manhattanLength() < 0.001
                   for c in scene.commands if c[0] == "translate"), "未绘制最终位置"
        moving = [frame for frame in trace.frames if frame[1] <= released]
        assert len(moving) >= 10, f"途中只有 {len(moving)} 次坐标变化"
        intervals = np.diff([began] + [v[1] for v in moving] + [released]) * 1000
        delays = [v[2] for v in moving]
        received = [stamp for stamp, _ in trace.moves]
        result = {
            "node": target.node.type_name, "zoom": zoom, "seconds": released - began,
            "start_counter": began,
            "resources_before": resources_before,
            "resources_after": process_sample() if resources else None,
            "canvas_size": [canvas.width(), canvas.height()],
            "pointer_updates": len(sent), "mouse_moves": len(trace.moves),
            "max_send_gap_ms": float(max(np.diff([began] + sent + [released])) * 1000),
            "max_input_gap_ms": float(max(np.diff([began] + received + [ended])) * 1000),
            "moving_submissions": len(moving),
            "gap_p95_ms": float(np.percentile(intervals, 95)),
            "gap_p99_ms": float(np.percentile(intervals, 99)),
            "max_gap_ms": float(max(intervals)),
            "event_to_submission_median_ms": float(np.median(delays)),
            "event_to_submission_p95_ms": float(np.percentile(delays, 95)),
            "release_processing_ms": (ended - released) * 1000,
            "release_to_submission_ms": (trace.final_frame - released) * 1000,
            "view_displacement": [(final - trace.initial).x(), (final - trace.initial).y()],
            "max_ms": {**diagnostics.worst, "sync": max_sync, "paint": max_paint,
                       "send": max_send},
            "interruptions": trace.interruptions[:8],
            "worst_gc_generation": diagnostics.gc_generation,
        }
        if isinstance(QApplication.instance(), ProfiledApplication):
            QApplication.instance().profiler = None
            result["longest_events"] = sorted(
                diagnostics.events, key=lambda entry: entry["wall_ms"], reverse=True)
            result["slow_event_loops"] = diagnostics.slow_pumps
        assert page.graph.undo() and target.node.pos == initial, "拖动撤销不准确"
        if trace_path is not None:
            # 磁盘写入在采样结束后进行。未提交的输入保留记录，不能算作有效帧。
            submissions = {index: stamp for index, stamp, _ in moving}
            with trace_path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("event", "input_ms", "view_x", "view_y", "submitted_ms"))
                for index, (stamp, pos) in enumerate(trace.moves):
                    submitted = submissions.get(index)
                    writer.writerow(("move", (stamp - began) * 1000, pos.x(), pos.y(),
                                     "" if submitted is None else (submitted - began) * 1000))
                writer.writerow(("release", (released - began) * 1000, final.x(), final.y(),
                                 (trace.final_frame - began) * 1000))
            result["trace"] = trace_path.name
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return result
    finally:
        if isinstance(QApplication.instance(), ProfiledApplication):
            QApplication.instance().profiler = None
        gc.callbacks.remove(diagnostics.gc_callback)
        if pressed:
            left_button(False)
        if native and current != origin and cursor_pos() == current and is_foreground(window):
            move_to(*origin)
        trace.detach()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-mouse", action="store_true", help="允许短时接管系统指针")
    parser.add_argument("--maximized", action="store_true", help="最大化 Demo 窗口")
    parser.add_argument("--zoom", type=float, default=1.0)
    parser.add_argument("--seconds", type=float, default=1.1)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--retry-deactivated", type=int, default=0,
                        help="Qt 事件模式下允许因失焦回滚而重测的总次数，默认不重测")
    parser.add_argument("--large", action="store_true", help="使用千节点示例")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-resources", action="store_true",
                        help="仅核对交互和提交耗时，不采集资源，不能用于完整性能验收")
    parser.add_argument("--memory-trace", action="store_true",
                        help="Windows 独立进程每 250 毫秒采集系统内存与本进程硬缺页")
    parser.add_argument("--trace", action="store_true",
                        help="在报告旁输出各轮原始事件与 Qt 画面提交时间 CSV")
    parser.add_argument("--profile-events", action="store_true",
                        help="额外测量 Qt 事件的墙钟与线程 CPU 耗时，可能增加分发开销")
    args = parser.parse_args()
    if args.no_resources and args.memory_trace:
        parser.error("跳过资源采样与启用内存跟踪不可同时指定")
    if args.native_mouse and sys.platform != "win32":
        parser.error("系统指针模式仅支持 Windows，其他平台请使用默认 Qt 事件")
    if args.retry_deactivated < 0 or (args.native_mouse and args.retry_deactivated):
        parser.error("失焦重测次数须非负，原生指针模式禁止重测")
    if not 0.25 <= args.zoom <= 1.5:
        parser.error("本次拖动轨迹适用的缩放范围为 0.25 至 1.5")
    if args.rounds < 1 or not math.isfinite(args.seconds) or args.seconds < 1:
        parser.error("至少一轮且每轮至少一秒")
    mode = "native" if args.native_mouse else "qt"
    if args.output is None:
        args.output = ROOT / "temp" / f"blueprint_{mode}.json"
    if args.memory_trace and (args.output.exists() or args.output.with_suffix(".memory.csv").exists()):
        parser.error("报告已存在，请指定新的 --output 以保留原始记录")
    if args.memory_trace and sys.platform != "win32":
        parser.error("系统内存计数器仅适用于 Windows")

    app_class = ProfiledApplication if args.profile_events else QApplication
    app = QApplication.instance() or app_class([])
    if args.profile_events and not isinstance(app, ProfiledApplication):
        raise RuntimeError("需在独立进程启动事件诊断")
    if args.native_mouse:
        from tests.perf.native_input import cursor_pos, is_foreground
        original = cursor_pos()
        QTest.qWait(400)
        if cursor_pos() != original or QApplication.mouseButtons() != Qt.NoButton:
            raise RuntimeError("已有指针活动，未打开测试窗口")
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating, not args.native_mouse)
    if not args.native_mouse:
        # 合成手势由 sendEvent 定向发送。Qt 窗口忽略真实指针，避免用户的
        # 正常移动被误认成丢失松手，也不会拦截用户在其他应用中的操作。
        window.setWindowFlag(Qt.WindowTransparentForInput)
        window.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    position_window(window, app.primaryScreen(), 1440, 900)
    window.showMaximized() if args.maximized else window.show()
    window.navigate("blueprint")
    QTest.qWait(600)
    try:
        page = window._page_cache["blueprint"]
        if args.large:
            page.build_large_graph()
            ids = ["demo-large-node-510"]
        else:
            ids = [page.preset_ids[1], page.preset_ids[3]]
        if args.native_mouse and (not is_foreground(window) or cursor_pos() != original):
            raise RuntimeError("窗口未取得前台或指针已移动，未发送任何输入")
        viewport = page.canvas._viewport
        assert viewport.active_backend() == "canvas-widget"
        report = {
            "input": mode, "scope": "事件至 Qt 提交及松手处理，未测显示器实际呈现",
            "test": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "memory_trace": args.output.with_suffix(".memory.csv").name if args.memory_trace else None,
            "resource_sampling": not args.no_resources,
            "source": subprocess.check_output(
                ["git", "rev-parse", "uniform_style"], cwd=ROOT, text=True).strip(),
            "api": viewport.rhi_api(), "dpr": window.devicePixelRatioF(),
            "device": device_info(viewport),
            "qt": qVersion(), "platform": app.platformName(),
            "refresh_hz": window.screen().refreshRate(),
            "window_size": list(window.size().toTuple()),
            "nodes": len(page.graph.nodes()), "edges": len(page.graph.edges()),
            "maximized": window.isMaximized(), "large_graph": args.large,
            "expected_cases": args.rounds * len(ids), "status": "incomplete",
            "cases": [], "deactivated": [],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)

        def save():
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                   encoding="utf-8")

        save()
        with memory_trace(args.output.with_suffix(".memory.csv") if args.memory_trace else None):
            measure_rounds(args, ids, report, save, window, page)
    finally:
        window.close()
        QTest.qWait(80)


def measure_rounds(args, ids, report, save, window, page):
    for index in range(args.rounds):
        for node_id in ids:
            trace_path = (args.output.with_suffix(f".{len(report['cases']) + 1:02d}.csv")
                          if args.trace else None)
            while True:
                started = time.perf_counter()
                try:
                    result = drag(window, page, node_id, args.zoom, args.native_mouse,
                                  args.seconds, trace_path, resources=not args.no_resources)
                except DeactivatedDrag as exc:
                    report["deactivated"].append({
                        "round": index + 1, "node": page.graph.node(node_id).type_name,
                        "seconds": time.perf_counter() - started, "events": exc.args[0],
                    })
                    save()
                    if len(report["deactivated"]) > args.retry_deactivated:
                        raise
                    print("检测到窗口失焦，已核对回滚，整轮重测", file=sys.stderr)
                    continue
                report["cases"].append({**result, "round": index + 1})
                save()
                break
    if any(max(case["release_processing_ms"], case["release_to_submission_ms"],
               case["max_gap_ms"]) >= 100
           for case in report["cases"]):
        report["status"] = "failed"
        save()
        raise AssertionError("出现至少 100 毫秒的拖动停顿或松手延迟")
    report["status"] = "passed"
    save()


if __name__ == "__main__":
    with checked_callbacks():
        main()
