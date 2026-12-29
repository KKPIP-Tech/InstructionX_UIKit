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

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene
from tests.perf.qt_workspace import dispose, passive, send_mouse

_FAILURES = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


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


def passive_canvas(graph):
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    if app.platformName() == "xcb":
        # 部分 X11 窗口管理器仍会激活无焦点窗口。在平移中被并行脚本夺走
        # 激活状态会合法地中断手势。测试窗口独立映射，失焦分支定向发送。
        canvas.setWindowFlag(Qt.X11BypassWindowManagerHint)
    return canvas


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
    canvas = passive_canvas(graph)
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


@check("同帧几何与流动层共用活动边快照，不扫描全部边且原地修改不污染旧键")
def _():
    from InstructionX_UIKit.blueprint.canvas_scene import (
        blueprint_flow_key, blueprint_scene_key, build_blueprint_scenes,
    )
    from InstructionX_UIKit.blueprint.edge_widget import TempWire

    class EdgeMap(dict):
        scans = 0

        def items(self):
            self.scans += 1
            return super().items()

    graph = BlueprintGraph()
    for index in range(132):
        node = BlueprintNode("perf", str(index), node_id=str(index))
        node.pos = QPointF(index * 220, 50)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
        if index:
            graph.add_edge(str(index - 1), "out", str(index), "in")
    canvas = passive_canvas(graph)
    try:
        canvas._edge_widgets = EdgeMap(canvas._edge_widgets)
        moving, selected, hovered = list(canvas._edge_widgets.values())[:3]
        moving.set_flowing(True)
        selected.selected = hovered.hovered = True
        canvas._drag = (QPointF(), {"0": QPointF(graph.node("0").pos)})
        canvas._drag_moved = True
        canvas._wire = TempWire(QPointF(), parent=canvas)
        scene = blueprint_scene_key(canvas)
        assert len(scene.active_edges) == 3
        build_blueprint_scenes(canvas, scene)
        flow = blueprint_flow_key(canvas, scene)
        assert canvas._edge_widgets.scans == 0
        assert flow == blueprint_flow_key(canvas)
        assert len(flow[-1]) == 1 and flow[-1][0][0] == moving.edge.id
        canvas._wire.end.setX(80)
        changed = blueprint_scene_key(canvas)
        assert changed != scene
        graph.node("0").pos.setX(31)
        assert changed != blueprint_scene_key(canvas)
        assert blueprint_flow_key(canvas) != flow
    finally:
        canvas._wire = None
        canvas._cancel_drag()
        canvas.close()


@check("流动虚线保留逐段端点与圆头，相位有界复用且几何变化立即失效")
def _():
    from PySide6.QtCanvasPainter import QCanvasPainter
    from PySide6.QtGui import QColor
    from InstructionX_UIKit.blueprint import canvas_scene
    from InstructionX_UIKit.theme import T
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
    canvas = passive_canvas(graph)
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
            assert left[1] is right[1]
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
        for step in range(16):
            edge._dash_offset = -step * 1.6
            scene = canvas_scene.build_blueprint_flow(canvas)
            strokes = [row for row in scene.commands if row[0] == "stroke_pen"]
            assert len(strokes) == 1
            _, path, color, width, cap, join = strokes[0]
            assert color == QColor(T("color.primary")) and width == 2.4
            assert cap == QCanvasPainter.LineCap.Round and join == QCanvasPainter.LineJoin.Miter
            phase = round(edge._dash_offset % 6.0, 9) % 6.0
            separate = original(edge.path(), (3.0, 3.0), phase)
            assert len(separate) > 1
            index = 0
            for dash in separate:
                for j in range(dash.commandsSize()):
                    assert (path.positionAt(index) - dash.positionAt(j)).manhattanLength() < 1e-6
                    index += 1
            assert index == path.commandsSize()
        for step in range(40):
            edge._dash_offset = step / 10
            canvas_scene.build_blueprint_flow(canvas)
            phases = canvas_scene._DASH_CACHE[edge][2]
            assert 0 < len(phases) <= canvas_scene._DASH_CACHE_MAX_PHASES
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
    canvas = passive_canvas(graph)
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
    canvas = passive_canvas(graph)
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
    canvas = passive_canvas(graph)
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
    canvas = passive_canvas(graph)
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
        timer = canvas._flow_timer
        assert timer.isActive() and timer.interval() == 50
        assert timer.timerType() == Qt.TimerType.PreciseTimer
        QTest.qWait(100)
        previous = viewport._flow_key
        QTest.qWait(150)
        assert previous and previous != viewport._flow_key
        canvas.on_ui_deactivated()
        frozen = edge._dash_offset
        QTest.qWait(120)
        assert not timer.isActive() and edge._dash_offset == frozen
        canvas.on_ui_activated()
        QTest.qWait(150)
        assert timer.isActive() and edge._dash_offset < frozen
        assert timer.timerType() == Qt.TimerType.PreciseTimer and timer.interval() == 50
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


