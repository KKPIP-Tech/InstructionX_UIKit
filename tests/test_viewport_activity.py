# -*- coding: utf-8 -*-
"""三条视口路径下，最小化时的迟到显示、切页与还原。"""

import os
from pathlib import Path
import sys

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 窗口状态回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def exercise(app, backend):
    """暂停时仍允许宿主写数据，还原时只应用最新窗口。"""
    os.environ["UIKIT_BLUEPRINT_BACKEND"] = os.environ["UIKIT_CHART_BACKEND"] = backend
    window = QMainWindow()
    passive(window)
    central = QWidget(window)
    window.setCentralWidget(central)
    layout = QVBoxLayout(central)
    chart = ChartWidget(central)
    chart.set_option({"animation": False, "series": [{"type": "line", "data": [1, 3, 2]}]})
    graph = BlueprintGraph()
    start, end = BlueprintNode("test", "起点"), BlueprintNode("test", "终点")
    start.add_output("out")
    end.add_input("in")
    end.pos = QPointF(320, 40)
    graph.add_node(start)
    graph.add_node(end)
    edge = graph.add_edge(start.id, "out", end.id, "in")
    canvas = BlueprintCanvas(graph, central)
    layout.addWidget(chart)
    layout.addWidget(canvas)
    try:
        expose(window, app.primaryScreen(), 800, 640)
        views = (chart._viewport, canvas._viewport)
        for view in views:
            name = getattr(view, "active_backend", lambda: "raster")()
            assert name == {"canvas": "canvas-widget"}.get(backend, backend), (backend, name)
        session = chart.stream(window=3, interval=0.01, auto_scale=False)
        canvas._execution.set_path([start.id, end.id])
        wire = canvas.edge_widget(edge.id)
        QTest.qWait(250)
        assert session._timer.isActive() and canvas._flow_timer.isActive()
        window.showMinimized()
        QTest.qWait(180)
        assert window.isMinimized()
        # 有的平台在最小化期间再次收到 showEvent，主动显隐保证覆盖同一路径。
        for widget in (chart, canvas):
            widget.hide()
            widget.show()
        chart.on_ui_activated()
        canvas.on_ui_activated()
        session.write([2, 5, 1, 8, 2, 7])
        offset = wire._dash_offset
        QTest.qWait(250)
        assert not chart._ui_active and not canvas._ui_active
        assert not session._timer.isActive() and not canvas._flow_timer.isActive()
        assert list(chart.series_renderers[0].data_view()) == [1, 3, 2]
        assert wire._dash_offset == offset
        for view in views:
            if backend != "raster":
                assert not view._sync_timer.isActive()
            if backend == "rhi":
                assert not view._view.isVisible() and not view._container.isVisible()
        window.showNormal()
        QTest.qWait(350)
        assert chart._ui_active and canvas._ui_active and not window.isMinimized()
        assert session._timer.isActive() and canvas._flow_timer.isActive()
        assert list(chart.series_renderers[0].data_view()) == [8, 2, 7]
        assert wire._dash_offset != offset
        if backend == "rhi":
            assert all(view._view.isVisible() and view._container.isVisible() for view in views)
        window.showMinimized()
        window.showNormal()
        window.showMinimized()
        QTest.qWait(150)
        assert not session._timer.isActive() and not canvas._flow_timer.isActive()
        chart.hide()
        window.showNormal()
        QTest.qWait(220)
        assert canvas._ui_active and not chart._ui_active and not session._timer.isActive()
        chart.show()
        QTest.qWait(180)
        assert session._timer.isActive() and chart._ui_active
        session.close()
        print(f"[通过] {backend} 图表、蓝图最小化暂停，迟到显示不重启，按可见性恢复")
    finally:
        dispose(window)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for mode in ("canvas", "raster", "rhi"):
            exercise(app, mode)
