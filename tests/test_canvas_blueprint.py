# -*- coding: utf-8 -*-
"""Canvas Blueprint 原生场景、交互与生命周期回归。"""

import os
from pathlib import Path
import sys
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "perf"))
os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QImage, QPainter, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid
from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode, PinDirection
from InstructionX_UIKit.theme import ThemeManager
from InstructionX_UIKit.tokens import TokenState
from run_canvas_line_features import series_ink_bbox
from tests.perf.qt_window_check import grab_canvas, wait_for_scene
from tests.perf.qt_workspace import passive, send_mouse

_FAILURES = []
_CLIENT_ONLY = "--client" in sys.argv
_SKIPPED = []
app = QApplication.instance() or QApplication(sys.argv)
ThemeManager.instance().apply(app)


def pump(milliseconds=200):
    deadline = time.perf_counter() + milliseconds / 1000
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.005)


def check(name, *, foreground=False):
    def decorate(function):
        if foreground and _CLIENT_ONLY:
            _SKIPPED.append(name)
            print(f"[跳过] {name}，此项需要前台窗口")
            return
        try:
            function()
            print(f"  [通过] {name}")
        except Exception:
            _FAILURES.append(name)
            print(f"  [失败] {name}")
            traceback.print_exc()
    return decorate


def make_canvas():
    graph = BlueprintGraph()
    first = BlueprintNode("custom", "加载", node_id="a")
    first.add_output("img", "图像", "image")
    first.pos = QPointF(80, 90)
    first.properties["path"] = "a.png"
    second = BlueprintNode("custom", "推理", node_id="b")
    second.add_input("in", "进入", "exec")
    second.add_input("img", "图像", "image")
    second.add_input("img2", "图像2", "image")
    second.pos = QPointF(440, 250)
    graph.add_node(first)
    graph.add_node(second)
    graph.add_edge("a", "img", "b", "img")
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    if _CLIENT_ONLY:
        passive(canvas)
    canvas.show()
    app.processEvents()
    return graph, canvas


def replace_viewport(canvas):
    from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
    viewport = canvas._viewport
    assert isinstance(viewport, CanvasBlueprintViewport)
    if not _CLIENT_ONLY:
        canvas.activateWindow()
    canvas._update_view()
    viewport._sync_now()
    return viewport


def reference(canvas, dpr):
    image = QImage(canvas.size() * dpr, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    canvas._paint_contents(painter)
    for widget in canvas._node_widgets.values():
        painter.save()
        painter.translate(widget.pos())
        painter.scale(widget._scale, widget._scale)
        widget._paint_content(painter)
        painter.restore()
    painter.end()
    return image.convertToFormat(QImage.Format_RGBA8888)


def center_rgb(image, point):
    dpr = image.devicePixelRatioF()
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        image.height(), image.width(), 4)
    x, y = round(point.x() * dpr), round(point.y() * dpr)
    return pixels[y - 1:y + 2, x - 1:x + 2, :3].mean(axis=(0, 1))


def assert_matches(viewport, canvas, name, points=()):
    actual = grab_canvas(viewport)
    expected = reference(canvas, viewport.devicePixelRatioF())
    assert actual.size() == expected.size(), (name, actual.size(), expected.size())
    destination = ROOT / "temp" / "canvas_blueprint"
    destination.mkdir(parents=True, exist_ok=True)
    actual.save(str(destination / f"{name}.png"))
    expected.save(str(destination / f"{name}_reference.png"))
    actual_bbox, expected_bbox = series_ink_bbox(actual), series_ink_bbox(expected)
    assert actual_bbox is not None and expected_bbox is not None, name
    assert all(abs(a - b) <= 3 for a, b in zip(actual_bbox, expected_bbox)), (
        name, actual_bbox, expected_bbox)
    for point in points:
        delta = np.abs(center_rgb(actual, point).astype(int)
                       - center_rgb(expected, point).astype(int))
        assert int(delta.max()) <= 3, (name, point, delta)


