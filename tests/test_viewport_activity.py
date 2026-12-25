# -*- coding: utf-8 -*-
"""三条视口路径下，最小化时的迟到显示、切页、还原与循环回收。"""

import gc
import os
from pathlib import Path
import sys
import weakref

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QWindowStateChangeEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.canvas_item_viewport import _CanvasActivity
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def check_late_events():
    """主动覆盖循环回收的不同顺序，不依赖某次运行恰好在此处触发回收。"""
    view = QWidget()
    activity = _CanvasActivity(view)
    try:
        assert activity.attach()
        # 先清理视口自身的状态，仍可能有一次排队的合成请求。
        activity._pending = True
        assert activity.eventFilter(view, QEvent(QEvent.UpdateRequest)) is False
        assert not activity._pending
        # Qt 尚未移除过滤器，但过滤器的 Python 属性已被回收。
        del activity._pending
        del activity._resume
        assert activity.eventFilter(view, QWindowStateChangeEvent(Qt.WindowMinimized)) is False
        del activity._window_ref
        for event in (QEvent(QEvent.Hide), QEvent(QEvent.Destroy), QEvent(QEvent.UpdateRequest),
                      QWindowStateChangeEvent(Qt.WindowMinimized)):
            assert activity.eventFilter(view, event) is False
    finally:
        dispose(view)
    print("[通过] 视口或过滤器属性已回收时，迟到的绘制和窗口状态事件不会重启视口")


def collect_visible(app, backend):
    """调用方直接丢弃独立可见窗口时，Qt 的晚到隐藏事件不应触发属性错误。"""
    os.environ["UIKIT_BLUEPRINT_BACKEND"] = os.environ["UIKIT_CHART_BACKEND"] = backend

    def build(kind):
        instance = ChartWidget() if kind == "chart" else BlueprintCanvas(BlueprintGraph())
        targets = []
        if kind == "chart":
            instance.set_option({"animation": False,
                                 "series": [{"type": "line", "data": [1, 3, 2]}]})
        elif kind == "nodes":
            for index in range(2):
                node = BlueprintNode("test", f"节点 {index}")
                node.pos = QPointF(30, 15 + index * 100)
                node.add_input("in")
                node.add_output("out")
                instance.graph.add_node(node)
                widget = instance.node_widget(node.id)
                targets.extend((widget, widget.pin_widget("out")))
            node.set_status("running")
            targets.extend((widget._spinner, widget._pulse_timer))
        passive(instance)
        instance.resize(384, 238)
        instance.show()
        QTest.qWait(70)
        view = instance._viewport
        actual = getattr(view, "active_backend", lambda: "raster")()
        assert actual == {"canvas": "canvas-widget"}.get(backend, backend), (backend, actual)
        if kind == "nodes":
            assert all(widget is not None for widget in targets)
            # Qt 清理子控件时有可能在画布的 Python 字典清空后才调用过滤器。
            # 显式覆盖这种时序，避免回归是否暴露取决于本次的回收顺序。
            window = instance._zoom_window
            del instance._zoom_window
            try:
                for target in targets[:4]:
                    for event in (QEvent.Hide, QEvent.Destroy, QEvent.MouseMove,
                                  QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                                  QEvent.MouseButtonDblClick):
                        assert instance.eventFilter(target, QEvent(event)) is False
            finally:
                instance._zoom_window = window
        return [weakref.ref(obj) for obj in (instance, view, *targets)]

    for kind in ("chart", "blueprint", "nodes"):
        for _ in range(2):
            references = build(kind)
            gc.collect()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            assert all(ref() is None for ref in references), (backend, kind)
    print(f"[通过] {backend} 图表与蓝图直接回收，视口、节点、引脚和运行指示器均已释放")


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
        # 窗口管理器确认重新可见后，才开始测量流式数据和连线的恢复。
        assert QTest.qWaitForWindowExposed(window, 2500), (backend, "图表和蓝图窗口未还原")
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
        assert QTest.qWaitForWindowExposed(window, 2500), (backend, "仅蓝图可见时窗口未还原")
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
        check_late_events()
        if app.platformName().lower() in ("offscreen", "minimal", "minimalegl"):
            collect_visible(app, "raster")
            print("[跳过] 最小化和图形设备回归需要真实桌面")
        else:
            for mode in ("canvas", "raster", "rhi"):
                exercise(app, mode)
                collect_visible(app, mode)
