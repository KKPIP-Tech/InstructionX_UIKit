# -*- coding: utf-8 -*-
"""核对蓝图静止与流动连线的像素、更新顺序和路径组回收。"""

from itertools import islice
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 连线路径组对照需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCanvasPainter import QCanvasPainterWidget, QCanvasPath
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.blueprint import canvas_scene
from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def check_capacity():
    class Painter:
        def __init__(self):
            self.removed = []

        def removePathGroup(self, number):
            self.removed.append(number)

    batches = []
    for i in range(28):
        path = QCanvasPath()
        for j in range(160 if i else 12):
            path.moveTo(j, i)
            path.lineTo(j, i + 1)
        batches.append(("stroke_pen", path))
    key = SimpleNamespace(view=(800, 600, 0.25, 0.5, 0.0), panning=True, zooming=False)
    canvas = SimpleNamespace(_canvas_view_edges=(None, None, batches))
    scene = SimpleNamespace(key=(None, key))
    view = SimpleNamespace(_static_scene=scene, _edge_groups={})
    painter = Painter()

    def prepare():
        scene.edge_paths = tuple(islice(
            canvas_scene._groupable_edges(canvas, key), len(canvas_scene._EDGE_GROUP_IDS)))
        CanvasBlueprintViewport._prepare_edge_groups(view, painter)

    prepare()
    ids = {item.number for item in view._edge_groups.values()}
    assert len(ids) == 16 and min(ids) > 8 and id(batches[0][1]) not in view._edge_groups
    prepare()
    assert not painter.removed
    del batches[1:4]
    prepare()
    assert len(painter.removed) == 3 and len(view._edge_groups) == 16
    key.zooming = True
    prepare()
    assert set(painter.removed[3:]) == ids and not view._edge_groups
    key.zooming = False
    key.view = (800, 600, 0.25, 32800.0, 0.0)
    prepare()
    assert not view._edge_groups
    print("[通过] 连线与网格分组隔离，满载、局部替换、缩放及远坐标清理")


def pixels(view):
    image = QCanvasPainterWidget.grabFramebuffer(view).convertToFormat(QImage.Format_RGBA8888)
    assert not image.isNull()
    return np.frombuffer(image.constBits(), np.uint8).reshape(
        image.height(), -1, 4)[:, :image.width(), :3].copy()


def compare(view):
    view._sync_now()
    scene = view._static_scene
    cached = pixels(view)
    assert 0 < len(view._edge_groups) <= 16
    assert scene.stroke_groups is view._edge_groups
    assert all(group.zoom == scene.key[1].view[2] for group in view._edge_groups.values())
    assert {id(path) for path in scene.edge_paths} == set(view._edge_groups)
    try:
        with patch.object(view, "_prepare_edge_groups", return_value=None):
            scene.stroke_groups = None
            reference = pixels(view)
    finally:
        scene.stroke_groups = view._edge_groups
    delta = np.abs(cached.astype(np.int16) - reference.astype(np.int16)).max(axis=2)
    assert reference.std() > 8 and delta.mean() < 0.05 and (delta > 30).mean() < 0.0001, (
        delta.mean(), delta.max(), (delta > 30).mean())
    return float(delta.mean())