@check("原生网格、节点、引脚、状态、临时线与主题")
def _():
    _graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    try:
        assert viewport.supports_node_proxy
        assert viewport._static_scene is not None
        assert viewport._component_scene is not None
        texts = {command[1] for command in viewport._component_scene.commands
                 if command[0] == "text"}
        assert {"加载", "推理", "图像", "进入", "path: a.png"} <= texts, texts
        assert any(command[0] == "stroke_pen" for command in viewport._component_scene.commands)
        assert_matches(viewport, canvas, "initial")
        canvas._selected_nodes = ["a"]
        canvas.node_widget("a").set_selected(True)
        first = canvas.graph.node("a")
        first.set_status("done")
        first.set_elapsed_ms(12)
        canvas.graph.node("b").set_status("error")
        viewport._sync_now()
        texts = {command[1] for command in viewport._component_scene.commands
                 if command[0] == "text"}
        assert "12 ms" in texts
        assert_matches(viewport, canvas, "selected_states")
        handle = canvas.node_widget("a").pin_widget("img", PinDirection.Output)
        canvas._begin_wire(handle)
        canvas._update_wire(canvas.scene_to_view(QPointF(520, 380)))
        viewport._sync_now()
        assert canvas._wire is not None and viewport._overlay_scene is not None
        assert_matches(viewport, canvas, "temporary_wire")
        target = canvas.pin_scene_pos("b", "img2", PinDirection.Input)
        canvas._finish_wire(canvas.scene_to_view(target))
        viewport._sync_now()
        assert len(canvas.graph.edges()) == 2
        first.set_status("running")
        canvas.node_widget("a")._pulse = 0.0
        viewport._sync_now()
        assert_matches(viewport, canvas, "running")
        canvas.set_zoom(1.25)
        canvas._end_zoom_gesture()
        viewport._sync_now()
        assert_matches(viewport, canvas, "zoomed")
        ThemeManager.instance().set_mode("dark")
        viewport._sync_now()
        assert_matches(viewport, canvas, "dark")
        canvas.showMinimized()
        pump()
        canvas.showNormal()
        pump()
        viewport._sync_now()
        assert_matches(viewport, canvas, "restored")
    finally:
        viewport.close()
        canvas.close()
        ThemeManager.instance().set_mode("light")
        pump()


@check("选中投影连续贴边、随视图缩放并响应令牌变化")
def _():
    tm = ThemeManager.instance()
    previous = tm.mode
    state = TokenState.instance()
    graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    node = graph.node("a")
    try:
        for mode in ("light", "dark"):
            tm.set_mode(mode)
            canvas.select_nodes(["a"])
            viewport._sync_now()
            dpr = viewport.devicePixelRatioF()
            box, radius = next(canvas._selection_outlines())
            for image in (grab_canvas(viewport), reference(canvas, dpr)):
                # 沿节点底部取多列的中值，消除背景点阵对衰减曲线的影响。
                rgba = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
                    image.height(), image.width(), 4)
                x = round(box.center().x() * dpr)
                y = round(box.bottom() * dpr)
                band = rgba[y + 2:y + round(23 * dpr), x - 15:x + 15, :3]
                lightness = np.median(band, axis=1).mean(axis=1)
                assert lightness[-1] - lightness[0] > 5, (mode, lightness)
                assert np.diff(lightness).min() >= -1, (mode, lightness)
            original = viewport._scene_key
            state.set_token("shadow.md", dict(blur=24, offset=(8, -9), color=(12, 25, 37, 184)))
            pump(90)
            assert viewport._scene_key != original
            shadows = [c[1] for c in viewport._static_scene.commands if c[0] == "box_shadow"]
            assert len(shadows) == 1 and shadows[0].rect() == box.translated(8, -9)
            assert shadows[0].color().getRgb() == (12, 25, 37, 184)
            canvas.set_zoom(0.75)
            canvas._end_zoom_gesture()
            viewport._sync_now()
            shadow = next(c[1] for c in viewport._static_scene.commands if c[0] == "box_shadow")
            assert shadow.radius() == radius * canvas.zoom()
            assert shadow.rect().size() == node.size * canvas.zoom()
            assert shadow.rect().topLeft() == canvas.scene_to_view(node.pos) + QPointF(8, -9)
            assert shadow.blur() == shadows[0].blur()
            canvas.clear_selection()
            viewport._sync_now()
            assert not any(c[0] == "box_shadow" for c in viewport._static_scene.commands)
            canvas.set_zoom(1.0)
            canvas._end_zoom_gesture()
            state.reset_token("shadow.md")
    finally:
        state.reset_token("shadow.md")
        canvas.close()
        canvas.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        tm.set_mode(previous)


