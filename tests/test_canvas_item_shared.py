# -*- coding: utf-8 -*-
"""同一真实窗口中的直接 Canvas 视口和生命周期回归。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QWidget
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_item_viewport import CanvasItemLineChartViewport
from tests.perf.backend_policy import verify_rhi
from tests.perf.qt_workspace import dispose, passive
from tests.perf.qt_window_check import checked_callbacks

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)


def pump(milliseconds=400):
    deadline = time.perf_counter() + milliseconds / 1000
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.005)


def replace(chart):
    viewport = CanvasItemLineChartViewport(chart, parent=chart)
    old = chart._viewport
    chart._viewport = viewport
    old.close()
    old.deleteLater()
    return viewport


def check(name):
    def decorate(function):
        try:
            with checked_callbacks():
                function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


@check("同窗口独立 RHI 视图并保持各自几何与生命周期")
def _():
    window = QMainWindow()
    passive(window)
    central = QWidget(window)
    layout = QHBoxLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    window.setCentralWidget(central)
    charts = []
    for index in range(2):
        chart = ChartWidget(central)
        chart.set_option({"animation": False, "xAxis": {"type": "value"},
                          "yAxis": {"type": "value"},
                          "series": [{"type": "line", "data": [1, 3 + index, 2],
                                      "showSymbol": False}]})
        layout.addWidget(chart)
        charts.append(chart)
    window.resize(1100, 600)
    window.show()
    viewports = [replace(chart) for chart in charts]
    for viewport in viewports:
        viewport.show()
    pump()
    try:
        first, second = viewports
        assert first._view is first and second._view is second
        for chart, viewport in zip(charts, viewports):
            assert viewport.size() == chart.size()
            assert viewport.pos() == QPointF(0, 0).toPoint(), (
                viewport.pos(), chart.pos(), viewport.pos())
            verify_rhi(viewport, viewport.rhi_api())
        received = []
        original_press = charts[0].keyPressEvent
        original_release = charts[0].keyReleaseEvent
        charts[0].keyPressEvent = lambda event: received.append(("press", event.key()))
        charts[0].keyReleaseEvent = lambda event: received.append(("release", event.key()))
        first.setFocus()
        QTest.keyClick(first, Qt.Key_A)
        assert received == [("press", Qt.Key_A), ("release", Qt.Key_A)]
        charts[0].keyPressEvent = original_press
        charts[0].keyReleaseEvent = original_release
        session = charts[0].stream(window=3, interval=0.01, auto_scale=False)
        window.showMinimized()
        pump()
        assert window.isMinimized()
        assert all(not chart._ui_active for chart in charts)
        assert all(not viewport._sync_timer.isActive() for viewport in viewports)
        assert not session._timer.isActive()
        session.write([8, 2, 7])
        pump(100)
        assert list(charts[0].series_renderers[0].data_view()) == [1, 3, 2]
        window.showNormal()
        pump()
        assert all(chart._ui_active for chart in charts)
        assert session._timer.isActive()
        assert list(charts[0].series_renderers[0].data_view()) == [8, 2, 7]
        session.close()
        assert first._view is first and first.isVisible()
        charts[0].hide()
        pump()
        assert not first.isVisible()
        assert second._view is second and second.isVisible()
        charts[0].show()
        pump()
        assert first._view is first and first.isVisible()
        assert first._line_views[0]._points == charts[0].series_renderers[0]._points
    finally:
        dispose(window)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
