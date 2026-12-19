# -*- coding: utf-8 -*-
"""真实窗口中逐像素核对蓝图大图起拖、旧位置清除与静止层失效。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 静止层合成检查需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.blueprint import canvas_scene
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose
from tests.test_blueprint_node_vectors import create_canvas, pixels


def assert_same(actual, expected):
    assert actual.shape == expected.shape
    error = np.abs(actual.astype(np.int16) - expected.astype(np.int16)).max(axis=2)
    assert actual.std() > 8.0 and expected.std() > 8.0
    assert error.mean() < 0.05 and (error > 30).mean() < 0.0001, (
        error.mean(), error.max(), (error > 30).mean())
    return float(error.mean())


def compare_drag(canvas, target, position):
    view = canvas._viewport
    old = view._component_scene
    assert isinstance(old, canvas_scene._RestNodeScene) and old.image is not None
    layer = view._drag_canvas
    start = canvas.scene_to_view(target.node.pos) + QPointF(9, 4)
    canvas._node_press(target, start, Qt.NoModifier)
    canvas._drag_to(start + position)
    view._sync_now()
    scene = view._component_scene
    cached = pixels(view)
    assert view._drag_canvas is layer and scene.image is old.image
    assert scene.pieces and 1 <= len(scene.pieces) <= 4
    pieces = scene.pieces
    for delta in (QPointF(60, 0), QPointF(487, 180), position):
        canvas._drag_to(start + delta)
        view._sync_now()
        scene = view._component_scene
        current = pixels(view)
        assert scene.pieces is pieces and view._drag_canvas is layer
    assert_same(cached, current)
    # 负对照必须看得见移动节点的缺失，防止抓到原帧或未执行参考绘制。
    def background_only(painter):
        for source, destination in scene.pieces:
            painter.drawImage(scene.image, source, destination)

    with patch.object(scene, "draw", side_effect=background_only) as empty:
        missing = pixels(view)
        assert empty.called
    assert np.count_nonzero(np.max(np.abs(
        missing.astype(np.int16) - cached.astype(np.int16)), axis=2) > 30) > 80
    # 同一份连线与前景，只令静止层完整重画。画面覆盖旧位置、引脚、文字与切缝。
    view._drag_source = None
    expected = pixels(view)
    assert scene.pieces is None and view._drag_pieces is None
    error = assert_same(cached, expected)
    canvas._cancel_drag()
    view._sync_now()
    pixels(view)
    return error


def check_selection(canvas, target):
    view = canvas._viewport
    previous = view._drag_source
    original = pixels(view)
    layer = view._drag_canvas
    start = canvas.scene_to_view(target.node.pos) + QPointF(9, 4)
    canvas._node_press(target, start, Qt.NoModifier)
    view._sync_now()
    pressed = pixels(view)
    scene = view._component_scene
    assert view._drag_source is previous and view._drag_canvas is layer
    assert scene.foreground and len(scene.pieces) == 4
    assert scene.key.selection[0] == ("120",)
    assert len(scene.foreground.commands) == len(canvas_scene._local_commands(target)) + 4
    assert np.any(original != pressed)
    canvas._end_drag(start)
    canvas.clear_selection()
    view._sync_now()
    assert_same(pixels(view), original)
    assert view._drag_source is previous and view._component_scene.pieces is None
    # 先补绘选中态，随后更改另一节点。不能在带旧文字的底层继续只补绘边框。
    canvas.select_nodes(["120"])
    view._sync_now()
    pixels(view)
    assert view._component_scene.pieces and view._drag_source is previous
    node = canvas.graph.node("119")
    old = node.title
    node.set_title("内容更新")
    view._sync_now()
    pixels(view)
    assert view._drag_source is not previous and view._component_scene.pieces is None
    assert any(cmd[:2] == ("text", "内容更新") for cmd in view._component_scene.commands)
    canvas.clear_selection()
    node.set_title(old)
    view._sync_now()
    pixels(view)


def check_command_reuse(canvas, target):
    """对照完整矢量命令，检查选中、直接拖动和先选中再移动。"""
    view = canvas._viewport
    for select_first in (False, True):
        canvas.clear_selection()
        view._sync_now()
        pixels(view)
        original = view._component_scene
        assert isinstance(original, canvas_scene._RestNodeScene)
        start = canvas.scene_to_view(target.node.pos) + QPointF(9, 4)
        span = original.spans[target.node.id]
        with patch.object(canvas_scene, "_node", wraps=canvas_scene._node) as build:
            canvas._node_press(target, start, Qt.NoModifier)
            if select_first:
                view._sync_now()
                selected = view._component_scene
                assert selected.bounds is original.bounds and selected.spans is original.spans
                assert build.call_count == 1 and build.call_args.args[2] is target
                assert selected.commands[:span.start] == original.commands[:span.start]
                assert selected.commands[span.stop:] == original.commands[span.stop:]
                assert selected.commands[span] != original.commands[span]
                build.reset_mock()
            canvas._drag_to(start + QPointF(65.25, 21.5))
            view._sync_now()
            assert build.call_count == 1 and build.call_args.args[2] is target
        scene = view._component_scene
        background = scene.background
        assert background.commands == original.commands[:span.start] + original.commands[span.stop:]
        # 禁用命令与图像的复用，再按同一叠放次序完整构建静止节点。
        with patch.object(view, "_component_scene", None), patch.object(
                canvas, "_canvas_drag_background", None):
            fresh = canvas_scene._node_scenes(canvas, scene.key)
        assert background.commands == fresh.background.commands
        assert scene.commands == fresh.commands
        assert canvas._canvas_drag_background is background
        canvas._cancel_drag()
        canvas.clear_selection()
        view._sync_now()
        pixels(view)


def check_release(canvas, target):
    """一个提交周期内两次绘制，都不能提前释放静止层。"""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QPaintEvent

    view = canvas._viewport
    canvas.clear_selection()
    canvas.graph.clear_history()
    start = canvas.scene_to_view(target.node.pos)
    press = start + QPointF(9, 4)
    canvas._node_press(target, press, Qt.NoModifier)
    canvas._drag_to(press + QPointF(41, 24))
    QTest.qWait(80)
    image = view._drag_image
    assert image is not None
    frames = []

    def record():
        scene = view._canvas_renderer._component_scene
        frames.append((getattr(scene, "image", None) is image,
                       [c[1] for c in scene.commands if c[0] == "translate"]))

    connection = view.frameSubmitted.connect(record)
    try:
        offset = QPointF(67.25, 29.5)
        canvas._end_drag(press + offset)
        view._sync_now()
        final = view._component_scene
        for _ in range(2):
            QCoreApplication.sendEvent(view, QPaintEvent(view.rect()))
            assert not frames and not view._sync_dirty
            assert view._component_scene is final and final.image is image
        QCoreApplication.sendPostedEvents(canvas, QEvent.UpdateRequest)
        assert frames and frames[0] == (True, [start + offset])
        QTest.qWait(140)
        assert not frames[-1][0] and start + offset in frames[-1][1]
        assert not view._sync_dirty and not view._sync_timer.isActive()
        assert view._drag_canvas is view._drag_image is view._drag_source is None
        assert not canvas._selection_timer.isActive()
    finally:
        view.disconnect(connection)
    assert canvas.graph.undo() and not canvas.graph.can_undo()
    assert canvas.scene_to_view(target.node.pos) == start
    canvas.clear_selection()
    QTest.qWait(90)


def exercise(screen, mode):
    ThemeManager.instance().set_mode(mode)
    canvas = create_canvas()
    try:
        expose(canvas, screen, 843, 607)
        canvas.set_zoom(0.25)
        canvas.center_on("120")
        canvas.graph.clear_history()
        QTest.qWait(260)
        view = canvas._viewport
        assert view.active_backend() == "canvas-widget"
        target = canvas.node_widget("120")
        check_command_reuse(canvas, target)
        check_release(canvas, target)
        check_selection(canvas, target)
        errors = []
        for delta in (QPointF(145.75, 22.5), QPointF(-151.25, -62.5)):
            errors.append(compare_drag(canvas, target, delta))
        press = canvas.scene_to_view(target.node.pos) + QPointF(9, 4)
        canvas._node_press(target, press, Qt.NoModifier)
        canvas._drag_to(press + QPointF(23, 8))
        view._sync_now()
        pixels(view)
        assert view._component_scene.pieces
        canvas.graph.node("119").set_title("变更")
        view._sync_now()
        pixels(view)
        assert view._component_scene.pieces is None
        assert any(c[0] == "text" and c[1] == "变更"
                   for c in view._component_scene.background.commands)
        canvas._cancel_drag()
        canvas.select_nodes(["119", "120"])
        view._sync_now()
        pixels(view)
        canvas._node_press(target, press, Qt.NoModifier)
        canvas._drag_to(press + QPointF(15, 7))
        view._sync_now()
        pixels(view)
        assert view._component_scene.pieces is None
        canvas._cancel_drag()
        canvas.clear_selection()
        # 恰好在节点间距不足时，不得裁掉相邻节点的像素。
        adjacent = canvas.graph.node("119")
        original = QPointF(adjacent.pos)
        adjacent.pos = target.node.pos - QPointF(adjacent.size.width() + 1, 0)
        canvas._update_view()
        view._sync_now()
        pixels(view)
        assert view._drag_canvas is None
        adjacent.pos = original
        canvas._update_view()
        for title in ("两行\n标题", "普通"):
            target.node.set_title(title)
            view._sync_now()
            pixels(view)
            assert (view._drag_canvas is None) == ("\n" in title)
        target.node.set_status("running")
        view._sync_now()
        pixels(view)
        assert view._drag_canvas is view._drag_image is view._drag_pieces is None
        target.node.set_status("idle")
        canvas.set_zoom(1.0)
        QTest.qWait(210)
        assert view._drag_canvas is view._drag_source is None
        print(f"[通过] {mode} DPR {view.devicePixelRatioF()} 命令复用、松手重复绘制、遮挡、取消、"
              f"多选、重画、运行中与缩放，最大平均通道差 {max(errors):.6f}")
    finally:
        canvas._cancel_drag()
        dispose(canvas)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for index in range(min(2, len(app.screens()))):
            for theme in ("light", "dark"):
                exercise(app.screens()[index], theme)