@check("移动逐帧刷新坐标与关联曲线，节点内容按布局、主题和状态失效")
def _():
    graph = BlueprintGraph()
    for index in range(3):
        node = BlueprintNode("probe", f"节点 {index}", node_id=str(index))
        node.pos = QPointF(30 + index * 250, 85)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
    first_edge = graph.add_edge("0", "out", "1", "in")
    last_edge = graph.add_edge("1", "out", "2", "in")
    canvas = passive_canvas(graph)
    canvas.resize(880, 480)
    canvas.show()
    viewport = canvas._viewport
    try:
        from PySide6.QtCore import Qt
        target = canvas.node_widget("0")
        other = canvas.node_widget("1")
        canvas._node_press(target, QPointF(60, 98), Qt.NoModifier)
        viewport._sync_now()
        local, reference = target._canvas_local, other._canvas_local
        old_path = canvas.edge_widget(first_edge.id)._canvas_path
        unchanged = canvas.edge_widget(last_edge.id)._canvas_path
        for step in range(1, 31):
            canvas._drag_to(QPointF(60 + step * 2, 98 + step))
            viewport._sync_now()
            assert target._canvas_local is local and other._canvas_local is reference
            assert any(c[0] == "translate" and c[1] == QPointF(30 + step * 2, 85 + step)
                       for c in viewport._component_scene.commands)
            changed = canvas.edge_widget(first_edge.id)._canvas_path
            assert changed is not old_path
            assert changed[0] is canvas.edge_widget(first_edge.id).path()
            assert canvas.edge_widget(last_edge.id)._canvas_path is unchanged
            old_path = changed
        canvas._end_drag()
        target.node.set_title("更新标题")
        target.node.set_properties({"内容": "新值"})
        viewport._sync_now()
        assert target._canvas_local is not local and other._canvas_local is reference
        texts = [c[1] for c in target._canvas_local[1] if c[0] == "text"]
        assert "更新标题" in texts and "内容: 新值" in texts
        local = target._canvas_local
        target.node.set_status("done")
        target.node.set_elapsed_ms(27)
        viewport._sync_now()
        assert target._canvas_local is not local
        assert any(c[0] == "text" and c[1] == "27 ms" for c in target._canvas_local[1])
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert other._canvas_local is not reference
        assert other._canvas_local[1][0][2] != reference[1][0][2]
    finally:
        ThemeManager.instance().set_mode("light")
        canvas.close()
        QTest.qWait(65)


