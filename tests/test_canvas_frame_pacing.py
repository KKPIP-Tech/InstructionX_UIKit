# -*- coding: utf-8 -*-
"""可见 Canvas 视口在交换帧后继续调度，不把数据更新频率当呈现频率。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_workspace import dispose, passive

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def check(name):
    def decorate(function):
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


@check("静止蓝图不空转，隐藏暂停并在恢复后显示最新节点")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "静态节点", node_id="a")
    node.pos = QPointF(80, 90)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    try:
        viewport._sync_now()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive(), "静止蓝图不得每帧重复构建场景"
        viewport.update()
        assert viewport._sync_timer.isActive()
        canvas.hide()
        assert not canvas._ui_active and not viewport._sync_timer.isActive()
        node.pos = QPointF(170, 105)
        canvas._update_view()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive()
        before = viewport._scene_key
        canvas.show()
        assert canvas._ui_active and viewport._sync_timer.isActive()
        viewport._sync_now()
        assert viewport._scene_key != before
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive()
    finally:
        dispose(canvas)


@check("数据更新与交换帧合并为每个呈现周期一次同步")
def _():
    graph = BlueprintGraph()
    node = BlueprintNode("perf", "数据节点", node_id="a")
    node.pos = QPointF(80, 90)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    canvas.resize(900, 600)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    try:
        viewport._sync_now()
        viewport._sync_timer.stop()
        viewport.update()
        assert not viewport._sync_timer.isActive(), "数据更新不应越过下一次交换帧额外同步"
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "交换帧必须调度包含最新数据的同步"
        viewport._sync_now()
        viewport.update()
        assert not viewport._sync_timer.isActive()
    finally:
        dispose(canvas)


@check("干净图表不重复同步而更新后下一帧必须同步")
def _():
    chart = ChartWidget()
    passive(chart)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value"},
                      "series": [{"type": "line", "data": [0, 1, 0],
                                  "showSymbol": False}]})
    chart.resize(700, 400)
    chart.show()
    viewport = chart._viewport
    frames = []
    viewport.frameSwapped.connect(lambda: frames.append(1))
    try:
        viewport._sync_now()
        viewport._sync_timer.stop()
        viewport._emit_frames()
        assert not viewport._sync_timer.isActive(), "无变化图表不应重复同步"
        assert len(frames) == 1, "跳过同步不得跳过真实交换帧通知"
        chart.update()
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "update 后必须在下一帧同步"
        viewport._sync_now()
        chart.resize(720, 420)
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "尺寸变化必须在下一帧同步"
        viewport._sync_now()
        assert chart.set_stream_data([1, 0, 1])
        viewport._emit_frames()
        assert viewport._sync_timer.isActive(), "流式数据必须在下一帧同步"
    finally:
        chart.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("同一轮连续写入与同窗提交不重启图表和蓝图已排队的同步")
def _():
    import numpy as np
    from PySide6.QtTest import QTest

    for widget in (ChartWidget(), BlueprintCanvas(BlueprintGraph())):
        passive(widget)
        try:
            line = isinstance(widget, ChartWidget)
            widget.resize(680, 360)
            if line:
                widget.set_option({
                    "animation": False, "xAxis": {"type": "value"},
                    "yAxis": {"type": "value", "min": 0, "max": 100},
                    "series": [{"type": "line", "showSymbol": False,
                                "data": np.arange(20000) % 23}],
                })
            widget.show()
            assert QTest.qWaitForWindowExposed(widget, 3000)
            QTest.qWait(75)
            viewport = widget._viewport
            viewport._sync_now()
            viewport._emit_frames()
            viewport.update()
            timer = viewport._sync_timer
            pending = timer.id()
            assert timer.isActive()
            for index in range(32):
                if line:
                    assert widget.set_stream_data(np.arange(20000) % 23 + index)
                else:
                    viewport.update()
                assert timer.isActive() and timer.id() == pending
                viewport._emit_frames()
                assert timer.isActive() and timer.id() == pending
            # 让排队的任务自行执行，确认保留的同步读到末次数据。
            QTest.qWait(100)
            assert not timer.isActive() and not viewport._sync_dirty
            if line:
                indices, data = widget.series_renderers[0]._gpu_entries
                assert np.array_equal(data, indices % 23 + 31)
            widget.hide()
            assert not timer.isActive()
        finally:
            dispose(widget)


@check("进度条提前合成或同步后又有写入时，当帧使用最新折线且不补画旧版本")
def _():
    import numpy as np
    from unittest.mock import patch
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget

    window = QWidget()
    passive(window)
    layout = QVBoxLayout(window)
    charts = [ChartWidget(window) for _ in range(2)]
    base = np.arange(20000) % 23
    for chart in charts:
        layout.addWidget(chart)
        chart.set_option({
            "animation": False, "xAxis": {"type": "value"},
            "yAxis": {"type": "value", "min": 0, "max": 100},
            "series": [{"type": "line", "showSymbol": False, "data": base}],
        })
    bar = QProgressBar(window)
    layout.addWidget(bar)
    window.resize(840, 600)
    window.show()
    try:
        assert QTest.qWaitForWindowExposed(window, 3000)
        QTest.qWait(100)
        chart, other = charts
        view = chart._viewport
        frames = []
        view.frameSubmitted.connect(lambda: frames.append(1))
        untouched = len(other._viewport.sync_times)

        def check_latest(offset):
            assert frames, "更新请求没有提交"
            model = view._line_views[0]
            indices, data = model._renderer._gpu_entries
            assert np.array_equal(data, indices % 23 + offset)
            assert model._screen_geometry is model._renderer._gpu_geometry
            assert view._canvas_renderer._views[0]._screen_geometry is model._screen_geometry
            assert not view._sync_dirty and not view._sync_timer.isActive()
            assert len(other._viewport.sync_times) == untouched, "同窗静态图不应重新布局"

        for offset in (1, 8, 15, 22):
            count = len(view.sync_times)
            frames.clear()
            for value in range(offset, offset + 4):
                assert chart.set_stream_data(base + value)
            pending = offset % 2 == 0
            if pending:
                view._sync_now()
                assert chart.set_stream_data(base + offset + 4)
            # 限定在该窗口的 UpdateRequest，禁止先跑完定时器再检查。
            bar.setValue(offset * 3)
            QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
            check_latest(offset + 3 + int(pending))
            assert len(view.sync_times) == count + 1 + int(pending)
        count = len(view.sync_times)
        chart.on_ui_deactivated()
        assert chart.set_stream_data(base + 41)
        bar.setValue(90)
        QTest.qWait(60)
        assert len(view.sync_times) == count
        frames.clear()
        chart.on_ui_activated()
        QTest.qWait(100)
        check_latest(41)
        # 不能在 paintEvent 的调用栈内直接销毁或替换视口。
        with patch.object(view, "_prepare_chart_scene", side_effect=NotImplementedError(
                "测试能力不足")), patch.object(view, "_fallback_to_rhi") as fallback:
            assert chart.set_stream_data(base + 45)
            QCoreApplication.sendPostedEvents(window, QEvent.UpdateRequest)
            assert view._sync_dirty and view._sync_timer.isActive()
            assert not view._waiting_for_frame and not fallback.called
            QTest.qWait(60)
            fallback.assert_called_once()
        frames.clear()
        view.update()
        QTest.qWait(100)
        check_latest(45)
    finally:
        dispose(window)


@check("父图开始显示及换肤后恢复的第一帧都有场景，补图不唤醒停用的页面")
def _():
    from unittest.mock import patch
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    window = QWidget()
    passive(window)
    chart = ChartWidget(window)
    QVBoxLayout(window).addWidget(chart)
    chart.set_option({
        "animation": False, "xAxis": {"type": "value"},
        "yAxis": {"type": "value"},
        "series": [{"type": "line", "showSymbol": False, "data": [0, 3, 2]}],
    })
    window.resize(650, 320)
    view = chart._viewport
    draw = type(view).paint
    frames = []
    manager = ThemeManager.instance()
    old_mode = manager.mode

    def observe(viewport, painter):
        if viewport is view:
            frames.append((viewport._static_scene is not None, bool(viewport._line_views),
                           viewport._prepared_size == chart.size(),
                           viewport._prepared_version == chart._opt_version))
        draw(viewport, painter)

    try:
        with patch.object(type(view), "paint", observe):
            window.show()
            assert QTest.qWaitForWindowExposed(window, 3000)
            QTest.qWait(60)
            assert frames and all(all(row) for row in frames), frames
            chart.on_ui_deactivated()
            previous = view._static_scene
            frames.clear()
            manager.toggle()
            view.repaint()
            QTest.qWait(60)
            assert frames and all(all(row) for row in frames), frames
            assert view._static_scene is not previous
            assert not chart._ui_active and not view._sync_timer.isActive()
            count = len(view.sync_times)
            assert chart.set_stream_data([1, 4, 0])
            view.repaint()
            QTest.qWait(40)
            assert len(view.sync_times) == count
            chart.on_ui_activated()
            QTest.qWait(80)
            assert len(view.sync_times) > count
            assert all(all(row) for row in frames)
    finally:
        dispose(window)
        manager.set_mode(old_mode)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
