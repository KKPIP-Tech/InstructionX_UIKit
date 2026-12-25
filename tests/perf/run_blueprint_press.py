# -*- coding: utf-8 -*-
"""用 Demo 顶层窗口核对首次按下、运动帧、落点、属性更新和单次撤销。

保留原生分辨率，不移动系统指针。仅记录 Qt 提交，不代表外部呈现或真实鼠标。
"""

import argparse
import gc
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QEventLoop, QPointF, Qt, QTimer, qVersion
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive
from tests.perf.run_blueprint_drag import Trace


STEPS = 25
INTERVAL_MS = 12
RELEASE = QPointF(145.75, 22.5)


def dispatch(canvas, kind, point):
    """把带小数的窗口坐标送入 Qt 命中测试，由窗口决定接收事件的子控件。"""
    window = canvas.window()
    handle = window.windowHandle()
    local = canvas.mapTo(window, point)
    event = QMouseEvent(
        kind, local, handle.mapToGlobal(local),
        Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
        Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier,
    )
    QApplication.sendEvent(handle, event)


def gesture(canvas, press, trace, settled, hold_ms):
    loop = QEventLoop()
    clock = QTimer(loop)
    clock.setTimerType(Qt.PreciseTimer)
    clock.setInterval(INTERVAL_MS)
    stamps = []
    failures = []

    def advance():
        try:
            index = len(stamps)
            stamps.append(perf_counter())
            if index < STEPS:
                delta = QPointF(6.25 + index * 5.5, 2.25 + index * 0.7)
                dispatch(canvas, QEvent.MouseMove, press + delta)
            elif index == STEPS:
                # 松手位置特意区别于末次移动，防止复用上一帧过关。
                dispatch(canvas, QEvent.MouseButtonRelease, press + RELEASE)
            elif (trace.final_frame is not None and settled) or stamps[-1] - stamps[STEPS] > 1:
                loop.quit()
        except Exception as exc:
            failures.append(exc)
            loop.quit()

    clock.timeout.connect(advance)
    start = perf_counter()
    dispatch(canvas, QEvent.MouseButtonPress, press)
    pressed = perf_counter()
    assert trace.press is not None and canvas._drag is not None, "按下未开始拖动"
    if hold_ms:
        QTest.qWait(hold_ms)
    advance()
    if not failures:
        clock.start()
        loop.exec()
        clock.stop()
    if failures:
        raise failures[0]
    assert len(stamps) > STEPS, "事件循环提前退出"
    return start, pressed, stamps[0], stamps[STEPS]