@check("大图平移只保留一片连线路径，越界、改接、位置、状态与主题变化失效")
def _():
    import numpy as np
    from PySide6.QtCanvasPainter import QCanvasPainterWidget
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from InstructionX_UIKit.blueprint import canvas_scene

    graph = BlueprintGraph()
    for i in range(180):
        node = BlueprintNode("perf", f"节点 {i}", node_id=str(i))
        node.pos = QPointF(205 * (i % 15), 112 * (i // 15))
        node.add_input("in", "输入")
        node.add_output("out", "输出")
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "in")
    canvas = passive_canvas(graph)
    canvas.resize(817, 532)
    canvas.show()
    canvas.set_zoom(0.65)
    canvas.center_on("82")
    viewport = canvas._viewport

    def sync():
        viewport._sync_now()
        cache = canvas._canvas_view_edges
        assert cache[1].contains(canvas._visible_scene_rect())
        assert len(cache[2]) <= len(canvas._edge_widgets)
        visible = canvas._edge_spatial_index.query(cache[1])
        assert list(cache[3]) == [eid for eid in visible if not canvas.edge_widget(eid).flowing]
        return cache

    def pixels():
        frame = QCanvasPainterWidget.grabFramebuffer(viewport)
        image = frame.convertToFormat(QImage.Format_RGBA8888)
        assert not image.isNull()
        return np.frombuffer(image.constBits(), np.uint8).reshape(
            image.height(), image.width(), 4).copy()

    def direct(owner, rect, _scene):
        paths = []
        canvas_scene._edge_paths(paths, owner, owner._edge_spatial_index.query(rect), False)
        return paths

    def compare():
        cached = pixels()
        saved = canvas_scene._view_edge_paths
        try:
            canvas_scene._view_edge_paths = direct
            viewport._scene_key = None
            viewport._sync_now()
            reference = pixels()
        finally:
            canvas_scene._view_edge_paths = saved
        err = np.abs(cached.astype(np.int16) - reference.astype(np.int16)).max(axis=2)
        assert cached[:, :, :3].std() > 8 and err.mean() < 0.5 and (err > 30).mean() < 0.001

    try:
        QTest.qWait(240)
        first = sync()
        canvas._offset += QPointF(38.5, -12.25)
        canvas._view_changed(gesture=True)
        assert sync() is first
        compare()
        canvas._offset += QPointF(219, 58)
        canvas._view_changed(gesture=True)
        previous = sync()
        assert previous is not first
        shared = first[3].keys() & previous[3].keys()
        assert shared and all(previous[3][eid] is first[3][eid] for eid in shared)
        assert first[3].keys() - previous[3].keys() and previous[3].keys() - first[3].keys()
        canvas._settle_view_gesture()
        compare()
        edge = canvas.edge_widget(graph.edges()[79].id)
        for change in (lambda: setattr(edge, "hovered", True),
                       lambda: setattr(edge, "selected", True),
                       lambda: graph.node("79").pos.setX(635),
                       lambda: graph.reconnect_edge(edge.edge.id, from_node="76"),
                       lambda: ThemeManager.instance().set_mode("dark")):
            change()
            current = sync()
            assert current is not previous
            shared = previous[3].keys() & current[3].keys()
            assert shared and all(current[3][eid] is not previous[3][eid] for eid in shared)
            previous = current
        assert edge.edge.from_node == "76"
        compare()
        edge.set_flowing(True)
        assert sync() is not previous
        assert viewport._line_views
        graph.clear()
        viewport._sync_now()
        assert canvas._canvas_view_edges is None
    finally:
        ThemeManager.instance().set_mode("light")
        canvas.close()
        QTest.qWait(80)


@check("多选拖动只重建关联路径，离开视口、回到视口与选中时保持绘制顺序")
def _():
    from PySide6.QtCore import Qt
    from InstructionX_UIKit.blueprint import canvas_scene

    graph = BlueprintGraph()
    for i in range(151):
        node = BlueprintNode("perf", str(i), node_id=str(i))
        node.add_input("in")
        node.add_output("out")
        node.pos = QPointF(40 + i % 14 * 182, 12 + i // 14 * 100)
        graph.add_node(node)
    for i in range(150):
        graph.add_edge(str(i), "out", str(i + 1), "in")
    canvas = passive_canvas(graph)
    canvas.resize(860, 560)
    canvas.set_zoom(0.4)
    canvas.center_on("74")

    def verify():
        def styles(commands):
            return [(cmd[2].rgba(), cmd[3]) for cmd in commands if cmd[0] == "stroke_pen"
                    for _ in range(cmd[1].commandsSize() // 2)]
        cached = []
        direct = []
        canvas_scene._edges(cached, canvas, False)
        visible = canvas._edge_spatial_index.query(canvas._visible_scene_rect())
        canvas_scene._edge_paths(direct, canvas, visible, False)
        assert styles(cached) == styles(direct)
        assert len(styles(cached)) > 0

    try:
        canvas.select_nodes(["72", "73", "74"])
        canvas._node_press(canvas.node_widget("72"), QPointF(10, 40), Qt.NoModifier)
        for i in (12, 35, 81, 850, 1200, -1500, 8):
            canvas._drag_to(QPointF(10 + i, 40 + i))
            verify()
            if i == 12:
                reference = canvas._canvas_drag_edges
                assert reference
            assert reference is canvas._canvas_drag_edges
        edge = canvas.edge_widget(graph.edges()[70].id)
        edge.set_flowing(True)
        verify()
        assert reference is not canvas._canvas_drag_edges
        edge.set_flowing(False)
        edge.selected = True
        verify()
        edge.hovered, edge.selected = True, False
        verify()
        canvas._end_drag()
        verify()
        assert canvas._canvas_drag_edges is None
    finally:
        canvas.close()


@check("大图静止节点层保留原始密度，尺寸变化完整回退，松手和取消释放资源")
def _():
    import numpy as np
    from PySide6.QtCanvasPainter import QCanvasPainterWidget
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from InstructionX_UIKit.charts.canvas_static import CanvasStaticScene
    from InstructionX_UIKit.blueprint.canvas_scene import blueprint_scene_key

    graph = BlueprintGraph()
    for i in range(80):
        node = BlueprintNode("perf", f"节点 {i}", node_id=str(i))
        node.pos = QPointF(12 + i % 10 * 205, 16 + i // 10 * 149)
        node.add_input("in", "输入")
        node.add_output("out", "输出")
        graph.add_node(node)
    for i in range(79):
        graph.add_edge(str(i), "out", str(i + 1), "in")
    canvas = passive_canvas(graph)
    canvas.resize(853, 513)
    canvas.show()
    canvas.fit_view()
    viewport = canvas._viewport
    target = canvas.node_widget("35")

    def wait_for_draw(description):
        # 到达新坐标的场景也必须被 Canvas 真正绘制，避免把上一帧当成手势结果。
        expected = blueprint_scene_key(canvas)

        def drawn():
            scene = viewport._component_scene
            return (scene is not None and scene.key == expected
                    and viewport._canvas_renderer._component_scene is scene
                    and not viewport._sync_dirty)

        try:
            wait_for_scene(drawn, description)
        except AssertionError as exc:
            actual = getattr(viewport._component_scene, "key", None)
            raise AssertionError((
                description, expected.view, getattr(actual, "view", None),
                expected.panning, getattr(actual, "panning", None),
                canvas._panning, canvas._gesture_deferred, canvas._ui_active,
                viewport._sync_dirty, viewport._waiting_for_frame,
            )) from exc

    def pixels():
        image = QCanvasPainterWidget.grabFramebuffer(viewport)
        image = image.convertToFormat(QImage.Format_RGBA8888)
        assert not image.isNull()
        return np.frombuffer(image.constBits(), np.uint8).reshape(
            image.height(), image.width(), 4).copy()

    def compare():
        scene = viewport._component_scene
        cached = pixels()
        assert cached[:, :, :3].std() > 8.0
        # 使用相同画笔直接重放全部命令，核验静止节点、文字与前景的实际像素。
        def draw_direct(painter):
            if not scene.key.panning:
                scene.background.draw(painter)
            CanvasStaticScene.draw(scene, painter)
        scene.draw = draw_direct
        try:
            direct = pixels()
        finally:
            del scene.draw
        compare_pixels(cached, direct)
        return cached

    def compare_pixels(cached, direct):
        delta = np.abs(cached.astype(np.int16) - direct.astype(np.int16))
        error = delta[:, :, :3].max(axis=2)
        assert error.mean() < 2.5 and (error > 60).mean() < 0.01, (
            error.mean(), (error > 60).mean())

    try:
        assert QTest.qWaitForWindowExposed(canvas, 3000)
        # fit_view 自带缩放防抖，在它结束前平移仍走缩放期间的直接绘制路径。
        wait_for_scene(lambda: not canvas._zooming and not canvas._zoom_settle.isActive(),
                       "适应视图缩放结束")
        wait_for_draw("大图初始场景")
        from PySide6.QtCore import QPoint
        # 取实际目标尺寸，奇数逻辑宽高时它与报告的 DPR 可能略有差别。
        size = viewport.renderTarget().pixelSize()
        ux = viewport.width() / size.width()
        uy = viewport.height() / size.height()
        origin = QPointF(canvas._offset)
        # 程序化缩放的计时器在平移中途到期，不得提前结束仍在按住的手势。
        from PySide6.QtGui import QMouseEvent

        for button in (Qt.MiddleButton, Qt.RightButton):
            canvas.fit_view()
            start = QPointF(40, 35)
            move = start + QPointF(14 * ux, 9 * uy)
            end = move + QPointF(3 * ux, 2 * uy)

            def send_pan(kind, point):
                event = QMouseEvent(
                    kind, point, canvas.mapToGlobal(point),
                    Qt.NoButton if kind == QEvent.MouseMove else button,
                    Qt.NoButton if kind == QEvent.MouseButtonRelease else button,
                    Qt.NoModifier,
                )
                QApplication.sendEvent(canvas, event)

            send_pan(QEvent.MouseButtonPress, start)
            send_pan(QEvent.MouseMove, move)
            assert canvas._zooming and canvas._gesture_deferred
            assert (canvas._panning if button == Qt.MiddleButton else canvas._rpan)
            wait_for_scene(lambda: not canvas._zooming, "平移中缩放计时器到期")
            wait_for_draw("缩放结束后保留平移")
            assert canvas._gesture_deferred and viewport._component_scene.key.panning, (
                button, canvas._panning, canvas._rpan, canvas._ui_active, canvas._offset)
            assert canvas._offset == origin + (move - start)
            assert viewport._component_scene.image is not None
            held = compare()
            send_pan(QEvent.MouseButtonRelease, end)
            wait_for_draw("在最终释放点结束平移")
            assert canvas._offset == origin + (end - start)
            assert not (canvas._panning or canvas._rpan or canvas._gesture_deferred)
            assert canvas._canvas_pan_nodes is None

            # 同样的缩放、按住与移动顺序，此时明确令窗口失焦。
            # 计时器必须停止，位置保留在最后的移动点，迟到的松手不能再次落位。
            canvas.fit_view()
            send_pan(QEvent.MouseButtonPress, start)
            send_pan(QEvent.MouseMove, move)
            assert canvas._zooming and canvas._gesture_deferred
            assert canvas._offset == origin + (move - start)
            QApplication.sendEvent(canvas, QEvent(QEvent.WindowDeactivate))
            assert not (canvas._zooming or canvas._zoom_settle.isActive())
            assert not (canvas._panning or canvas._rpan or canvas._gesture_deferred)
            assert canvas._rpress is None and canvas._canvas_pan_nodes is None
            send_pan(QEvent.MouseButtonRelease, end)
            wait_for_draw("失焦后不重放未提交的释放点")
            assert canvas._offset == origin + (move - start)
            assert not viewport._component_scene.key.panning
            assert viewport._drag_canvas is viewport._drag_image is viewport._drag_source is None
            compare_pixels(held, pixels())
        canvas._offset = QPointF(origin)
        canvas._update_view()
        wait_for_draw("交叠手势后恢复原视图")
        for canceled in (True, False):
            start = QPointF(40, 35)
            canvas._start_pan(start, Qt.MiddleButton)

            def pan(x, y):
                canvas._offset = origin + QPointF(x * ux, y * uy)
                canvas._view_changed(gesture=True)
                wait_for_draw(f"平移到 {x}, {y}")
                assert viewport._component_scene.key.panning
                compare()

            pan(0, 0)
            first = viewport._drag_source
            layer = viewport._drag_canvas
            assert first and layer and viewport._component_scene.image is not None
            extent = layer.texture().pixelSize()
            assert extent.width() > size.width() and extent.height() > size.height()
            assert extent.width() * extent.height() <= 4096 * 2304
            pan(21, -8)
            assert viewport._drag_source is first and viewport._drag_canvas is layer
            assert viewport._component_scene.image is not None
            pan(32.5, -4)
            assert viewport._component_scene.image is None
            pan(23, -6)
            assert viewport._drag_source is first and viewport._component_scene.image is not None
            graph.node("0").set_title(f"平移测试 {int(canceled)}")
            pan(24, -5)
            changed = viewport._drag_source
            assert changed is not first and viewport._drag_canvas is layer
            pan(190, -20)
            assert viewport._drag_source is not changed and viewport._drag_canvas is layer
            if canceled:
                QTest.keyClick(canvas, Qt.Key_Escape)
            else:
                canvas._finish_pan(start)
            wait_for_draw("平移结束")
            assert not canvas._panning and not viewport._component_scene.key.panning
            assert canvas._canvas_pan_nodes is None
            assert viewport._drag_canvas is viewport._drag_image is viewport._drag_source is None
            canvas._offset = QPointF(origin)
            canvas._update_view()
            wait_for_draw("恢复平移起点")
        for canceled in (True, False):
            start = QPoint(8, 8)
            send_mouse(viewport, QEvent.MouseButtonPress, viewport.mapToGlobal(start))
            send_mouse(viewport, QEvent.MouseMove, viewport.mapToGlobal(QPoint(280, 174)))
            wait_for_draw("框选开始")
            first = viewport._drag_source
            layer = viewport._drag_canvas
            assert first and layer and canvas._band is not None
            assert not viewport._component_scene.commands
            compare()
            commands = viewport._static_scene.commands
            previous_overlay = viewport._overlay_scene
            send_mouse(viewport, QEvent.MouseMove, viewport.mapToGlobal(QPoint(384, 276)))
            wait_for_draw("仅更新框选末端")
            assert viewport._static_scene.commands is commands
            assert viewport._overlay_scene is not previous_overlay
            assert viewport._drag_source is first and viewport._drag_canvas is layer
            assert viewport._component_scene.key.band == repr(canvas._band)
            compare()
            graph.node("0").set_title(f"框选测试 {int(canceled)}")
            wait_for_draw("框选中改变节点标题")
            assert viewport._drag_source is not first
            compare()
            if canceled:
                QTest.keyClick(canvas, Qt.Key_Escape)
            send_mouse(viewport, QEvent.MouseButtonRelease, viewport.mapToGlobal(QPoint(460, 277)))
            wait_for_draw("框选取消" if canceled else "框选释放")
            assert canvas._band is None and viewport._overlay_scene is None
            assert viewport._drag_canvas is viewport._drag_image is viewport._drag_source is None
            assert bool(canvas.selected_nodes()) != canceled
            canvas.clear_selection()
        for i in range(6):
            press = canvas.scene_to_view(target.node.pos) + QPointF(8, 4)
            canvas._node_press(target, press, Qt.NoModifier)
            canvas._drag_to(press + QPointF(9, 2))
            wait_for_draw(f"第 {i} 轮开始拖动")
            layer = viewport._drag_canvas
            first = viewport._drag_source
            assert layer is not None and first is not None, (
                i, canvas._drag is not None, canvas._drag_moved, viewport._sync_dirty,
                viewport._waiting_for_frame, type(viewport._component_scene).__name__)
            assert layer.texture().pixelSize() == viewport.renderTarget().pixelSize()
            assert sum(c[0] == "translate" for c in first.commands) == 79
            assert sum(c[0] == "translate" for c in viewport._component_scene.commands) == 1
            canvas._drag_to(press + QPointF(13, 5))
            wait_for_draw(f"第 {i} 轮继续拖动")
            assert viewport._drag_canvas is layer and viewport._drag_source is first
            compare()
            graph.node("0").set_title(f"修改 {i}")
            wait_for_draw(f"第 {i} 轮静止节点变化")
            assert viewport._drag_source is not first
            assert any(c[0] == "text" and c[1] == f"修改 {i}"
                       for c in viewport._drag_source.commands)
            compare()
            frames = []

            def on_frame():
                scene = viewport._canvas_renderer._component_scene
                frames.append((getattr(scene, "image", None) is not None,
                               [c[1] for c in scene.commands if c[0] == "translate"]))

            connection = viewport.frameSubmitted.connect(on_frame)
            if i in (0, 2):
                canvas.resize(854 + i, 514 + i)
                wait_for_draw(f"第 {i} 轮拖动中调整尺寸")
                assert viewport._drag_canvas is None
                assert viewport._direct_drag is canvas._drag
                compare()
                canvas._cancel_drag()
            elif i == 4:
                # 末次移动已提交，松手没有移动，也必须释放纹理。
                canvas._end_drag(press + QPointF(13, 5))
            else:
                canvas._end_drag(press + QPointF(15, 5))
                if i == 3:
                    assert graph.undo()
                elif i == 5:
                    graph.node("1").set_title("落点提交前变化")
            final = canvas.scene_to_view(target.node.pos)

            def submitted():
                # 其他部件也能触发提交，最终场景还需经过 prePaint 才会释放纹理。
                return (frames and not frames[-1][0] and final in frames[-1][1]
                        and viewport._canvas_renderer._component_scene is viewport._component_scene
                        and not viewport._settling and not viewport._sync_dirty
                        and not viewport._sync_timer.isActive()
                        and viewport._drag_canvas is None and viewport._direct_drag is None)

            try:
                wait_for_scene(submitted, f"第 {i} 轮提交最终坐标并释放拖动缓存")
            except AssertionError as exc:
                raise AssertionError((
                    i, final, len(frames), frames[-1][0] if frames else None,
                    viewport._sync_dirty, viewport._waiting_for_frame,
                    viewport._drag_canvas is not None, viewport._direct_drag is not None,
                )) from exc
            finally:
                viewport.disconnect(connection)
            assert frames and not frames[-1][0] and final in frames[-1][1], frames
            if i in (1, 3):
                assert (True, [final]) in frames, "松手新位置或即时撤销应与静止节点层合成"
            elif i == 5:
                assert not any(cached for cached, _ in frames)
                assert any(c[0] == "text" and c[1] == "落点提交前变化"
                           for c in viewport._component_scene.commands)
            assert not viewport._settling and not viewport._sync_dirty
            assert not viewport._sync_timer.isActive()
            assert canvas._canvas_drag_background is None
            assert viewport._drag_canvas is viewport._drag_image is viewport._drag_source is None
            assert viewport._direct_drag is None
            ThemeManager.instance().set_mode("dark" if i % 2 == 0 else "light")
            wait_for_draw(f"第 {i} 轮切换主题")
    finally:
        ThemeManager.instance().set_mode("light")
        dispose(canvas)


@check("拖动选区只在提交落点后通知，连续手势、切页与删除不重放过期 ID")
def _():
    from PySide6.QtCore import Qt

    graph = BlueprintGraph()
    for i, key in enumerate("abc"):
        node = BlueprintNode("perf", key, node_id=key)
        node.pos = QPointF(30 + i * 250, 95)
        graph.add_node(node)
    canvas = passive_canvas(graph)
    canvas.resize(900, 560)
    canvas.show()
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    events = []

    def submitted():
        if canvas._drag is None:
            scene = viewport._canvas_renderer._component_scene
            if scene is not None:
                events.append(("帧", [c[1] for c in scene.commands if c[0] == "translate"]))

    def settled(ids):
        events.append(("选区", ids))

    def drag(key):
        widget = canvas.node_widget(key)
        press = canvas.scene_to_view(widget.node.pos) + QPointF(30.25, 11.5)
        canvas._node_press(widget, press, Qt.NoModifier)
        canvas._drag_to(press + QPointF(9, 2))
        canvas._end_drag(press + QPointF(26.25, 8.5))
        assert canvas._selection_timer.isActive()
        return canvas.scene_to_view(widget.node.pos)

    def selections():
        return [ids for tag, ids in events if tag == "选区"]

    def expect_settled(ids):
        wait_for_scene(lambda: selections() and not canvas._selection_timer.isActive(),
                       f"蓝图选区 {ids} 完成通知", timeout_ms=1000)
        assert selections() == [ids] and not canvas._selection_unsettled, events

    connection = viewport.frameSubmitted.connect(submitted)
    canvas.selection_settled.connect(settled)
    try:
        wait_for_scene(lambda: events and canvas._ui_active, "蓝图首帧提交")
        events.clear()
        point = drag("a")
        assert not selections()
        expect_settled(["a"])
        before = events[:events.index(("选区", ["a"]))]
        assert any(point in points for tag, points in before if tag == "帧"), events
        events.clear()
        drag("b")
        canvas.select_nodes(["c"])
        assert selections() == [["c"]]
        QTest.qWait(120)
        assert selections() == [["c"]]
        events.clear()
        drag("a")
        drag("b")
        expect_settled(["b"])
        QTest.qWait(130)
        assert selections() == [["b"]], events
        events.clear()
        drag("c")
        canvas.hide()
        QTest.qWait(120)
        assert not selections() and not canvas._selection_timer.isActive()
        canvas.show()
        expect_settled(["c"])
        events.clear()
        drag("b")
        graph.remove_node("b")
        expect_settled([])
        QTest.qWait(100)
        assert selections() == [[]], events
        events.clear()
        viewport.setUpdatesEnabled(False)
        point = drag("a")
        # 无法呈现落点时，必须由 80ms 的后备计时器完成通知。
        assert canvas._selection_timer.interval() == 80 and not selections()
        expect_settled(["a"])
        # 同窗其他控件仍可触发提交，此时只能看到旧坐标。
        def landing_submitted():
            return any(point in points for tag, points in events if tag == "帧")

        assert not landing_submitted(), events
        viewport.setUpdatesEnabled(True)
        wait_for_scene(landing_submitted, "蓝图恢复绘制并提交实际落点")
        QTest.qWait(100)
        assert selections() == [["a"]]
    finally:
        viewport.disconnect(connection)
        canvas.close()
        canvas.deleteLater()
        QTest.qWait(60)


@check("大图拖动仅重算前景，保留多选顺序、进出视口和静止节点的失效条件")
def _():
    from unittest.mock import patch
    from PySide6.QtCore import Qt
    from InstructionX_UIKit.blueprint import canvas_scene

    graph = BlueprintGraph()
    for i in range(158):
        node = BlueprintNode("perf", str(i), node_id=str(i))
        node.pos = QPointF(i % 14 * 202, i // 14 * 100)
        graph.add_node(node)
    canvas = passive_canvas(graph)
    canvas.resize(863, 544)
    canvas.set_zoom(0.4)
    canvas.center_on("72")

    def sync():
        key = canvas_scene.blueprint_scene_key(canvas)
        return canvas_scene._node_scenes(canvas, key)

    def positions(scene):
        return [cmd[1] for cmd in scene.commands if cmd[0] == "translate"]

    try:
        canvas.select_nodes(["73", "72"])
        canvas._node_press(canvas.node_widget("72"), QPointF(31, 11), Qt.NoModifier)
        canvas._drag_to(QPointF(40, 17))
        first = sync()
        assert first.background.drag_state is not None
        index = canvas._spatial_index
        with patch.object(index, "query", wraps=index.query) as query:
            for x in (44, 106, 342, 1678, -1432, 44):
                canvas._drag_to(QPointF(x, 11))
                current = sync()
                assert current.background is first.background
                expected = [canvas.scene_to_view(graph.node(key).pos) for key in ("72", "73")
                            if canvas._node_in_visible_scene(graph.node(key))]
                assert positions(current) == expected
            assert query.call_count == 0, "普通节点拖动重复查询静止节点"
            fixed = graph.node("70")
            fixed.pos.setX(fixed.pos.x() + 0.125)
            second = sync()
            assert second.background is not first.background and query.call_count == 1
            assert canvas.scene_to_view(fixed.pos) in positions(second.background)
            canvas.node_widget("71").set_selected(True)
            third = sync()
            assert third.background is not second.background
            fixed.set_status("running")
            assert sync().background.drag_state is None
            fixed.set_status("idle")
            assert sync().background.drag_state is not None
            graph.node("72").set_status("running")
            assert sync().background.drag_state is None
            graph.node("72").set_status("idle")
            assert sync().background.drag_state is not None
            canvas._offset += QPointF(3.25, 4.5)
            query.reset_mock()
            assert sync().background.drag_state is not None and query.call_count == 1
            new = BlueprintNode("perf", "新增")
            new.pos = QPointF(graph.node("72").pos)
            graph.add_node(new)
            after = sync()
            assert after.background.drag_state is None
            assert positions(after)[-1] == canvas.scene_to_view(new.pos)
    finally:
        canvas._cancel_drag()
        canvas.close()
        canvas.deleteLater()
        QTest.qWait(60)


@check("节点选择不重查连线，首次拖动只沿用端点与样式匹配的静止路径")
def _():
    from unittest.mock import patch
    from PySide6.QtCore import Qt
    from InstructionX_UIKit.blueprint import canvas_scene
    from InstructionX_UIKit.blueprint.edge_widget import EdgeWidget

    graph = BlueprintGraph()
    for i in range(158):
        node = BlueprintNode("perf", str(i), node_id=str(i))
        node.pos = QPointF(i % 14 * 202, i // 14 * 100)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "in")
    canvas = passive_canvas(graph)
    canvas.resize(863, 544)
    canvas.set_zoom(0.4)
    canvas.center_on("72")
    calls = []
    original = EdgeWidget.path
    active = {e.id for nid in ("72", "73") for e in graph.edges_of(nid)}

    def tracked(widget):
        calls.append(widget.edge.id)
        return original(widget)

    def sync():
        calls.clear()
        key = canvas_scene.blueprint_scene_key(canvas)
        commands = []
        with patch.object(EdgeWidget, "path", tracked):
            canvas_scene._edges(commands, canvas, False, scene=key)
        return commands

    try:
        for change in ("无", "改位置", "改样式", "改布局", "移入新区域"):
            canvas.clear_selection()
            sync()
            before = canvas._canvas_view_edges
            canvas.select_nodes(["73", "72"])
            sync()
            assert not calls and canvas._canvas_view_edges is before
            canvas._node_press(canvas.node_widget("72"), QPointF(31, 11), Qt.NoModifier)
            canvas._drag_to(QPointF(42.25, 17))
            ref = graph.node("70")
            if change == "改位置":
                ref.pos.setX(ref.pos.x() + 0.125)
            elif change == "改样式":
                canvas.edge_widget(graph.edges()[69].id).hovered = True
            elif change == "改布局":
                ref.set_title("修改左侧节点的标题和布局")
            elif change == "移入新区域":
                canvas._offset += QPointF(-350, 0)
                visible = set(canvas._edge_spatial_index.query(canvas._visible_scene_rect()))
                added = visible - before[3].keys() - active
                assert added and visible.intersection(before[3]), "需要覆盖新区域和重叠区域"
            cached = sync()
            assert canvas._canvas_view_edges is None
            if change == "无":
                assert set(calls) == active and len(calls) == len(active)
            elif change == "移入新区域":
                assert set(calls) - active == added
            else:
                assert set(calls) - active, change
            # 与全量重算的逐批路径和样式比较，保留活动边的插入顺序。
            canvas._canvas_drag_edges = None
            direct = sync()
            assert cached == direct, change
            canvas._cancel_drag()
    finally:
        canvas.close()
        canvas.deleteLater()
        QTest.qWait(60)


@check("分批准备与全量命令一致，取消、修改和销毁不发布过时的路径")
def _():
    from PySide6.QtCore import QCoreApplication
    from InstructionX_UIKit.blueprint import canvas_scene as scene

    graph = BlueprintGraph()
    for i in range(151):
        node = BlueprintNode("perf", str(i), node_id=str(i))
        node.pos = QPointF(i % 15 * 211, i // 15 * 109)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "in")
    graph.clear_history()
    canvas = passive_canvas(graph)
    canvas.resize(900, 560)
    canvas.fit_view()
    assert isinstance(canvas._viewport, CanvasBlueprintViewport)
    manager = ThemeManager.instance()
    mode = manager.mode

    def prepare_edges():
        canvas._canvas_view_edges = None
        batches = canvas.iter_prepare_view(batch_size=11)
        progress = next(batches)
        assert progress[0] == "nodes" and progress[1] == 11
        for stage, done, total in batches:
            if stage == "edges":
                assert done == 11 and total == 150
                return batches
        raise AssertionError("未分批准备可见连线")

    def verify():
        canvas._canvas_view_edges = None
        progress = list(canvas.iter_prepare_view(9))
        for kind, count in (("nodes", 151), ("edges", 150)):
            rows = [(done, total) for stage, done, total in progress if stage == kind]
            assert rows == [(min(i + 9, count), count) for i in range(0, count, 9)]
        cache = canvas._canvas_view_edges
        key = scene.blueprint_scene_key(canvas)
        visible = canvas._visible_scene_rect()
        assert scene._view_edge_paths(canvas, visible, key) is cache[2]
        prepared = scene._node_scenes(canvas, key).commands
        for widget in canvas._node_widgets.values():
            assert widget._handles_ready and widget._canvas_local is not None
            widget._canvas_local = None
        assert prepared == scene._node_scenes(canvas, key).commands
        canvas._canvas_view_edges = None
        direct = scene._view_edge_paths(canvas, visible, key)
        assert direct == cache[2]
        assert tuple(canvas._canvas_view_edges[3]) == tuple(cache[3])
        assert not graph.can_undo() and not graph.can_redo()

    try:
        verify()
        batches = prepare_edges()
        batches.close()
        assert canvas._canvas_view_edges is None
        target = graph.node("16")
        old = QPointF(target.pos)
        batches = prepare_edges()
        target.pos.setX(old.x() + 10)
        # 本批涉及第 16 个节点，下一轮宿主即使移回原位也不得混入错误端点。
        step = next(batches, None)
        target.pos = old
        assert step is None and canvas._canvas_view_edges is None
        batches = prepare_edges()
        edge = canvas.edge_widget(graph.edges()[23].id)
        edge.selected = True
        assert not list(batches) and canvas._canvas_view_edges is None
        edge.flowing = True
        canvas.edge_widget(graph.edges()[37].id).hovered = True
        verify()
        batches = prepare_edges()
        manager.toggle()
        assert not list(batches) and canvas._canvas_view_edges is None
        verify()
        batches = prepare_edges()
        canvas.set_zoom(0.8)
        assert not list(batches) and canvas._canvas_view_edges is None
        canvas.fit_view()
        batches = prepare_edges()
        graph.remove_node("16")
        assert not list(batches) and canvas._canvas_view_edges is None
        assert graph.undo()
        batches = prepare_edges()
    finally:
        manager.set_mode(mode)
        canvas.close()
        canvas.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not list(batches)


if __name__ == "__main__":
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
