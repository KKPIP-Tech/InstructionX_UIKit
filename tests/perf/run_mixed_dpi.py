# -*- coding: utf-8 -*-
"""在不同 DPR 的真实屏幕之间复用工作区、浮窗、图表和蓝图，核对几何与像素。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np
from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, qVersion
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget
from shiboken6 import isValid

from InstructionX_UIKit import (
    DockManager, DockPanelSpec, FloatingPanel, WindowPlacement, WorkspaceWindowLayout,
    WorkspaceWindowManager,
)
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit._screen import window_screen
from tests.perf.qt_frame_probe import device_info
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive, send_mouse


def screen_at(index):
    return QApplication.screens()[index]


def assert_geometry(window, screen, rect, *, frame=False):
    assert window.isVisible() and window.windowHandle().isExposed()
    assert window_screen(window) is screen
    assert window.devicePixelRatioF() == screen.devicePixelRatio()
    assert screen.availableGeometry().contains(window.frameGeometry()), window.frameGeometry()
    current = window.frameGeometry() if frame else window.geometry()
    error = max(abs(a - b) for a, b in zip(rect.getRect(), current.getRect()))
    assert error <= 1, (rect, current)
    return current.getRect()


def render_pixels(view):
    assert view.active_backend() == "canvas-widget"
    device = device_info(view)
    size = device["target_pixels"]
    dpr = view.devicePixelRatioF()
    for actual, logical in zip(size, view.size().toTuple()):
        assert abs(actual - logical * dpr) <= 1, (size, view.size(), dpr)
    image = QCanvasPainterWidget.grabFramebuffer(view).convertToFormat(QImage.Format_RGBA8888)
    assert not image.isNull() and image.size().toTuple() == size
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)
    rgb = pixels[:, :image.width(), :3].copy()
    assert rgb.std() > 4, "绘制目标接近纯色"
    return rgb, device


def drag_blueprint(canvas):
    """按逻辑坐标拖动，核对新旧标题位置的实际物理像素和最后一次松手。"""
    widget = canvas.node_widget("test")
    node = widget.node
    start = QPointF(node.pos)
    screen_pos = widget.mapToGlobal(QPoint(40, 13))
    accent = np.array(widget.accent_color().getRgb()[:3])
    origin = widget.pos()
    scale = canvas.devicePixelRatioF()

    def ink(image, pos):
        x0, y0 = round((pos.x() + 10) * scale), round((pos.y() + 4) * scale)
        patch = image[y0:y0 + round(16 * scale), x0:x0 + round(55 * scale)]
        return float((np.abs(patch.astype(int) - accent).max(axis=2) < 10).mean())

    before, device = render_pixels(canvas._viewport)
    assert ink(before, origin) > 0.45
    send_mouse(widget, QEvent.MouseButtonPress, screen_pos)
    try:
        offset = QPoint(95, 42)
        send_mouse(widget, QEvent.MouseMove, screen_pos + offset)
        QTest.qWait(70)
        middle, _ = render_pixels(canvas._viewport)
        assert canvas._drag is not None and widget.pos() == origin + offset
        assert ink(middle, origin) < 0.2 and ink(middle, origin + offset) > 0.45
    finally:
        offset = QPoint(112, 48)
        send_mouse(widget, QEvent.MouseButtonRelease, screen_pos + offset)
    QTest.qWait(55)
    assert canvas._drag is None and node.pos == start + QPointF(offset)
    assert widget.pos() == origin + offset
    after, _ = render_pixels(canvas._viewport)
    assert ink(after, widget.pos()) > 0.45
    assert canvas.graph.undo() and node.pos == start and widget.pos() == origin
    return device


def update_chart(chart, seq):
    before, device = render_pixels(chart._viewport)
    data = np.array([1, 6, 2, 7, 1, 5, 2, 4], dtype=float)
    if seq % 2 == 0:
        data = 8 - data
    assert chart.set_stream_data(data, series=0)
    QTest.qWait(65)
    after, _ = render_pixels(chart._viewport)
    assert np.array_equal(chart.option()["series"][0]["data"], data)
    assert np.count_nonzero(np.any(before != after, axis=2)) > chart.width()
    return device


def create_window():
    window = QMainWindow()
    passive(window)
    central = QWidget(window)
    layout = QVBoxLayout(central)
    chart = ChartWidget(central)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value", "min": 0, "max": 8},
                      "series": [{"type": "line", "data": [1, 6, 2, 7, 1, 5, 2, 4]}]})
    chart.anim.stop()
    chart.anim.set_progress(1.0)
    graph = BlueprintGraph()
    node = BlueprintNode("probe", "跨屏拖动", node_id="test")
    node.pos = QPointF(45, 38)
    node.add_output("out", "输出", "any")
    graph.add_node(node)
    graph.clear_history()
    canvas = BlueprintCanvas(graph, central)
    layout.addWidget(chart, 1)
    layout.addWidget(canvas, 1)
    window.setCentralWidget(central)
    docks = DockManager(window)
    dock = docks.add_panel(DockPanelSpec("inspect", "属性", area="right"), QLabel("内容", window))
    dock.setAttribute(Qt.WA_ShowWithoutActivating)
    return window, docks, chart, canvas


def exercise(indices, report):
    window, docks, chart, canvas = create_window()
    manager = WorkspaceWindowManager(parent=window)
    manager.register_window("main", window)
    floating = FloatingPanel("独立面板", QLabel("跨屏内容", window), window)
    passive(floating)
    dock = docks.panel("inspect")
    try:
        first = screen_at(indices[1])
        expose(window, first, 860, 640)
        initial = QRect(dock.mapToGlobal(QPoint()), dock.size())
        assert docks.set_panel_area("inspect", "float")
        QTest.qWait(75)
        assert_geometry(dock, first, initial)
        assert floating.restore_geometry((*first.availableGeometry().topLeft().toTuple(), 320, 240),
                                         screen=first)
        floating.show()
        QTest.qWait(90)
        assert first.availableGeometry().contains(floating.frameGeometry())
        initial_views = (chart._viewport, canvas._viewport)
        changes = []
        window.windowHandle().screenChanged.connect(lambda s: changes.append(s.devicePixelRatio()))
        for seq, index in enumerate(indices):
            mode = ("light", "dark")[(seq // 2) % 2]
            ThemeManager.instance().set_mode(mode)
            screen = screen_at(index)
            available = screen.availableGeometry()
            frame = QRect(available.topLeft() + QPoint(52, 74), QSize(884, 682))
            panel = QRect(available.topLeft() + QPoint(375, 136), QSize(420, 315))
            snapshot = WorkspaceWindowLayout()
            snapshot.add_window(WindowPlacement("main", screen_name=screen.name(),
                                                 geometry=frame.getRect()))
            previous_changes = len(changes)
            assert manager.restore_layout(snapshot) == ()
            assert docks.set_panel_area("inspect", "float", floating_geometry=panel.getRect())
            assert floating.restore_geometry(panel.getRect(), screen=screen)
            QTest.qWait(160)
            row = {
                "mode": mode, "dpr": screen.devicePixelRatio(), "screen": index,
                "available": available.getRect(), "requested_frame": frame.getRect(),
                "requested_panel": panel.getRect(),
                "frame": assert_geometry(window, screen, frame, frame=True),
                "dock": assert_geometry(dock, screen, panel),
                "floating": assert_geometry(floating, screen, panel),
            }
            assert (chart._viewport, canvas._viewport) == initial_views
            assert chart.devicePixelRatioF() == canvas.devicePixelRatioF() == screen.devicePixelRatio()
            assert len(changes) > previous_changes and changes[-1] == screen.devicePixelRatio()
            row["chart"] = update_chart(chart, seq)
            row["blueprint"] = drag_blueprint(canvas)
            for _ in range(3):
                saved = WorkspaceWindowLayout.from_dict(manager.save_layout().to_dict())
                assert manager.restore_layout(saved) == ()
                QTest.qWait(25)
                assert_geometry(window, screen, frame, frame=True)
            assert_geometry(dock, screen, panel)
            assert_geometry(floating, screen, panel)
            report["cases"].append(row)
            print(f"[通过] {mode} 屏幕 {index} DPR {row['dpr']}，外框 {row['frame']}，"
                  f"图表 {row['chart']['target_pixels']}，蓝图 {row['blueprint']['target_pixels']}")
        report["screen_changes"] = changes
        assert len(changes) >= len(indices)
        for index in indices[:2]:
            screen = screen_at(index)
            available = screen.availableGeometry()
            assert floating.restore_geometry(available.getRect(), screen=screen)
            QTest.qWait(65)
            assert screen.availableGeometry().contains(floating.frameGeometry())
            assert window_screen(floating) is screen
            assert_geometry(floating, screen, available, frame=True)
        report["full_area"] = True
        assert docks.set_panel_area("inspect", "right")
        assert docks.panel_area("inspect") == "right"
        assert not dock.isFloating()
    finally:
        dispose(floating)
        dispose(window)
    assert not any(isValid(item) for item in (chart, canvas, dock))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("报告已经存在，请指定新名称")
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    screens = app.screens()
    primary = screens.index(app.primaryScreen())
    other = next((i for i, s in enumerate(screens)
                  if s.devicePixelRatio() != screens[primary].devicePixelRatio()), None)
    if other is None or app.platformName() in ("minimal", "offscreen"):
        print("[未验证] 需要两块不同缩放比例的真实屏幕")
        return 2
    if any(screens[i].availableGeometry().width() < 936
           or screens[i].availableGeometry().height() < 756 for i in (primary, other)):
        print("[未验证] 当前屏幕可用区域不足以放入测试工作区")
        return 2
    report = {
        "source": subprocess.check_output(["git", "rev-parse", "uniform_style"], text=True).strip(),
        "test": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "time": datetime.now(timezone.utc).isoformat(), "qt": qVersion(),
        "qpa": app.platformName(), "cases": [], "pass": False,
        "scope": "Qt 工作区跨屏恢复，定向蓝图拖动与绘制目标像素。未测量物理鼠标或桌面呈现。",
    }
    try:
        with checked_callbacks():
            exercise([primary, other] * 2, report)
        report["pass"] = True
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
