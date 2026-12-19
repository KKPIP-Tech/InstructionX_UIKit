# -*- coding: utf-8 -*-
"""在真实 Demo 上以定向 Qt 事件验证千节点平移、滚轮和框选到对应场景提交。"""

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter, sleep, thread_time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, qVersion
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.run_blueprint_drag import Diagnostics, ProfiledApplication
from tests.perf.run_realtime import process_sample


def mouse(view, event_type, point, button):
    event = QMouseEvent(
        event_type, point, view.mapToGlobal(point),
        Qt.NoButton if event_type == QEvent.MouseMove else button,
        Qt.NoButton if event_type == QEvent.MouseButtonRelease else button,
        Qt.NoModifier)
    QApplication.sendEvent(view, event)


def wheel(view, point, direction):
    event = QWheelEvent(point, view.mapToGlobal(point), QPoint(), QPoint(0, direction * 120),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(view, event)
    assert event.isAccepted()


def view_state(canvas):
    return ((canvas.zoom(), canvas._offset.x(), canvas._offset.y()), repr(canvas._band),
            (tuple(canvas.selected_nodes()), tuple(canvas.selected_edges())))


class Submission:
    """只接受渲染器同步过的同一视图、选区和框选矩形。"""

    def __init__(self, canvas):
        self.canvas = canvas
        self.view = canvas._viewport
        self.expected = None
        self.stamp = None
        self.connection = self.view.frameSubmitted.connect(self.record)

    def record(self):
        if self.expected is None or self.stamp is not None:
            return
        renderer = self.view._canvas_renderer
        if renderer._static_scene is None or renderer._component_scene is None:
            return
        key = renderer._static_scene.key[1]
        if (key.view[2:5], key.band, key.selection) != self.expected:
            return
        if renderer._component_scene.key.view != key.view:
            return
        overlay = renderer._overlay_scene
        if key.band != "None" and (overlay is None or overlay.key[2] != key.band):
            return
        if key.band == "None" and overlay is not None:
            return
        self.stamp = perf_counter()

    def wait(self):
        self.expected = view_state(self.canvas)
        self.stamp = None
        deadline = perf_counter() + 4
        while self.stamp is None:
            QApplication.processEvents()
            if perf_counter() >= deadline:
                raise AssertionError(f"等待蓝图场景提交超时 {self.expected}")
            if self.stamp is None:
                sleep(0.0005)
        self.expected = None
        return self.stamp


def summarize(values):
    return {"p50_ms": float(np.percentile(values, 50)),
            "p95_ms": float(np.percentile(values, 95)),
            "p99_ms": float(np.percentile(values, 99)),
            "max_ms": float(max(values)),
            "over_100_ms": int(np.count_nonzero(np.asarray(values) >= 100))}


def check_geometry(canvas, node_id):
    widget = canvas.node_widget(node_id)
    origin = canvas.scene_to_view(widget.node.pos)
    assert widget.pos() == QPoint(int(origin.x()), int(origin.y()))
    assert not canvas._gesture_deferred and not canvas._zooming
    assert not canvas._panning and canvas._band is None
    assert not canvas.graph.can_undo()
    assert len(canvas.graph.nodes()) == 1000 and len(canvas.graph.edges()) == 5000
    for item in canvas._node_widgets.values():
        if item.isHidden():
            continue
        pos = canvas.scene_to_view(item.node.pos)
        assert item.pos() == QPoint(int(pos.x()), int(pos.y())), item.node.id
        assert canvas._spatial_index.rect(item.node.id) == QRectF(item.node.pos, item.node.size)


def measure(page, action, seconds, path, profile=False, *, resources=True):
    canvas = page.canvas
    viewport = canvas._viewport
    canvas.clear_selection()
    canvas.set_zoom(0.25)
    node_id = "demo-large-node-42" if action == "band" else "demo-large-node-510"
    canvas.center_on(node_id)
    QTest.qWait(360)
    check_geometry(canvas, node_id)
    center = QPointF(canvas.width() * 0.45, canvas.height() * 0.45)
    anchor = canvas.view_to_scene(center)
    origin = QPointF(canvas._offset)
    corner = canvas.scene_to_view(QPointF(-70, -70))
    if action == "band":
        assert canvas.rect().contains(corner.toPoint())
        assert canvas._edge_at(canvas.view_to_scene(corner)) is None
    nodes = [(node.id, QRectF(node.pos, node.size)) for node in page.graph.nodes()]
    before = process_sample() if resources else None
    probe = Submission(canvas)
    rows = []
    samples = []
    app = QApplication.instance()
    diagnostics = Diagnostics() if profile else None
    if profile:
        app.profiler = diagnostics
    settle_ms = None
    panning = action in ("pan", "pan_pixels")
    button = Qt.MiddleButton if panning else Qt.LeftButton
    start = center if panning else corner
    size = viewport.renderTarget().pixelSize()
    ux, uy = viewport.width() / size.width(), viewport.height() / size.height()
    step = 0
    initial = perf_counter()
    last = initial
    previous_cpu = thread_time()

    def checkpoint(label):
        if not resources:
            return
        samples.append({"event": label, "at_ms": (perf_counter() - initial) * 1000,
                        **process_sample()})

    def record(kind, begin):
        nonlocal last, previous_cpu
        elapsed = (perf_counter() - begin) * 1000
        submitted = probe.wait()
        cpu = thread_time()
        rows.append((kind, (begin - initial) * 1000, elapsed, (submitted - initial) * 1000,
                     (submitted - begin) * 1000, (submitted - last) * 1000,
                     canvas.zoom(), canvas._offset.x(), canvas._offset.y(),
                     len(canvas.selected_nodes()), viewport.sync_times[-1], viewport.paint_times[-1],
                     (cpu - previous_cpu) * 1000,
                     int(getattr(viewport._component_scene, "image", None) is not None)))
        previous_cpu = cpu
        if profile and resources and (
                submitted - last >= 0.1 or kind == "release"
                or submitted - (samples[-1] if samples else before)["time"] >= 1):
            checkpoint(kind)
        last = submitted

    try:
        while last - initial < seconds or step < 4:
            begin = perf_counter()
            if action == "zoom":
                direction = 1 if step % 8 < 4 else -1
                expected_zoom = canvas.zoom() * 1.15 ** direction
                wheel(viewport, center, direction)
                assert abs(canvas.zoom() - expected_zoom) < 1e-6
                assert (canvas.view_to_scene(center) - anchor).manhattanLength() < 1e-5
                record("wheel", begin)
            else:
                if step == 0:
                    mouse(viewport, QEvent.MouseButtonPress, start, button)
                if panning:
                    delta = QPointF(120 * math.sin(0.19 * (step + 1)),
                                    68 * math.sin(0.29 * (step + 1)))
                    if action == "pan_pixels":
                        # 与小数轨迹使用相同振幅，按实际目标分辨率给出整物理像素。
                        delta = QPointF(round(delta.x() / ux) * ux,
                                        round(delta.y() / uy) * uy)
                else:
                    delta = QPointF(210 + 135 * math.sin(step * 0.17),
                                    170 + 96 * math.cos(step * 0.21))
                assert canvas.rect().contains((start + delta).toPoint())
                mouse(viewport, QEvent.MouseMove, start + delta, button)
                if panning:
                    assert (canvas._offset - origin - delta).manhattanLength() < 1e-6
                else:
                    assert canvas._band == (start, start + delta)
                record("move", begin)
            step += 1
        if action == "zoom":
            if profile:
                checkpoint("before_settle")
            deadline = perf_counter() + 3
            while canvas._zooming and perf_counter() < deadline:
                QTest.qWait(5)
            settle_ms = (perf_counter() - last) * 1000
            if profile:
                checkpoint("after_settle")
        else:
            end = start + delta + QPointF(8, 6)
            if action == "band":
                end = start + QPointF(358, 264)
                rect = QRectF(canvas.view_to_scene(start), canvas.view_to_scene(end)).normalized()
                expected = {nid for nid, bounds in nodes if rect.intersects(bounds)}
            begin = perf_counter()
            mouse(viewport, QEvent.MouseButtonRelease, end, button)
            record("release", begin)
            if panning:
                assert (canvas._offset - origin - end + start).manhattanLength() < 1e-6
            else:
                assert expected and set(canvas.selected_nodes()) == expected
        check_geometry(canvas, node_id)
    finally:
        if profile:
            app.profiler = None
        viewport.disconnect(probe.connection)
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(("kind", "input_ms", "dispatch_ms", "submission_ms",
                             "latency_ms", "gap_ms", "zoom", "x", "y", "selected",
                             "sync_ms", "paint_ms", "thread_ms", "node_layer"))
            writer.writerows(rows)
    return {
        "action": action, "seconds": last - initial, "steps": step, "trace": path.name,
        "input_to_submission": summarize([row[4] for row in rows]),
        "submission_gap": summarize([row[5] for row in rows]),
        "dispatch": summarize([row[2] for row in rows]),
        "sync": summarize([row[10] for row in rows]),
        "paint": summarize([row[11] for row in rows]),
        "node_layer_frames": sum(row[13] for row in rows),
        "target_pixels": size.toTuple(),
        "selected": len(canvas.selected_nodes()),
        "release_ms": rows[-1][4] if rows[-1][0] == "release" else None,
        "zoom_settle_including_timer_ms": settle_ms,
        "resource_samples": samples, "slow_events": diagnostics.events if profile else [],
        "longest_event_ms": diagnostics.longest if profile else None,
        "before": before, "after": process_sample() if resources else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=2)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--no-resources", action="store_true",
                        help="仅核对交互和提交耗时，不采集资源，不能用于完整性能验收")
    parser.add_argument("--profile-events", action="store_true",
                        help="附加记录每秒和长间隔的资源及 Qt 最慢事件，计时开销单列")
    parser.add_argument("--actions", choices=("pan", "pan_pixels", "zoom", "band"), nargs="+",
                        default=["pan", "zoom", "band"],
                        help="pan 使用连续小数轨迹，pan_pixels 附加整物理像素轨迹，均为定向 Qt 事件")
    parser.add_argument("--output", type=Path, default=ROOT / "temp/blueprint_interaction.json")
    args = parser.parse_args()
    if not math.isfinite(args.seconds) or args.seconds < 1 or args.rounds < 1:
        parser.error("至少一轮，每轮至少一秒")
    if len(set(args.actions)) != len(args.actions):
        parser.error("操作不可重复，请使用 --rounds 指定轮数")
    app_type = ProfiledApplication if args.profile_events else QApplication
    app = QApplication.instance() or app_type([])
    if args.profile_events and not isinstance(app, ProfiledApplication):
        raise RuntimeError("事件诊断需独立进程")
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.setAttribute(Qt.WA_ShowWithoutActivating)
    window.setWindowFlag(Qt.WindowTransparentForInput)
    window.setWindowFlag(Qt.WindowDoesNotAcceptFocus)
    window.resize(1440, 900)
    window.show()
    try:
        window.navigate("blueprint")
        QTest.qWait(600)
        page = window._page_cache["blueprint"]
        view = page.canvas._viewport
        assert view.active_backend() == "canvas-widget" and window.windowHandle().isExposed()
        started = perf_counter()
        page.build_large_graph()
        build_ms = (perf_counter() - started) * 1000
        assert len(page.graph.nodes()) == 1000 and len(page.graph.edges()) == 5000
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
            "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "time": datetime.now(timezone.utc).isoformat(), "os": platform.platform(),
            "qt": qVersion(), "qpa": app.platformName(), "api": view.rhi_api(),
            "window": window.size().toTuple(), "canvas": page.canvas.size().toTuple(),
            "dpr": window.devicePixelRatioF(), "refresh_hz": window.screen().refreshRate(),
            "nodes": 1000, "edges": 5000, "build_ms": build_ms,
            "scope": "定向 Qt 输入到对应 Canvas 场景提交，不含真实鼠标与外部呈现",
            "rounds": args.rounds, "seconds": args.seconds, "actions": args.actions,
            "profile_events": args.profile_events,
            "resource_sampling": not args.no_resources,
            "status": "incomplete", "cases": [],
        }

        def save():
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                   encoding="utf-8")

        save()
        for index in range(1, args.rounds + 1):
            for action in args.actions:
                path = args.output.with_suffix(f".{index:02d}.{action}.csv")
                case = measure(page, action, args.seconds, path, args.profile_events,
                               resources=not args.no_resources)
                report["cases"].append({"round": index, **case})
                print(f"第 {index} 轮 {action} 共 {case['steps']} 步，"
                      f"提交间隔 {case['submission_gap']}", flush=True)
                save()
        failed = any(row["submission_gap"]["over_100_ms"] or (row["longest_event_ms"] or 0) >= 100
                     for row in report["cases"])
        report["functional_pass"] = True
        report["status"] = "failed" if failed else "passed"
        save()
        if failed:
            raise AssertionError("交互过程中出现达到 100 毫秒的提交间隔或事件")
    finally:
        window.close()
        QTest.qWait(80)


if __name__ == "__main__":
    with checked_callbacks():
        main()
