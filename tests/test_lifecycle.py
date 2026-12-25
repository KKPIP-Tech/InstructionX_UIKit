# -*- coding: utf-8 -*-
"""图表、Blueprint 与页面宿主的激活生命周期回归。"""

import contextlib
import io
import os
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from demo.main_window import MainWindow

app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)
_FAILURES = []


def case(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
        return function
    return decorate


@case("图表隐藏暂停动画与流式定时器，恢复最新数据")
def _():
    chart = ChartWidget()
    chart.set_option({
        "xAxis": {"type": "category", "data": []},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "data": []}],
    })
    chart.resize(640, 360)
    chart.show()
    app.processEvents()
    session = chart.stream(window=32, interval=0.005)
    updates = []
    original_update = chart._viewport.update
    chart._viewport.update = lambda *args: updates.append(args) or original_update(*args)
    chart.anim.start()
    assert chart.anim.is_running()
    chart.anim._anim.setCurrentTime(chart.anim._anim.duration() // 3)
    progress = chart.anim.t
    chart.hide()
    assert not chart.anim.is_running()
    assert not session._timer.isActive()
    session.write([1, 2, 3])
    QTest.qWait(40)
    assert list(chart.series_renderers[0].data_view()) == []
    updates.clear()
    chart.update()
    assert not updates, "隐藏后不应转发重绘"
    chart.show()
    assert session._timer.isActive()
    assert chart.anim.is_running()
    assert chart.anim.t == progress and 0 < progress < 1
    assert list(chart.series_renderers[0].data_view()) == [1, 2, 3]
    assert updates, "恢复应请求最新帧"
    session.close()
    chart.close()
    chart.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("图表重复激活复用已有布局，隐藏期间的变化在恢复时生效一次")
def _():
    from unittest.mock import patch

    chart = ChartWidget()
    chart.resize(520, 260)
    chart.set_option({
        "xAxis": {"type": "category", "data": ["一", "二", "三"]},
        "yAxis": {"type": "value"},
        "series": [{"name": "折线", "type": "line", "data": [1, 2, 3]}],
    })
    chart.anim.stop()
    chart.anim.set_progress(1)
    theme = ThemeManager.instance()
    original = theme.mode
    try:
        chart.show()
        app.processEvents()
        chart._layout_all()
        series = chart.series_renderers[0]

        def resume():
            chart.show()
            chart.on_ui_activated()
            app.processEvents()
            assert chart._layout_key == chart._layout_cache_key()

        with patch.object(series, "layout", wraps=series.layout) as layout:
            chart.hide()
            resume()
            assert not layout.called
            for i, change in enumerate((
                theme.toggle,
                lambda: chart.set_stream_data([4, 3, 7]),
                lambda: chart.resize(614, 320),
                lambda: chart.set_series_visible("折线", False),
                chart.invalidate_layout,
            ), 1):
                chart.hide()
                change()
                resume()
                assert layout.call_count == i, (i, layout.call_count)
            assert list(series.data_view()) == [4, 3, 7] and not series.visible
    finally:
        chart.close()
        chart.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        theme.set_mode(original)


@case("图表与子视口重复停用时，保留第一次暂停的进度并完成绘制")
def _():
    chart = ChartWidget()
    chart.resize(520, 260)
    chart.show()
    try:
        chart.set_option({"series": [{"type": "pie", "data": [3, 1, 4]}]})
        chart.anim._anim.setCurrentTime(chart.anim._anim.duration() // 4)
        progress = chart.anim.t
        assert 0 < progress < 1
        chart.on_ui_deactivated()
        chart.hide()
        chart.on_ui_deactivated()
        QTest.qWait(40)
        assert not chart.anim.is_running() and chart.anim.t == progress
        chart.show()
        chart.on_ui_activated()
        assert chart.anim.is_running() and chart.anim.t == progress
        QTest.qWait(chart.anim._anim.duration() + 150)
        assert not chart.anim.is_running() and chart.anim.t == 1
        chart.hide()
        chart.on_ui_deactivated()
        chart.show()
        assert not chart.anim.is_running() and chart.anim.t == 1
    finally:
        chart.close()
        chart.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("隐藏中更新图表时以最新动画配置和显式停止为准")
def _():
    chart = ChartWidget()
    chart.show()
    try:
        chart.set_option({"series": [{"type": "pie", "data": [3, 1, 4]}]})
        chart.hide()
        chart.update_option({"animation": False})
        chart.show()
        assert not chart.anim.is_running() and chart.anim.t == 1
        chart.hide()
        chart.set_option({"series": [{"type": "pie", "data": [2, 7, 1]}]})
        QTest.qWait(90)
        assert not chart.anim.is_running() and chart.anim.t == 0
        chart.show()
        assert chart.anim.is_running() and chart.anim.t == 0
        chart.anim._anim.setCurrentTime(chart.anim._anim.duration() // 3)
        progress = chart.anim.t
        chart.hide()
        chart.anim.stop()
        chart.show()
        assert not chart.anim.is_running() and chart.anim.t == progress
    finally:
        chart.close()
        chart.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("隐藏、图例切换和重建配置时涟漪与航线暂停，旧定时器不累积")
def _():
    chart = ChartWidget()
    chart.show()
    series = [
        {"type": "effectScatter", "name": "点", "data": [[1, 1]]},
        {"type": "lines", "name": "线", "data": [{"coords": [[1, 1], [2, 3]]}],
         "trailEffect": {"show": True}},
    ]
    try:
        baseline = len(chart.findChildren(QTimer))
        chart.set_option({"series": series, "xAxis": {}, "yAxis": {}, "animation": False})
        before = chart.series_renderers
        QTest.qWait(120)
        phases = [r._phase for r in before]
        assert all(phase > 0 for phase in phases)
        chart.hide()
        assert all(not r._timer.isActive() for r in before)
        QTest.qWait(120)
        assert [r._phase for r in before] == phases
        for _ in range(12):
            previous = chart.series_renderers
            chart.update_option({"series": series})
            assert all(r._timer is None for r in previous)
            chart.set_series_visible("线", False)
            chart.set_series_visible("点", True)
            assert all(not r._timer.isActive() for r in chart.series_renderers)
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            assert len(chart.findChildren(QTimer)) == baseline + 2
        chart.show()
        point, line = chart.series_renderers
        assert point._timer.isActive() and not line._timer.isActive()
        chart.set_series_visible("线", True)
        assert line._timer.isActive()
        chart.set_series_visible("点", False)
        assert not point._timer.isActive()
        chart.set_option({"animation": False, "series": []})
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert len(chart.findChildren(QTimer)) == baseline
    finally:
        chart.close()
        chart.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("时间轴隐藏冻结、播放意愿保留、配置移除后释放旧实例")
def _():
    from InstructionX_UIKit.charts.interact import ChartTimeline

    chart = ChartWidget()
    chart.show()

    def timeline():
        return next(item for item in chart.components if isinstance(item, ChartTimeline))

    try:
        baseline = len(chart.findChildren(QTimer))
        chart.set_option({
            "animation": False,
            "series": [{"type": "bar", "data": [8, 2, 5]}],
            "timeline": {"data": ["甲", "乙", "丙"], "autoPlay": True, "playInterval": 100},
            "options": [{"title": {"text": str(i)}} for i in range(3)],
        })
        first = timeline()
        assert first._timer.isActive()
        chart.hide()
        assert first.playing and not first._timer.isActive()
        QTest.qWait(220)
        assert timeline() is first and first.current == 0
        chart.show()
        assert first._timer.isActive()
        first._advance()
        second = timeline()
        assert second is not first and second.current == 1 and second._timer.isActive()
        assert not first._timer.isActive()
        first._advance()
        assert timeline() is second
        chart.hide()
        second.toggle_play()
        chart.show()
        assert not second.playing and not second._timer.isActive()
        second.toggle_play()
        assert second._timer.isActive()
        chart.set_option({"animation": False, "series": []})
        assert not second._timer.isActive()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert len(chart.findChildren(QTimer)) == baseline
        assert chart._timeline_timer is None
        chart.set_option({"timeline": {"data": ["甲", "乙"]}})
        assert not timeline().playing and timeline().current == 0
    finally:
        chart.close()
        chart.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("Blueprint 隐藏停止流动且恢复已有流动状态")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("test", "起点")
    first.add_output("out")
    second = BlueprintNode("test", "终点")
    second.add_input("in")
    graph.add_node(first)
    graph.add_node(second)
    edge = graph.add_edge(first.id, "out", second.id, "in")
    assert edge is not None
    canvas = BlueprintCanvas(graph)
    canvas.resize(640, 360)
    canvas.show()
    app.processEvents()
    canvas._execution.set_path([first.id, second.id])
    assert canvas._flow_timer.isActive()
    widget = canvas.edge_widget(edge.id)
    canvas.hide()
    assert not canvas._flow_timer.isActive()
    offset = widget._dash_offset
    canvas._tick_flow()
    assert widget._dash_offset == offset
    updates = []
    original_update = canvas._viewport.update
    canvas._viewport.update = lambda *args: updates.append(args) or original_update(*args)
    canvas.update()
    assert not updates, "隐藏后不应转发重绘"
    canvas.show()
    assert canvas._flow_timer.isActive()
    assert widget.flowing
    assert updates, "恢复应请求最新帧"
    canvas.close()
    assert not canvas._flow_timer.isActive()
    canvas.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("蓝图运行节点的脉冲和旋转在隐藏、停用和删除时停止")
def _():
    from PySide6.QtTest import QTest
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph)
    canvas.resize(600, 400)
    node = graph.add_node(BlueprintNode("test", "运行中"))
    widget = canvas.node_widget(node.id)
    execution = canvas.execution()
    assert widget._pulse_timer is widget._spinner is None

    def check(active):
        assert widget._pulse_timer.isActive() == widget._spinner.isRunning() == active

    try:
        execution.start(node.id)
        check(False)
        spinner, pulse = widget._spinner, widget._pulse_timer
        canvas.show()
        QTest.qWait(120)
        check(True)
        canvas.on_ui_deactivated()
        check(False)
        phase = widget._pulse
        QTest.qWait(100)
        assert phase == widget._pulse
        canvas.on_ui_activated()
        check(True)
        canvas.hide()
        check(False)
        canvas.show()
        check(True)
        execution.finish(node.id, 45)
        check(False)
        assert not execution._t0
        execution.start(node.id)
        check(True)
        assert widget._spinner is spinner and widget._pulse_timer is pulse
        graph.remove_node(node.id)
        check(False)
        assert not execution._active and not execution._t0
        assert node.status == "idle" and len(canvas._spatial_index) == 0
        assert graph.undo()
        restored = canvas.node_widget(node.id)
        assert restored._pulse_timer is restored._spinner is None
        ready = BlueprintNode("test", "已有运行状态")
        ready.set_status("running")
        graph.add_node(ready)
        assert canvas.node_widget(ready.id)._pulse_timer.isActive()
    finally:
        canvas.close()
        canvas.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("页面宿主发送退出和进入激活通知")
def _():
    window = MainWindow()
    window.resize(1280, 800)
    window.show()
    window.navigate("tokens")
    window.navigate("button")
    window.navigate("tokens")
    first = window._page_cache["tokens"]
    second = window._page_cache["button"]
    events = []
    first.on_ui_deactivated = lambda: events.append("tokens off")
    second.on_ui_activated = lambda: events.append("button on")
    window.navigate("button")
    assert events == ["tokens off", "button on"], events
    window.close()
    window.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)


@case("销毁窗口后主题通知不访问已删除控件")
def _():
    for key in ("tokens", "button", "anim_property"):
        window = MainWindow()
        window.navigate(key)
        window.show()
        app.processEvents()
        window.close()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
    tm = ThemeManager.instance()
    errors = io.StringIO()
    with contextlib.redirect_stderr(errors):
        tm.set_mode("dark")
        app.processEvents()
        tm.set_mode("light")
        app.processEvents()
    details = errors.getvalue()
    assert "already deleted" not in details and "RuntimeError" not in details, details[:2000]


if __name__ == "__main__":
    app.processEvents()
    raise SystemExit(1 if _FAILURES else 0)
