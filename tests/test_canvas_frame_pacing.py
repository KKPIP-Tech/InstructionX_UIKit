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


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