@check("真实节点拖动、Delete、resize 与关闭生命周期", foreground=True)
def _():
    graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    moved = []
    canvas.node_moved.connect(lambda node_id, pos: moved.append((node_id, pos)))
    try:
        node = graph.node("a")
        original = QPointF(node.pos)
        start = canvas.scene_to_view(original + QPointF(24, 12))
        end = start + QPointF(54, 38)
        target = canvas.node_widget("a")
        local_start = target.mapFrom(canvas, start.toPoint())
        local_end = target.mapFrom(canvas, end.toPoint())
        QTest.mousePress(target, Qt.LeftButton, Qt.NoModifier, local_start)
        QTest.mouseMove(target, local_end)
        QTest.mouseRelease(target, Qt.LeftButton, Qt.NoModifier, local_end)
        viewport._sync_now()
        assert node.pos != original and moved, (node.pos, moved)
        canvas._selected_nodes = ["a"]
        canvas.node_widget("a").set_selected(True)
        canvas.activateWindow()
        viewport.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(viewport._view, Qt.Key_Delete)
        viewport._sync_now()
        assert graph.node("a") is None
        assert "a" not in canvas._node_widgets
        assert len(graph.edges()) == 0
        assert_matches(viewport, canvas, "deleted")
        canvas.resize(820, 560)
        viewport._sync_now()
        assert_matches(viewport, canvas, "resized")
        QTest.mouseClick(viewport._view, Qt.RightButton, Qt.NoModifier, QPoint(700, 420))
        pump(60)
        popup = app.activePopupWidget()
        assert popup is not None, "空白处右键未打开创建菜单"
        QTest.keyClick(popup, Qt.Key_Escape)
        pump(40)
        assert app.activePopupWidget() is None
    finally:
        viewport.close()
        canvas.close()
        pump()
    assert viewport._view is None


