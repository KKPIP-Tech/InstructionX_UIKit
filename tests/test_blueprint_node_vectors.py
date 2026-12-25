# -*- coding: utf-8 -*-
"""大图手势下的节点合并、层级保护和逐像素对照。"""

from collections import Counter
import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 节点矢量绘制对照需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from InstructionX_UIKit.blueprint import (
    BlueprintCanvas, BlueprintGraph, BlueprintNode, canvas_scene, register_node_type,
)
from InstructionX_UIKit.blueprint.canvas import VIEW_CULL_MARGIN
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def create_canvas():
    graph = BlueprintGraph()
    for i in range(240):
        node = BlueprintNode("ordinary", f"运算 {i}", node_id=str(i))
        node.pos = QPointF(i % 16 * 240, i // 16 * 240)
        node.add_output("out", "输出")
        for j in range(3 + i % 3):
            node.add_input(str(j), f"输入 {j}")
        node.properties["标记"] = i
        if i % 3:
            node.accent = "primary"
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "0")
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    return canvas


def check_paths():
    paths = canvas_scene._node_paths
    paths.cache_clear()
    first = paths(160, 110, 6)
    assert paths(160, 110, 6) is first
    for geometry in ((161, 110, 6), (160, 111, 6), (160, 110, 7)):
        assert paths(*geometry) is not first
    for height in range(120, 192):
        paths(160, height, 6)
    assert paths.cache_info().currsize == 64 and paths(160, 110, 6) is not first
    canvas = create_canvas()
    try:
        a, b = canvas.node_widget("120"), canvas.node_widget("123")
        a.set_selected(True)
        commands = canvas_scene._local_commands
        assert commands(a)[0][1] is commands(b)[0][1]
        assert commands(a)[1][1] is commands(b)[1][1]
        assert commands(a)[-1][2:] != commands(b)[-1][2:]
        paths.cache_clear()
        assert commands(a)[0][1] is commands(b)[0][1]
        print("[通过] 轮廓按几何复用且容量有界，选中样式互不影响")
    finally:
        dispose(canvas)


def pixels(view):
    frame = QCanvasPainterWidget.grabFramebuffer(view).convertToFormat(QImage.Format_RGBA8888)
    assert not frame.isNull()
    return np.frombuffer(frame.constBits(), dtype=np.uint8).reshape(
        frame.height(), frame.width(), 4)[:, :, :3].copy()


def compare(canvas):
    view = canvas._viewport
    view._sync_now()
    scene = view._component_scene
    assert any(cmd[0] == "text_run" for cmd in scene.commands)
    assert canvas._canvas_drag_background is None
    # 画面边界切到节点的任意部位时都保留全部文字，不能误删长引脚名。
    visible = canvas._visible_scene_rect(canvas_scene._NODE_PAD * canvas._zoom)
    labels = Counter(label for cmd in scene.commands if cmd[0] == "text_run"
                     for label, _ in cmd[1])
    expected_labels = Counter(
        cmd[1] for widget in canvas._node_widgets.values()
        if visible.intersects(QRectF(widget.node.pos, widget.node.size))
        for cmd in canvas_scene._local_commands(widget) if cmd[0] == "text")
    assert labels == expected_labels
    # 节点边缘的圆点独立填充，避免多个轮廓共用抗锯齿覆盖。
    expected_pins = sum(
        len(widget.node.inputs) + len(widget.node.outputs)
        for widget in canvas._node_widgets.values()
        if visible.intersects(QRectF(widget.node.pos, widget.node.size)))
    dots = [path for cmd in scene.commands if cmd[0] == "fill_run" for path in cmd[1]]
    assert len(dots) == expected_pins > 0
    assert len({id(path) for path in dots}) == len(dots)
    assert all(not path.isEmpty() for path in dots)
    actual = pixels(view)
    with patch.object(canvas_scene, "_gesture_vectors", return_value=None):
        direct = canvas_scene._node_scenes(canvas, scene.key)
    try:
        view._component_scene = direct
        expected = pixels(view)
    finally:
        view._component_scene = scene
    assert actual.std() > 8.0 and expected.std() > 8.0
    errors = np.abs(actual.astype(np.int16) - expected.astype(np.int16)).max(axis=2)
    assert errors.mean() < 0.05 and (errors > 30).mean() < 0.0001, (
        errors.mean(), errors.max(), (errors > 30).mean())
    return float(errors.mean())


