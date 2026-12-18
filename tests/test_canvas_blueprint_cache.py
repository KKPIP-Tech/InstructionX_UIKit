# -*- coding: utf-8 -*-
"""Blueprint 流动动画不得重建静态网格和节点场景。"""

import os
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager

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


@check("流动边独立更新，网格和节点场景复用")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("perf", "甲", node_id="a")
    first.add_output("out")
    first.pos = QPointF(80, 100)
    second = BlueprintNode("perf", "乙", node_id="b")
    second.add_input("in")
    second.pos = QPointF(400, 200)
    graph.add_node(first)
    graph.add_node(second)
    graph.add_edge("a", "out", "b", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    canvas.show()
    viewport = CanvasBlueprintViewport(canvas, parent=canvas)
    old = canvas._viewport
    canvas._viewport = viewport
    for widget in canvas._node_widgets.values():
        widget.setParent(viewport)
    old.close()
    old.deleteLater()
    viewport.show()
    try:
        viewport._sync_now()
        edge = next(iter(canvas._edge_widgets.values()))
        edge.set_flowing(True)
        viewport._sync_now()
        static = viewport._static_scene
        nodes = viewport._component_scene
        flowing = viewport._line_views[0]
        edge.advance_dash()
        viewport._sync_now()
        assert viewport._static_scene is static
        assert viewport._component_scene is nodes
        assert viewport._line_views[0] is not flowing
    finally:
        viewport.close()
        canvas.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("相同流动相位复用路径且几何变化立即失效")
def _():
    from InstructionX_UIKit.blueprint import canvas_scene
    graph = BlueprintGraph()
    first = BlueprintNode("perf", "甲", node_id="a")
    first.add_output("out")
    first.pos = QPointF(80, 100)
    second = BlueprintNode("perf", "乙", node_id="b")
    second.add_input("in")
    second.pos = QPointF(400, 200)
    graph.add_node(first)
    graph.add_node(second)
    graph.add_edge("a", "out", "b", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    canvas.show()
    app.processEvents()
    edge = next(iter(canvas._edge_widgets.values()))
    edge.set_flowing(True)
    original = canvas_scene.dashed_paths
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    canvas_scene.dashed_paths = counted
    try:
        edge._dash_offset = -1.6
        first_scene = canvas_scene.build_blueprint_flow(canvas)
        edge._dash_offset = -7.6
        second_scene = canvas_scene.build_blueprint_flow(canvas)
        assert len(calls) == 1, f"相同相位重复构建: {len(calls)} 次"
        assert len(first_scene.commands) == len(second_scene.commands)
        for left, right in zip(first_scene.commands, second_scene.commands):
            assert left[0] == right[0]
            if left[0] != "stroke_pen":
                continue
            assert left[1].commandsSize() == right[1].commandsSize()
            for index in range(left[1].commandsSize()):
                delta = left[1].positionAt(index) - right[1].positionAt(index)
                assert delta.manhattanLength() < 1e-6
        edge._dash_offset = 0.0
        canvas_scene.build_blueprint_flow(canvas)
        assert len(calls) == 2
        for _index in range(15):
            edge.advance_dash()
        canvas_scene.build_blueprint_flow(canvas)
        assert len(calls) == 2, "完整周期后的 6.0 必须归一化为 0.0"
        first.pos = QPointF(120, 140)
        app.processEvents()
        canvas_scene.build_blueprint_flow(canvas)
        assert len(calls) == 3, "节点移动后必须重建新几何"
    finally:
        canvas_scene.dashed_paths = original
        canvas.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("场景缓存键使用图修订号而不重复序列化整图")
def _():
    from InstructionX_UIKit.blueprint import canvas_scene

    graph = BlueprintGraph()
    node = BlueprintNode("perf", "节点", node_id="node")
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    canvas.resize(600, 400)
    canvas.show()
    app.processEvents()
    try:
        first_revision = graph.revision
        original = graph.to_dict

        def fail_to_dict():
            raise AssertionError("场景缓存键不应序列化整张图")

        graph.to_dict = fail_to_dict
        first_key = canvas_scene.blueprint_scene_key(canvas)
        assert first_key[0] == first_revision
        graph.add_node(BlueprintNode("perf", "新增", node_id="new"))
        second_key = canvas_scene.blueprint_scene_key(canvas)
        assert second_key[0] == graph.revision
        assert second_key[0] != first_key[0]
        graph.to_dict = original
    finally:
        canvas.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("连线空间索引随边和节点几何维护")
def _():
    graph = BlueprintGraph()
    first = BlueprintNode("perf", "甲", node_id="a")
    first.add_output("out")
    second = BlueprintNode("perf", "乙", node_id="b")
    second.add_input("in")
    graph.add_node(first)
    graph.add_node(second)
    edge = graph.add_edge("a", "out", "b", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(600, 400)
    canvas.show()
    app.processEvents()
    try:
        assert len(canvas._edge_spatial_index) == 1
        widget = canvas.edge_widget(edge.id)
        assert widget is not None
        assert canvas._edge_spatial_index.rect(edge.id) == widget.bounding_rect()
        first.pos = QPointF(220, 160)
        first.changed.emit()
        app.processEvents()
        assert canvas._edge_spatial_index.rect(edge.id) == widget.bounding_rect()
        assert graph.remove_edge(edge.id)
        assert len(canvas._edge_spatial_index) == 0
    finally:
        canvas.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("同一样式连线合并为连续 Canvas 路径")
def _():
    from InstructionX_UIKit.blueprint import canvas_scene

    graph = BlueprintGraph()
    source = BlueprintNode("perf", "源", node_id="source")
    source.add_output("out")
    target_a = BlueprintNode("perf", "甲", node_id="target-a")
    target_a.add_input("in")
    target_b = BlueprintNode("perf", "乙", node_id="target-b")
    target_b.add_input("in")
    for node in (source, target_a, target_b):
        graph.add_node(node)
    graph.add_edge("source", "out", "target-a", "in")
    graph.add_edge("source", "out", "target-b", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(800, 500)
    canvas.show()
    app.processEvents()
    try:
        static, _component, _overlay, _key = canvas_scene.build_blueprint_scenes(canvas)
        strokes = [command for command in static.commands
                   if command[0] == "stroke_pen"]
        assert len(strokes) == 1
        assert strokes[0][1].commandsSize() == 4
    finally:
        canvas.close()
        deadline = time.perf_counter() + 0.1
        while time.perf_counter() < deadline:
            app.processEvents()
            time.sleep(0.005)


@check("静止画布停止同步，自定义节点状态、流程动画和重新显示可唤醒")
def _():
    from PySide6.QtWidgets import QLabel
    from InstructionX_UIKit.blueprint import register_node_type

    def build_body(node, container):
        container.layout().addWidget(QLabel("自定义节点", container))

    register_node_type("canvas_idle_body", "节点体", "测试", body_builder=build_body)
    graph = BlueprintGraph()
    first = BlueprintNode("canvas_idle_body", "甲", node_id="a")
    second = BlueprintNode("perf", "乙", node_id="b")
    first.add_output("out")
    second.add_input("in")
    second.pos = QPointF(330, 10)
    graph.add_node(first)
    graph.add_node(second)
    graph.add_edge("a", "out", "b", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(680, 430)
    canvas.show()
    viewport = canvas._viewport
    try:
        QTest.qWait(250)
        assert viewport._component_scene is not None
        assert not canvas.node_widget("a").uses_proxy()
        viewport.sync_times.clear()
        QTest.qWait(160)
        assert not viewport.sync_times, viewport.sync_times
        assert not viewport._sync_timer.isActive()
        first.set_status("running")
        QTest.qWait(230)
        assert len(viewport.sync_times) >= 2, viewport.sync_times
        first.set_status("done")
        first.set_elapsed_ms(17)
        QTest.qWait(120)
        assert any(c[0] == "text" and c[1] == "17 ms"
                   for c in viewport._component_scene.commands)
        edge = next(iter(canvas._edge_widgets.values()))
        edge.set_flowing(True)
        canvas._ensure_flow_timer()
        QTest.qWait(100)
        previous = viewport._flow_key
        QTest.qWait(150)
        assert previous and previous != viewport._flow_key
        canvas.hide()
        edge.set_flowing(False)
        first.set_title("恢复显示")
        assert not canvas._flow_timer.isActive()
        canvas.show()
        QTest.qWait(200)
        assert not viewport._flow_key
        assert any(c[0] == "text" and c[1] == "恢复显示"
                   for c in viewport._component_scene.commands)
    finally:
        canvas.close()
        QTest.qWait(65)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