def check_flow_paths(screen):
    """不同曲率与交叠的流动边，对照逐段独立圆头描边。"""
    from PySide6.QtCanvasPainter import QCanvasPainter
    from PySide6.QtGui import QColor
    from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
    from InstructionX_UIKit.theme import T

    graph = BlueprintGraph()
    ids = []
    for i in range(12):
        node = BlueprintNode("sample", f"节点 {i}", node_id=str(i))
        node.pos = QPointF((i % 4) * 220, (i // 4) * 170)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
        ids.append(node.id)
        if i:
            graph.add_edge(ids[-2], "out", ids[-1], "in")
    canvas = BlueprintCanvas(graph)
    passive(canvas)
    view = canvas._viewport
    manager = ThemeManager.instance()
    mode = manager.mode

    def reference(commands, edge):
        phase = round(edge._dash_offset % 6.0, 9) % 6.0
        for path in canvas_scene.dashed_paths(edge.path(), (3.0, 3.0), phase):
            canvas_scene._stroke(commands, path, QColor(T("color.primary")), 2.4,
                                 cap=QCanvasPainter.LineCap.Round)

    def capture():
        view._flow_key = None
        view._sync_now()
        strokes = [row for row in view._line_views[0]._scene.commands if row[0] == "stroke_pen"]
        return pixels(view), strokes

    try:
        expose(canvas, screen, 930, 560)
        canvas.execution().set_path(ids)
        canvas._flow_timer.stop()
        for theme in ("light", "dark"):
            manager.set_mode(theme)
            errors = []
            for zoom in (0.25, 0.75, 1.0, 1.5, 2.25):
                canvas.set_zoom(zoom)
                canvas.center_on(ids[6])
                canvas._flow_timer.stop()
                first = None
                for step in (0, 1, 4, 8, 14):
                    for edge in canvas._edge_widgets.values():
                        edge._dash_offset = -step * 1.6
                    actual, merged = capture()
                    if first is None:
                        first = actual
                    elif zoom == 1.0:
                        movement = np.abs(first.astype(np.int16) - actual.astype(np.int16))
                        assert (movement.max(axis=2) > 8).sum() > 20, (theme, step, movement.max())
                    with patch.object(canvas_scene, "_cached_dashed", reference):
                        baseline, separate = capture()
                    assert 0 < len(merged) <= 11 < len(separate)
                    assert sum(row[1].commandsSize() for row in merged) == sum(
                        row[1].commandsSize() for row in separate)
                    delta = np.abs(actual.astype(np.int16) - baseline.astype(np.int16)).max(axis=2)
                    assert baseline.std() > 8 and delta.mean() < 0.05 and (delta > 30).mean() < 0.0001, (
                        theme, zoom, step, delta.mean(), delta.max(), (delta > 30).mean())
                    errors.append(int(delta.max()))
            print(f"[通过] 流动虚线 {theme} DPR {canvas.devicePixelRatioF()}，"
                  f"{len(errors)} 组逐段对照，最大通道差 {max(errors)}")
    finally:
        dispose(canvas)
        manager.set_mode(mode)


def exercise(screen):
    window = MainWindow()
    passive(window)
    try:
        expose(window, screen, 1440, 900)
        window.navigate("blueprint")
        page = window._page_cache["blueprint"]
        page.build_large_graph()
        canvas = page.canvas
        view = canvas._viewport
        assert view.active_backend() == "canvas-widget"
        center = "demo-large-node-510"
        anchor = QPointF(380, 285)

        def check_released():
            view._sync_now()
            pixels(view)
            assert not view._edge_groups

        for mode in ("light", "dark"):
            ThemeManager.instance().set_mode(mode)
            canvas.set_zoom(0.25)
            canvas.center_on(center)
            QTest.qWait(200)
            fixed = canvas.view_to_scene(anchor)
            errors = []
            for zoom in (0.25, 0.2875, 0.330625, 0.55, 0.792, 1.0, 1.2):
                canvas._zoom = zoom
                origin = anchor - fixed * zoom
                canvas._offset = origin
                canvas._update_view()
                canvas._start_pan(anchor, Qt.MiddleButton)
                # 跨缩放时可能沿用上一片更大的世界坐标范围，按实际边界判定命中。
                hits = misses = 0
                for index, delta in enumerate((0.375, 16.4, 201.3, 201.8, -148.56)):
                    canvas._offset = origin + QPointF(delta, delta * 0.31)
                    canvas._view_changed(gesture=True)
                    if index:
                        covered = canvas._canvas_view_edges[1].contains(canvas._visible_scene_rect())
                        previous = next(iter(view._edge_groups.values()))
                    errors.append(compare(view))
                    if index:
                        assert covered == (previous in view._edge_groups.values())
                        hits += int(covered)
                        misses += int(not covered)
                if zoom == 0.25:
                    assert hits and misses
                canvas._stop_view_input()
                check_released()
            canvas.set_zoom(0.25)
            canvas.center_on(center)
            # 程序化缩放也有防抖计时，缩放中主动沿用直接描边。
            assert canvas._zooming
            canvas._start_pan(anchor, Qt.MiddleButton)
            canvas._offset += QPointF(1.3, 2.7)
            canvas._view_changed(gesture=True)
            check_released()
            canvas._stop_view_input()
            assert not canvas._zooming
            canvas._node_press(canvas.node_widget(center), anchor, Qt.NoModifier)
            for i in (10, 15, 25, 30):
                canvas._drag_to(anchor + QPointF(i, -i * 0.3337))
                errors.append(compare(view))
                assert len(view._edge_groups) > 1
            canvas._end_drag()
            check_released()
            assert canvas.graph.undo()
            canvas.clear_selection()
            canvas._start_pan(anchor, Qt.MiddleButton)
            canvas._offset += QPointF(3.2, 16.25)
            canvas._view_changed(gesture=True)
            edge = canvas.edge_widget(canvas.graph.edges()[510].id)
            for selected, hovered in ((True, False), (False, True), (False, False)):
                edge.selected, edge.hovered = selected, hovered
                errors.append(compare(view))
            canvas._stop_view_input()
            check_released()
            print(f"[通过] {mode} DPR {view.devicePixelRatioF()} 共 {len(errors)} 组，"
                  f"最大平均通道差 {max(errors):.5f}")
    finally:
        dispose(window)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        check_capacity()
        # 顶层窗口销毁后旧 QScreen 包装可能已失效，每次按屏幕名重新获取。
        for name in [screen.name() for screen in app.screens()[:2]]:
            for run in (check_flow_paths, exercise):
                run(next(screen for screen in app.screens() if screen.name() == name))
