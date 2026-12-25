# -*- coding: utf-8 -*-
"""真实窗口执行大图按钮往返，逐次核对绘制版本、首个匹配提交和事件间隔。

仅诊断 Qt 事件循环与画布提交。5 毫秒探针间隔会受系统调度影响，不能据此
断定应用存在长任务，亦不能作为实际呈现、资源、输入或最终性能验收。
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEventLoop, Qt, QTimer, qVersion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.pages.blueprint import BlueprintDemoPage, LARGE_GRAPH_EDGE_COUNT, LARGE_GRAPH_NODE_COUNT
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_frame_probe import device_info
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


class LoadingPage(BlueprintDemoPage):
    """测量原槽的执行时长，不改变分批调度或渲染逻辑。"""

    def __init__(self):
        self.batches = []
        self.ready_at = None
        super().__init__()

    def _advance_graph_change(self):
        begin = perf_counter()
        super()._advance_graph_change()
        end = perf_counter()
        self.batches.append((begin, end))
        if self._graph_steps is None:
            self.ready_at = end


def measure(page, large, paints):
    viewport = page.canvas._viewport
    button = page.large_graph_button if large else page.restore_preset_button
    expected = (LARGE_GRAPH_NODE_COUNT, LARGE_GRAPH_EDGE_COUNT) if large else (6, 9)
    loop = QEventLoop()
    probe = QTimer(loop)
    probe.setTimerType(Qt.PreciseTimer)
    probe.setInterval(5)
    watchdog = QTimer(loop)
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(loop.quit)
    events = []
    submissions = []
    page.batches.clear()
    page.ready_at = None
    paints.clear()

    def tick():
        now = perf_counter()
        events.append(now)
        if page.ready_at is not None and now - page.ready_at >= 0.22:
            loop.quit()

    def submitted():
        # 同窗其他控件也能触发提交。仅接收本次有新绘制的那次信号。
        if paints and (not submissions or submissions[-1][1] != len(paints)):
            submissions.append((perf_counter(), len(paints)))

    probe.timeout.connect(tick)
    connection = viewport.frameSubmitted.connect(submitted)
    try:
        probe.start()
        watchdog.start(20_000)
        start = perf_counter()
        events.append(start)
        button.click()
        clicked = perf_counter()
        assert page._graph_steps is not None and not page.save_button.isEnabled()
        loop.exec()
    finally:
        probe.stop()
        watchdog.stop()
        viewport.disconnect(connection)
    assert page.ready_at is not None and page._graph_steps is None and page.canvas.isVisible()
    assert events[-1] - page.ready_at >= 0.22, "事件循环超时或提前退出"
    assert (len(page.graph.nodes()), len(page.graph.edges())) == expected
    assert page.save_button.isEnabled() and page.large_graph_button.isEnabled()
    assert not page.graph.can_undo() and not page.graph.can_redo()
    assert len(page.batches) > 1 and len(events) > 2
    assert paints and submissions and all(
        actual == drawn == page.graph.revision for _, actual, drawn in paints), paints
    gaps = np.diff(events) * 1000
    p95, p99 = np.percentile(gaps, (95, 99))

    def elapsed(stamp):
        return (stamp - start) * 1000

    return {
        "action": "large" if large else "restore",
        "nodes": expected[0], "edges": expected[1],
        "revision": page.graph.revision,
        "click_ms": elapsed(clicked), "ready_ms": elapsed(page.ready_at),
        "first_paint_ms": elapsed(paints[0][0]),
        "first_submission_ms": elapsed(submissions[0][0]),
        "paints_ms": [elapsed(t) for t, _, _ in paints],
        "submissions_ms": [elapsed(t) for t, _ in submissions],
        "p95_gap_ms": float(p95), "p99_gap_ms": float(p99), "max_gap_ms": float(max(gaps)),
        "max_batch_ms": max(end - begin for begin, end in page.batches) * 1000,
        "batches_ms": [[elapsed(a), elapsed(b)] for a, b in page.batches],
        "ticks_ms": [elapsed(t) for t in events],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=2, help="每轮包含大图加载和恢复示例")
    parser.add_argument("--output", type=Path, required=True, help="新的 JSON 记录路径")
    args = parser.parse_args()
    if args.output.exists() or args.rounds < 1:
        parser.error("轮次须为正数，输出文件不得已存在")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    assert app.platformName() not in ("offscreen", "minimal", "minimalegl"), "需要真实桌面"
    ThemeManager.instance().apply(app)
    page = LoadingPage()
    passive(page)
    viewport = page.canvas._viewport
    paints = []
    rows = []

    def revision(ref):
        return subprocess.check_output(["git", "rev-parse", ref], cwd=ROOT, text=True).strip()

    def observe(view, painter):
        if view is viewport:
            current = view._scene_key
            paints.append((perf_counter(), page.graph.revision, current.revision if current else None))
        draw(view, painter)

    try:
        assert isinstance(viewport, CanvasBlueprintViewport), "需要真实直接 Canvas"
        draw = type(viewport).paint
        with patch.object(type(viewport), "paint", observe):
            expose(page, app.primaryScreen(), 1280, 800)
            QTest.qWait(220)
            report = {
                "source": revision("uniform_style"), "test": revision("HEAD"),
                "qt": qVersion(), "platform": app.platformName(), "api": viewport.rhi_api(),
                "device": device_info(viewport), "dpr": page.devicePixelRatioF(),
                "window": page.size().toTuple(), "canvas": page.canvas.size().toTuple(),
                "scope": "按钮至 Qt 绘制与提交，未测实际呈现或系统资源",
                "probe_ms": 5, "rounds": args.rounds, "cases": rows,
            }
            for index in range(1, args.rounds + 1):
                for large in (True, False):
                    row = measure(page, large, paints)
                    row["round"] = index
                    rows.append(row)
                    print(f"第 {index} 轮 {'大图' if large else '还原'}，"
                          f"点击 {row['click_ms']:.2f}，就绪 {row['ready_ms']:.2f}，"
                          f"首个提交 {row['first_submission_ms']:.2f}，"
                          f"最长批次 {row['max_batch_ms']:.2f}，"
                          f"探针间隔 P95 {row['p95_gap_ms']:.2f}，"
                          f"最长 {row['max_gap_ms']:.2f} 毫秒，核对 {len(paints)} 次绘制")
    finally:
        dispose(page)
    report["diagnostic_pass"] = all(max(r["max_batch_ms"], r["max_gap_ms"]) < 100 for r in rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
    if not report["diagnostic_pass"]:
        print("诊断未通过，有批次或探针间隔达到 100 毫秒，需区分应用耗时和系统调度")
        return 2
    print("大图加载与恢复短时诊断通过，仅供定位")
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