def measure(page, node_id, hold_ms):
    canvas, graph = page.canvas, page.graph
    widget = canvas.node_widget(node_id)
    graph.clear_history()
    canvas.center_on(node_id)
    canvas.clear_selection()
    QTest.qWait(115)
    assert page.panel.isVisible() and page.panel_form is None
    start = QPointF(widget.node.pos)
    origin = canvas.scene_to_view(start)
    # 普通图沿用原检查点。缩小到四分之一的标题按当前几何命中。
    press = origin + QPointF(38.25, 10.25) * min(1.0, canvas.zoom() / 0.75)
    trace = Trace(canvas, widget)
    settled = []
    selection = []

    def on_settled(ids):
        settled.append((perf_counter(), ids))

    def on_frame():
        if trace.press is None or selection or trace.moves:
            return
        scene = canvas._viewport._canvas_renderer._component_scene
        if scene is not None and scene.key.selection[0] == (node_id,):
            selection.append(perf_counter())

    connection = canvas.selection_settled.connect(on_settled)
    capture = canvas._viewport.frameSubmitted.connect(on_frame)
    collections = []

    def observe_gc(phase, info):
        collections.append((perf_counter(), phase, info["generation"]))

    gc.callbacks.append(observe_gc)
    try:
        began, pressed, moved, released = gesture(canvas, press, trace, settled, hold_ms)
        gc.callbacks.remove(observe_gc)
        if hold_ms:
            assert selection, "按住期间未提交选中状态"
        assert trace.release is not None and canvas._drag is None
        assert not trace.interruptions, trace.interruptions
        assert len(trace.moves) == STEPS and trace.final_frame is not None
        assert len(settled) == 1 and settled[0][1] == [node_id], settled
        assert page._panel_node is widget.node and page.panel_form is not None
        final = canvas.scene_to_view(widget.node.pos)
        error = (final - origin - RELEASE).manhattanLength()
        assert error < 1e-6, (error, final, origin)
        frames = [stamp for _, stamp, _ in trace.frames if stamp < released]
        assert len(frames) >= 2, "松手前未观察到连续的不同位置"
        # 按住期间没有位移请求，分开评估按下反馈和第一笔位移，避免掩盖选中卡顿。
        intervals = np.diff([moved if hold_ms else began, *frames, trace.final_frame]) * 1000
        middle, p95, worst = np.percentile(intervals, [50, 95, 100])
        # 用同一时钟记录事件和匹配的画面。保留未匹配的输入，不能用下一帧冒充。
        def elapsed(stamp):
            return (stamp - began) * 1000

        submissions = {index: stamp for index, stamp, _ in trace.frames if stamp < released}
        raw = [{"input_ms": elapsed(stamp),
                "submitted_ms": elapsed(submissions[i]) if i in submissions else None}
               for i, (stamp, _) in enumerate(trace.moves)]
        result = {
            "node": widget.node.type_name, "zoom": canvas.zoom(),
            "start_counter": began,
            "first_dispatch_ms": elapsed(moved), "release_dispatch_ms": elapsed(released),
            "final_submission_ms": elapsed(trace.final_frame),
            "trace": raw,
            "gc": [{"at_ms": elapsed(t), "phase": phase, "generation": generation}
                   for t, phase, generation in collections],
            "hold_ms": hold_ms, "actual_hold_ms": (moved - pressed) * 1000,
            "selection_ms": (selection[0] - began) * 1000 if selection else None,
            "move_to_submit_ms": (frames[0] - moved) * 1000,
            "press_ms": (pressed - began) * 1000,
            "first_move_ms": (frames[0] - began) * 1000,
            "moves": len(trace.moves), "distinct_before_release": len(frames),
            "median_gap_ms": float(middle), "p95_gap_ms": float(p95),
            "max_gap_ms": float(worst), "release_ms": (trace.final_frame - released) * 1000,
            "form_ms": (settled[0][0] - released) * 1000,
            "frame_before_form": trace.final_frame <= settled[0][0],
            "position_error": error,
        }
    finally:
        if observe_gc in gc.callbacks:
            gc.callbacks.remove(observe_gc)
        canvas._viewport.disconnect(capture)
        canvas.disconnect(connection)
        trace.detach()
    assert graph.undo() and not graph.can_undo(), "拖动未形成单次撤销记录"
    assert widget.node.pos == start, "撤销未恢复原始位置"
    QTest.qWait(75)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screen-size", action="store_true", help="使用主屏完整尺寸")
    parser.add_argument("--large", action="store_true", help="千节点图分别检测立即移动和按住后移动")
    parser.add_argument("--output", type=Path, help="将本次记录写入指定的新 JSON 文件")
    args = parser.parse_args()
    if args.output is not None and args.output.exists():
        parser.error("指定记录已存在，请换用新路径")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    screen = app.primaryScreen()
    window = MainWindow()
    passive(window)
    window.setWindowFlag(Qt.FramelessWindowHint)
    window.setScreen(screen)
    window.move(screen.geometry().topLeft())
    size = screen.geometry().size()
    if args.screen_size:
        window.resize(size)
    else:
        window.resize(min(1440, size.width()), min(900, size.height()))
    try:
        window.show()
        window.navigate("blueprint")
        page = window._page_cache["blueprint"]
        assert QTest.qWaitForWindowExposed(window, 2500), "主窗口未显示"
        QTest.qWait(400)
        assert isinstance(page.canvas._viewport, CanvasBlueprintViewport), "需要真实直接 Canvas"
        if page.panel.isHidden():
            page.panel_button.click()
            QTest.qWait(120)
        if args.large:
            page.build_large_graph()
            assert len(page.graph.nodes()) == 1000 and len(page.graph.edges()) == 5000
            tasks = [(0.25, "demo-large-node-510", hold) for hold in (0, 150, 0, 150)]
        else:
            tasks = [(zoom, page.preset_ids[index], 0)
                     for zoom in (1.0, 0.75) for index in (1, 2, 3, 4)]
        rows = []
        report = {
            "qt": qVersion(), "platform": app.platformName(), "dpr": window.devicePixelRatioF(),
            "window": window.size().toTuple(), "canvas": page.canvas.size().toTuple(),
            "nodes": len(page.graph.nodes()), "edges": len(page.graph.edges()),
            "interval_ms": INTERVAL_MS, "cases": rows,
        }
        print("窗口", report)
        for zoom, node_id, hold in tasks:
            page.canvas.set_zoom(zoom)
            row = measure(page, node_id, hold)
            rows.append(row)
            print(f"{row['node']} ×{row['zoom']} 按住 {hold} 毫秒，"
                  f"移动至提交 {row['move_to_submit_ms']:.2f} 毫秒，"
                  f"移动提交 {row['distinct_before_release']}/{STEPS}，"
                  f"释放至落点 {row['release_ms']:.2f} 毫秒，"
                  f"表单完成 {row['form_ms']:.2f} 毫秒，最长间隔 {row['max_gap_ms']:.2f} 毫秒")
        timely = all(r["frame_before_form"] and max(
            r["max_gap_ms"], r["selection_ms"] or 0, r["press_ms"], r["release_ms"]
        ) < 100 for r in rows)
        report["diagnostic_pass"] = timely
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if not timely:
            print("诊断未通过，存在至少 100 毫秒的停顿或属性表单早于落点提交")
            return 2
        print(f"通过 {len(rows)} 组按下、连续移动、落点、表单和撤销检查，仅计 Qt 提交")
        return 0
    finally:
        dispose(window)


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