def exercise(screen, mode):
    ThemeManager.instance().set_mode(mode)
    canvas = create_canvas()
    try:
        expose(canvas, screen, 841, 617)
        view = canvas._viewport
        assert view.active_backend() == "canvas-widget"
        canvas.set_zoom(0.25)
        canvas.center_on("120")
        canvas.select_nodes(["103", "120"])
        QTest.qWait(250)
        origin = QPointF(canvas._offset)
        canvas._start_pan(QPointF(200, 200), Qt.MiddleButton)
        errors = []
        for index, distance in enumerate((0.375, 11.57, -26.35, 196.2)):
            canvas._offset = origin + QPointF(distance, 0.325 * distance)
            canvas._view_changed(gesture=True)
            errors.append(compare(canvas))
            assert canvas._canvas_pan_nodes is None and view._drag_canvas is None
            if index == 0:
                first = canvas._canvas_node_vectors
                assert first[1] == canvas._visible_scene_rect(VIEW_CULL_MARGIN)
                count = sum(len(cmd[1]) for cmd in first[2] if cmd[0] == "node_labels")
                drawn = sum(len(cmd[1]) for cmd in view._component_scene.commands
                            if cmd[0] == "text_run")
                assert 0 < drawn < count
            elif index < 3:
                assert canvas._canvas_node_vectors is first
        assert canvas._canvas_node_vectors is not first
        canvas._offset = origin
        canvas._view_changed(gesture=True)
        with patch.object(canvas_scene, "_gesture_vectors",
                          side_effect=AssertionError("整像素帧不应额外构建合并路径")):
            view._sync_now()
            pixels(view)
        assert view._drag_canvas is not None and view._component_scene.image is not None
        canvas._stop_view_input()
        view._sync_now()
        assert canvas._canvas_node_vectors is None
        anchor = QPointF(381, 297)
        fixed = canvas.view_to_scene(anchor)
        canvas._zooming = True
        for zoom in (0.25, 0.2875, 0.330625, 0.38, 0.43725, 0.25):
            canvas._zoom = zoom
            canvas._offset = anchor - fixed * zoom
            canvas._view_changed(gesture=True)
            errors.append(compare(canvas))
        node = canvas.graph.node("120")
        node.set_title("新标题")
        errors.append(compare(canvas))
        labels = [label for cmd in view._component_scene.commands if cmd[0] == "text_run"
                  for label, _ in cmd[1]]
        assert "新标题" in labels and "运算 120" not in labels
        print(f"[通过] {mode} DPR {view.devicePixelRatioF()} 共 {len(errors)} 次对照，"
              f"最大平均通道差 {max(errors):.5f}")
        check_fallbacks(canvas)
        canvas._end_zoom_gesture()
        view._sync_now()
        assert canvas._canvas_node_vectors is None
    finally:
        dispose(canvas)


def check_fallbacks(canvas):
    node = canvas.graph.node("120")
    old = QPointF(node.pos)

    def check_direct():
        canvas._viewport._sync_now()
        commands = canvas._viewport._component_scene.commands
        assert any(cmd[0] == "text" for cmd in commands)
        assert not any(cmd[0] == "text_run" for cmd in commands)

    node.pos = canvas.graph.node("119").pos + QPointF(12, 8)
    canvas._update_view()
    check_direct()
    node.pos = old
    canvas._update_view()
    for status in ("running", "error", "done"):
        node.set_status(status)
        check_direct()
    node.set_status("idle")
    node.set_title("两行\n内容")
    check_direct()
    node.set_title("普通节点")
    compare(canvas)

    def build_body(_node, parent):
        parent.layout().addWidget(QLabel("正文", parent))

    register_node_type("vector_child", "子控件", "测试", body_builder=build_body)
    extra = BlueprintNode("vector_child", "带正文", node_id="custom")
    extra.pos = old + QPointF(0, -92)
    canvas.graph.add_node(extra)
    assert canvas.node_widget(extra.id)._body is not None
    assert not canvas_scene._separated_nodes([canvas.node_widget(extra.id)])
    check_direct()
    print("[通过] 重叠、非空闲状态、多行及自定义正文按原顺序绘制")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_paths()
        for index in range(min(2, len(app.screens()))):
            for theme in ("light", "dark"):
                exercise(app.screens()[index], theme)