@check("自定义节点体保持真实控件输入能力", foreground=True)
def _():
    from PySide6.QtWidgets import QLineEdit
    from InstructionX_UIKit.blueprint import register_node_type

    def build_body(node, container):
        editor = QLineEdit("32")
        editor.setObjectName("canvasBodyEditor")
        container.layout().addWidget(editor)

    register_node_type("canvas_body", "自定义", "测试", body_builder=build_body)
    graph = BlueprintGraph()
    node = BlueprintNode("canvas_body", "自定义", node_id="body")
    node.pos = QPointF(90, 100)
    graph.add_node(node)
    canvas = BlueprintCanvas(graph)
    canvas.resize(900, 600)
    canvas.show()
    viewport = replace_viewport(canvas)
    canvas.activateWindow()
    try:
        # 窗口管理器异步激活画布，在此之前发送点击无法同步判断编辑器焦点。
        wait_for_scene(lambda: canvas.isActiveWindow() and canvas.windowHandle().isExposed(),
                       "自定义节点的画布显示并激活")
        widget = canvas.node_widget("body")
        widget._body.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        editor = widget._body.findChild(QLineEdit, "canvasBodyEditor")
        assert editor is not None and editor.isVisible()
        assert not widget.uses_proxy()
        QTest.mouseClick(editor, Qt.LeftButton, Qt.NoModifier, QPoint(6, 6))
        assert editor.hasFocus()
        editor.selectAll()
        for char in "64":
            QTest.keyClick(editor, getattr(Qt, f"Key_{char}"))
        assert editor.text() == "64", editor.text()
        viewport._sync_now()
        assert_matches(viewport, canvas, "custom_body")
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("原生分组组框、标题与场景快照")
def _():
    graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    try:
        group = canvas.group_nodes(["a", "b"], title="流程", group_id="scene-group")
        assert group is not None
        viewport._sync_now()
        static_commands = viewport._static_scene.commands
        assert any(command[0] == "round_rect_border"
                   for command in static_commands)
        texts = {command[1] for command in static_commands
                 if command[0] == "text"}
        assert "流程" in texts
        assert_matches(viewport, canvas, "group_frame")
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("组框标题拖动整组节点")
def _():
    graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    try:
        group = canvas.group_nodes(["a", "b"], title="流程", group_id="drag-group")
        assert group is not None
        before = {
            node_id: QPointF(graph.node(node_id).pos)
            for node_id in group.node_ids
        }
        bounds = canvas.group_bounds(group.id)
        start = canvas.scene_to_view(bounds.topLeft() + QPointF(10, 10))
        start_point = QPoint(round(start.x()), round(start.y()))
        end_point = start_point + QPoint(32, 18)
        target = viewport._view
        send_mouse(target, QEvent.MouseButtonPress, target.mapToGlobal(start_point))
        send_mouse(target, QEvent.MouseMove, target.mapToGlobal(end_point))
        send_mouse(target, QEvent.MouseButtonRelease, target.mapToGlobal(end_point))
        viewport._sync_now()
        delta = QPointF(end_point - start_point) / canvas.zoom()
        for node_id, position in before.items():
            actual = graph.node(node_id).pos
            expected = position + delta
            assert (actual - expected).manhattanLength() < 1.0, (
                node_id, actual, expected)
        assert canvas.selected_nodes() == group.node_ids
        assert graph.undo()
        for node_id, position in before.items():
            assert graph.node(node_id).pos == position
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("多选拖动只更新关联几何，松手不重排无关节点")
def _():
    graph, canvas = make_canvas()
    viewport = replace_viewport(canvas)
    try:
        other = BlueprintNode("other", "旁观", node_id="other")
        other.pos = QPointF(700, 100)
        graph.add_node(other)
        graph.clear_history()
        canvas.set_zoom(0.75)
        canvas._end_zoom_gesture()
        canvas.select_nodes(["a", "b"])
        seen = []
        moved = []
        idle = canvas.node_widget("other")
        original = idle.apply_view
        idle.apply_view = lambda *args: (seen.append(args), original(*args))
        canvas.node_moved.connect(lambda nid, pos: moved.append((nid, pos)))
        starts = {nid: QPointF(graph.node(nid).pos) for nid in ("a", "b")}
        canvas._node_press(canvas.node_widget("a"), QPointF(150, 120), Qt.NoModifier)
        edge = next(iter(canvas._edge_widgets.values()))
        updates = []
        update = canvas._edge_spatial_index.update
        canvas._edge_spatial_index.update = lambda *args: (updates.append(args), update(*args))
        canvas._drag_to(QPointF(195, 150))
        assert len(updates) == 1 and not moved
        assert edge._p1 == edge.source_pos() and edge._p2 == edge.target_pos()
        canvas._end_drag(QPointF(198, 153))
        assert len(updates) == 2, "两端同时移动的边每次只更新一次"
        assert not seen and not canvas._gesture_deferred
        assert [nid for nid, _pos in moved] == ["a", "b"]
        for nid, pos in moved:
            assert pos == starts[nid] + QPointF(64, 44)
            assert canvas._spatial_index.rect(nid).topLeft() == pos
            actual = QPointF(canvas.node_widget(nid).pos())
            assert (actual - canvas.scene_to_view(pos)).manhattanLength() < 2
        assert graph.undo() and not graph.can_undo()
        assert all(graph.node(nid).pos == starts[nid] for nid in starts)
        assert graph.redo()
        assert all(graph.node(nid).pos == pos for nid, pos in moved)
        canvas._node_press(canvas.node_widget("a"), QPointF(150, 120), Qt.NoModifier)
        canvas._drag_to(QPointF(191, 150))
        canvas._end_drag(QPointF(150, 120))
        assert len(moved) == 2 and graph.undo() and not graph.can_undo()
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("Blueprint Canvas 视口外节点与连线增量裁剪")
def _():
    graph = BlueprintGraph()
    near = BlueprintNode("cull", "视口内", node_id="near")
    near.pos = QPointF(80, 100)
    near.add_output("out", "输出", "any")
    far = BlueprintNode("cull", "视口外 A", node_id="far")
    far.pos = QPointF(4000, 4000)
    far.add_output("out", "输出", "any")
    far_next = BlueprintNode("cull", "视口外 B", node_id="far-next")
    far_next.pos = QPointF(4300, 4200)
    far_next.add_input("in", "输入", "any")
    graph.add_node(near)
    graph.add_node(far)
    graph.add_node(far_next)
    graph.add_edge("far", "out", "far-next", "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(640, 420)
    if _CLIENT_ONLY:
        passive(canvas)
    canvas.show()
    viewport = replace_viewport(canvas)
    try:
        canvas._update_view()
        viewport._sync_now()
        assert canvas.node_widget("near").isVisible()
        assert not canvas.node_widget("far").isVisible()
        assert not canvas.node_widget("far-next").isVisible()
        visible_texts = {
            command[1] for command in viewport._component_scene.commands
            if command[0] == "text"
        }
        assert "视口内" in visible_texts
        assert "视口外 A" not in visible_texts
        assert "视口外 B" not in visible_texts
        edge = next(iter(canvas._edge_widgets.values()))
        assert not edge.bounding_rect().intersects(canvas._visible_scene_rect())

        canvas.center_on("far")
        viewport._sync_now()
        assert canvas.node_widget("far").isVisible()
        assert canvas.node_widget("far-next").isVisible()
        visible_texts = {
            command[1] for command in viewport._component_scene.commands
            if command[0] == "text"
        }
        assert {"视口外 A", "视口外 B"} <= visible_texts
        assert "视口内" not in visible_texts
    finally:
        viewport.close()
        canvas.close()
        pump()


@check("Blueprint 生产工厂 canvas 选项与默认后端")
def _():
    from InstructionX_UIKit.blueprint.canvas_viewport import CanvasBlueprintViewport
    from InstructionX_UIKit.blueprint.viewport import _RasterViewport
    previous = os.environ.get("UIKIT_BLUEPRINT_BACKEND")
    try:
        os.environ.pop("UIKIT_BLUEPRINT_BACKEND", None)
        _graph, canvas = make_canvas()
        assert isinstance(canvas._viewport, CanvasBlueprintViewport)
        canvas.close()
        os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"
        _graph, canvas = make_canvas()
        assert isinstance(canvas._viewport, CanvasBlueprintViewport)
        assert canvas._viewport.mean_sync_ms() >= 0
        assert canvas._viewport.rhi_api() and canvas._viewport.rhi_api().lower() != "null"
        canvas.close()
        os.environ["UIKIT_BLUEPRINT_BACKEND"] = "raster"
        _graph, canvas = make_canvas()
        assert isinstance(canvas._viewport, _RasterViewport)
        canvas.close()
    finally:
        if previous is None:
            os.environ.pop("UIKIT_BLUEPRINT_BACKEND", None)
        else:
            os.environ["UIKIT_BLUEPRINT_BACKEND"] = previous
        pump()


@check("Canvas 不可用时尝试完整 RHI 视口，两级初始化失败保留软件节点")
def _():
    from InstructionX_UIKit.blueprint.viewport import _RasterViewport
    with patch("InstructionX_UIKit.blueprint.canvas_viewport.CanvasBlueprintViewport",
               side_effect=ImportError("模拟缺少 Canvas 模块")):
        canvas = BlueprintCanvas(BlueprintGraph())
        assert canvas._viewport.active_backend() == "rhi"
        assert "Canvas" in canvas._backend_fallback_reason
        canvas.close()
        canvas.deleteLater()
        with patch("InstructionX_UIKit.blueprint.rhi_viewport.create_rhi_viewport",
                   side_effect=RuntimeError("模拟设备不可用")):
            graph, canvas = make_canvas()
            assert isinstance(canvas._viewport, _RasterViewport)
            assert "设备不可用" in canvas._backend_fallback_reason
            assert not canvas.node_widget("a").uses_proxy()
            assert not canvas.grab().isNull() and len(graph.edges()) == 1
            canvas.close()
            canvas.deleteLater()
    pump(60)


@check("重复设备故障中止未提交的位移，迁移原节点、遮罩、引脚和正文后可拖动撤销")
def _():
    from demo.pages.blueprint import BlueprintDemoPage
    from InstructionX_UIKit.blueprint.viewport import _RasterViewport
    from tests.perf.qt_frame_probe import position_window
    page = BlueprintDemoPage()
    page.setAttribute(Qt.WA_ShowWithoutActivating)
    page.setWindowFlag(Qt.WindowTransparentForInput)
    position_window(page, app.primaryScreen(), 1280, 780)
    page.show()
    pump()
    try:
        canvas = page.canvas
        node_id = page.preset_ids[3]
        canvas.set_zoom(1)
        canvas.center_on(node_id)
        pump()
        node = canvas.node_widget(node_id)
        body = node._body
        assert body is not None and body.isVisible()
        initial = QPointF(node.node.pos)
        handles = node._handles.copy()
        assert handles
        old = canvas._viewport
        point = QPointF(node.pos()) + QPointF(36, 14)
        canvas._node_press(node, point, Qt.NoModifier)
        canvas._drag_to(point + QPointF(25, 35))
        assert node.node.pos != initial
        node.setMask(QRegion(QRect(1, 1, 10, 10)))
        node._canvas_clipped = True
        old.renderFailed.emit()
        old.renderFailed.emit()
        assert canvas._viewport is old
        pump(120)
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        assert not isValid(old) and isinstance(canvas._viewport, _RasterViewport)
        assert len(canvas.findChildren(_RasterViewport)) == 1
        assert canvas._drag is None and canvas.selected_nodes() == [node_id]
        assert node.node.pos == initial and canvas.node_widget(node_id) is node
        assert node.parentWidget() is canvas._viewport and node.mask().isEmpty()
        assert node.isVisible() and node._body is body and body.isVisible()
        assert all(handle is node._handles[key] for key, handle in handles.items())
        assert not any(w.uses_proxy() for w in canvas._node_widgets.values())
        before = canvas.grab().toImage()
        QTest.mousePress(node, Qt.LeftButton, Qt.NoModifier, QPoint(36, 14))
        QTest.mouseRelease(node, Qt.LeftButton, Qt.NoModifier, QPoint(66, 54))
        pump(60)
        assert node.node.pos == initial + QPointF(30, 40)
        assert before != canvas.grab().toImage()
        assert page.graph.undo() and node.node.pos == initial
    finally:
        page.close()
        page.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not isValid(node) and not isValid(body)


@check("隐藏中切换到软件绘制不重启运行指示器，再次显示时恢复")
def _():
    from InstructionX_UIKit.blueprint.viewport import _RasterViewport
    graph, canvas = make_canvas()
    try:
        node = canvas.node_widget("a")
        graph.node("a").set_status("running")
        assert node._pulse_timer.isActive()
        old = canvas._viewport
        canvas.hide()
        old.renderFailed.emit()
        pump(80)
        assert isinstance(canvas._viewport, _RasterViewport)
        assert not node._pulse_timer.isActive() and not canvas._ui_active
        canvas.show()
        pump(80)
        assert node.isVisible() and node._pulse_timer.isActive() and canvas._ui_active
    finally:
        canvas.close()
        canvas.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


if __name__ == "__main__":
    if _SKIPPED:
        print(f"仅检查测试客户区，另有 {len(_SKIPPED)} 项需前台验收")
    app.quit()
    raise SystemExit(1 if _FAILURES else 0)
