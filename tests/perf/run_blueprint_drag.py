# -*- coding: utf-8 -*-
"""用 Windows 系统指针拖动主 Demo 节点，核验落点和对应坐标的 Qt 提交帧。"""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks


class Trace(QObject):
    """仅记录真实输入及相应绘制坐标，不改变控件的事件处理顺序。"""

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
        self.connection = canvas._viewport.frameSubmitted.connect(self.record_frame)
        target.installEventFilter(self)
        canvas._viewport.installEventFilter(self)

    def eventFilter(self, obj, event):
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
        self.canvas._viewport.disconnect(self.connection)
        self.deleteLater()


def drag(window, page, node_id, zoom):
    from tests.perf.native_input import (
        client_to_physical, cursor_pos, is_foreground, left_button,
    )
    from ctypes import WinDLL

    def move_to(x, y):
        # 指针若被使用者移动，立即放弃，不重试或覆盖外部输入。
        if not user32.SetCursorPos(x, y) or cursor_pos() != (x, y):
            raise RuntimeError("系统指针不可控，已停止本轮输入")
        return x, y

    user32 = WinDLL("user32", use_last_error=True)

    canvas = page.canvas
    canvas.set_zoom(zoom)
    canvas.center_on(node_id)
    QTest.qWait(240)
    target = canvas.node_widget(node_id)
    initial = QPointF(target.node.pos)
    start = target.pos() + QPoint(round(52 * zoom), round(14 * zoom))
    origin = cursor_pos()
    current = origin
    pressed = False
    trace = Trace(canvas, target)
    try:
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
        QTest.qWait(60)
        assert trace.press is not None and canvas._drag is not None, "未收到原生按下事件"
        began = time.perf_counter()
        previous = start
        sent = []
        while True:
            t = min(1.0, (time.perf_counter() - began) / 1.1)
            point = start + QPoint(round(120 * math.sin(3 * math.pi * t) + 80 * t),
                                   round(12 * math.sin(4 * math.pi * t)))
            if point != previous:
                if (not is_foreground(window) or not canvas.rect().contains(point)
                        or cursor_pos() != current):
                    raise RuntimeError("检测到外部输入或焦点变化，终止拖动")
                current = move_to(*client_to_physical(canvas, point))
                previous = point
                sent.append(time.perf_counter())
            if t >= 1.0:
                break
            deadline = time.perf_counter() + 0.008
            while time.perf_counter() < deadline:
                QApplication.processEvents()
                time.sleep(0.0005)
        released = time.perf_counter()
        left_button(False)
        pressed = False
        while canvas._drag is not None and time.perf_counter() - released < 0.5:
            QApplication.processEvents()
        ended = time.perf_counter()
        assert canvas._drag is None and trace.release, "松手未结束拖动"
        final = canvas.scene_to_view(target.node.pos)
        assert (final - trace.release[1]).manhattanLength() < 0.001
        assert (final - trace.initial - QPointF(80, 0)).manhattanLength() <= 2
        assert (QPointF(target.pos()) - final).manhattanLength() < 2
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
            "node": target.node.type_name, "zoom": zoom,
            "canvas_size": [canvas.width(), canvas.height()],
            "pointer_updates": len(sent), "mouse_moves": len(trace.moves),
            "max_send_gap_ms": float(max(np.diff([began] + sent + [released])) * 1000),
            "max_input_gap_ms": float(max(np.diff([began] + received + [ended])) * 1000),
            "moving_submissions": len(moving),
            "gap_p95_ms": float(np.percentile(intervals, 95)),
            "max_gap_ms": float(max(intervals)),
            "event_to_submission_median_ms": float(np.median(delays)),
            "event_to_submission_p95_ms": float(np.percentile(delays, 95)),
            "release_processing_ms": (ended - released) * 1000,
            "release_to_submission_ms": (trace.final_frame - released) * 1000,
            "view_displacement": [(final - trace.initial).x(), (final - trace.initial).y()],
        }
        assert page.graph.undo() and target.node.pos == initial, "拖动撤销不准确"
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return result
    finally:
        if pressed:
            left_button(False)
        if current != origin and cursor_pos() == current and is_foreground(window):
            move_to(*origin)
        trace.detach()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-mouse", action="store_true", help="允许短时接管系统指针")
    parser.add_argument("--maximized", action="store_true", help="最大化 Demo 窗口")
    parser.add_argument("--zoom", type=float, default=1.0)
    parser.add_argument("--large", action="store_true", help="使用千节点示例")
    parser.add_argument("--output", type=Path, default=ROOT / "temp" / "blueprint_native.json")
    args = parser.parse_args()
    if not args.native_mouse or sys.platform != "win32":
        parser.error("本脚本需要 Windows 原生输入及显式 --native-mouse 参数")
    if not 0.5 <= args.zoom <= 1.5:
        parser.error("本次拖动轨迹适用的缩放范围为 0.5 至 1.5")
    from tests.perf.native_input import cursor_pos, is_foreground

    app = QApplication.instance() or QApplication([])
    original = cursor_pos()
    QTest.qWait(400)
    if cursor_pos() != original or QApplication.mouseButtons() != Qt.NoButton:
        raise RuntimeError("已有指针活动，未打开测试窗口")
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.resize(1440, 900)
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
        if not is_foreground(window) or cursor_pos() != original:
            raise RuntimeError("窗口未取得前台或指针已移动，未发送任何输入")
        viewport = page.canvas._viewport
        assert viewport.active_backend() == "canvas-widget"
        report = {
            "scope": "Windows 原生指针至 Qt 提交及松手处理，未测显示器实际呈现",
            "source": subprocess.check_output(
                ["git", "rev-parse", "uniform_style"], cwd=ROOT, text=True).strip(),
            "api": viewport.rhi_api(), "dpr": window.devicePixelRatioF(),
            "maximized": window.isMaximized(), "large_graph": args.large,
            "cases": [drag(window, page, node_id, args.zoom) for node_id in ids],
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if any(max(case["release_processing_ms"], case["release_to_submission_ms"],
                   case["max_gap_ms"]) >= 100
               for case in report["cases"]):
            raise AssertionError("出现至少 100 毫秒的拖动停顿或松手延迟")
    finally:
        window.close()
        QTest.qWait(80)


if __name__ == "__main__":
    with checked_callbacks():
        main()
