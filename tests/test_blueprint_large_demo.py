# -*- coding: utf-8 -*-
"""蓝图 Demo 大图基准回归。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from demo.pages.blueprint import (
    BlueprintDemoPage,
    LARGE_GRAPH_EDGE_COUNT,
    LARGE_GRAPH_NODE_COUNT,
)


def check_gesture_visibility():
    """控件跨预取边界、模型编辑、撤销与中途停用均按实际矩形核对。"""
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph)
    canvas.resize(820, 550)
    canvas._viewport.supports_node_proxy = True
    for index in range(165):
        node = BlueprintNode("sample", "节点", node_id=str(index))
        node.pos = QPointF(index % 15 * 180, index // 15 * 90)
        graph.add_node(node)

    def check_visible():
        rect = canvas._visible_scene_rect()
        for node in graph.nodes():
            widget = canvas.node_widget(node.id)
            expected = rect.intersects(QRectF(node.pos, node.size))
            assert widget.isHidden() != expected, node.id

    try:
        for live in (True, False):
            canvas._viewport.live_node_children = live
            canvas._offset = QPointF()
            canvas._zoom = 1.0
            canvas._update_view()
            for step in range(38):
                canvas._offset -= QPointF(28.5, 19.2)
                if step == 6:
                    graph.remove_node("17")
                elif step == 8:
                    assert graph.undo()
                    graph.node("130").pos = QPointF(400, 300)
                    graph.node("130").changed.emit()
                elif step == 12:
                    graph.node("38").set_status("running")
                elif step == 19:
                    canvas.resize(640, 480)
                    canvas._zoom = 0.54
                    canvas._update_node_visibility()
                elif step == 25:
                    graph.node("38").set_status("done")
                canvas._view_changed(gesture=True)
                check_visible()
            assert canvas._gesture_visible_ids is not None
            if live:
                canvas.on_ui_deactivated()
            else:
                canvas._settle_view_gesture()
            assert canvas._gesture_visible_ids is None
            check_visible()
            for node in graph.nodes():
                point = canvas.scene_to_view(node.pos)
                assert canvas.node_widget(node.id).pos() == point.toPoint()
            canvas.on_ui_activated()
    finally:
        canvas.close()
        canvas.deleteLater()
    print("[通过] 两种代理手势均仅显示与预取范围相交的节点并恢复几何")


def check_fractional_positions():
    """节点体和输入热区跟随浮点绘制位置，手势期间和结束时均与 Qt 取整一致。"""
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph)
    canvas.resize(640, 430)
    canvas._viewport.live_node_children = True
    canvas._viewport.supports_node_proxy = True
    node = BlueprintNode("sample", "半像素", node_id="floating")
    node.pos = QPointF(-12.75, 78.5)
    node.add_input("in")
    graph.add_node(node)
    widget = canvas.node_widget(node.id)
    initial = QPointF(node.pos)
    graph.clear_history()

    def check(expected):
        assert node.pos == expected
        view = canvas.scene_to_view(expected)
        assert widget.pos() == view.toPoint(), (view, widget.pos(), view.toPoint())
        assert canvas._spatial_index.rect(node.id) == QRectF(expected, node.size)

    try:
        check(initial)
        for zoom in (1.0, 0.5, 1.25):
            canvas.set_zoom(zoom)
            canvas._offset = QPointF(-19.5, 0.75)
            canvas._update_view()
            check(initial)
            start = QPointF(32, 43)
            for cancel in (True, False):
                assert canvas._begin_node_drag(start, [node.id])
                delta = QPointF(80, 25)
                canvas._drag_to(start + delta)
                check(initial + delta / zoom)
                if cancel:
                    canvas._cancel_drag()
                    check(initial)
                    assert not graph.can_undo()
                else:
                    release = QPointF(95, 20)
                    canvas._end_drag(start + release)
                    check(initial + release / zoom)
                    assert graph.undo() and not graph.can_undo()
                    check(initial)
    finally:
        canvas.close()
        canvas.deleteLater()
    print("[通过] 分数位置的初次布局、拖动、取消、松手和撤销保持几何一致")


def check_view_indices():
    """视图平移缩放不改写未变的索引，原地移动仍维护全部关联边。"""
    graph = BlueprintGraph()
    for i in range(90):
        node = BlueprintNode("sample", str(i), node_id=str(i))
        node.pos = QPointF(i % 10 * 223, i // 10 * 126)
        node.add_input("in")
        node.add_output("out")
        graph.add_node(node)
        if i:
            graph.add_edge(str(i - 1), "out", str(i), "in")
    canvas = BlueprintCanvas(graph)
    canvas.resize(720, 550)
    canvas._viewport.supports_node_proxy = True
    canvas._viewport.live_node_children = True

    def validate():
        area = canvas._visible_scene_rect()
        for widget in canvas._node_widgets.values():
            point = canvas.scene_to_view(widget.node.pos)
            assert widget.pos() == point.toPoint()
            rect = QRectF(widget.node.pos, widget.node.size)
            assert rect == canvas._spatial_index.rect(widget.node.id)
            assert widget.isHidden() != area.intersects(rect)
        for edge in canvas._edge_widgets.values():
            assert canvas._edge_spatial_index.rect(edge.edge.id) == edge.bounding_rect()

    nodes, edges = [], []
    update_node = canvas._spatial_index.update
    update_edge = canvas._edge_spatial_index.update

    def record_node(key, bounds):
        nodes.append(key)
        update_node(key, bounds)

    def record_edge(key, bounds):
        edges.append(key)
        update_edge(key, bounds)

    try:
        canvas._spatial_index.update = record_node
        canvas._edge_spatial_index.update = record_edge
        for i in range(15):
            canvas._offset = QPointF(-13.1 * i, -40.25 * i)
            canvas._zoom = 0.25 + i * 0.07
            canvas._view_changed(gesture=True)
            canvas._settle_view_gesture()
            validate()
        assert not nodes and not edges
        graph.node("12").pos.setX(99)
        graph.node("12").pos.setY(580)
        canvas._update_view()
        validate()
        assert nodes == ["12"] and len(edges) == 2
        assert set(edges) == {edge.id for edge in graph.edges_of("12")}
        graph.node("12").set_title("很长的内容" * 12)
        validate()
    finally:
        del canvas._spatial_index.update, canvas._edge_spatial_index.update
        canvas.close()
        canvas.deleteLater()
    print("[通过] 视图收尾未改写静止索引，原地移动与改名更新关联边")


def check_view_batches():
    """空图、非法参数、结构变化与迭代中销毁。"""
    from PySide6.QtCore import QCoreApplication, QEvent

    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph)
    canvas.resize(740, 520)
    assert not list(canvas.iter_prepare_view())
    for invalid in (0, -1, 2.5, True, "1", None):
        try:
            canvas.iter_prepare_view(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(invalid)
    for i in range(4):
        node = BlueprintNode("sample", str(i), node_id=str(i))
        node.pos = QPointF(20 + i * 220 if i < 3 else 4000, 80)
        node.add_output("o")
        graph.add_node(node)
    graph.clear_history()
    pending = canvas.iter_prepare_view(1)
    assert next(pending) == ("nodes", 1, 3)
    assert canvas.node_widget("0")._handles_ready
    assert not canvas.node_widget("1")._handles_ready
    graph.remove_node("2")
    assert not list(pending) and graph.undo()
    assert list(canvas.iter_prepare_view(5)) == [("nodes", 3, 3)]
    assert not canvas.node_widget("3")._handles_ready
    pending = canvas.iter_prepare_view(1)
    assert next(pending) == ("nodes", 1, 3)
    canvas.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not list(pending)
    print("[通过] 按批准备视野内节点，不提前创建远处引脚，图变化与销毁安全退出")


def check_graph_buttons(page):
    """真实按钮走分批路径，切页、调整尺寸和取消均不暴露半成品。"""
    from time import perf_counter

    from tests.perf.qt_window_check import checked_callbacks

    def wait_for(condition):
        deadline = perf_counter() + 15
        while not condition() and perf_counter() < deadline:
            QTest.qWait(4)
        assert condition(), page._graph_progress.text()

    def building():
        assert page._graph_steps is not None
        assert page._graph_progress.isVisible() and page.canvas.isHidden()
        assert not any(control.isEnabled() for control in (
            page.undo_button, page.redo_button, page.save_button,
            page.run_button, page.load_button, page.large_graph_button, page.panel))

    def settled(nodes, edges):
        wait_for(lambda: page._graph_steps is None)
        assert len(page.graph.nodes()) == nodes and len(page.graph.edges()) == edges
        assert page.canvas.isVisible() and page._graph_progress.isHidden()
        assert not page._graph_timer.isActive()
        assert not page.graph.can_undo() and not page.graph.can_redo()
        assert not page.undo_button.isEnabled() and not page.redo_button.isEnabled()
        assert all(control.isEnabled() for control in (
            page.restore_preset_button, page.large_graph_button, page.save_button,
            page.load_button, page.run_button, page.panel))
        assert not page.canvas.selected_nodes()

    with checked_callbacks():
        page.run_all()
        page.large_graph_button.click()
        building()
        assert not page._timer.isActive() and page.restore_preset_button.isEnabled()
        wait_for(lambda: page.graph.node("demo-large-node-0") is not None)
        building()
        page._show_section(1)
        before = page.graph.revision
        QTest.qWait(50)
        assert not page._graph_timer.isActive() and page.graph.revision == before
        page._show_section(0)
        wait_for(lambda: page.graph.revision != before)
        page.hide()
        before = page.graph.revision
        QTest.qWait(50)
        assert not page._graph_timer.isActive() and page.graph.revision == before
        page.resize(1400, 900)
        page.show()
        settled(LARGE_GRAPH_NODE_COUNT, LARGE_GRAPH_EDGE_COUNT)
        first = page.graph.nodes()[0]
        last = page.graph.nodes()[-1]
        bounds = QRectF(first.pos, first.size).united(QRectF(last.pos, last.size))
        assert (page.canvas.scene_to_view(bounds.center())
                - QRectF(page.canvas.rect()).center()).manhattanLength() < 1.0
        assert "1000" in page.status_label.text()
        page.restore_preset_button.click()
        building()
        assert not page.restore_preset_button.isEnabled()
        settled(6, 9)

        page.large_graph_button.click()
        wait_for(lambda: page.graph.node("demo-large-node-0") is not None)
        page.restore_preset_button.click()
        settled(6, 9)
        assert all(page.graph.node(key) is not None for key in page.preset_ids)
        page.large_graph_button.click()
        wait_for(lambda: page.graph.node("demo-large-node-0") is not None)
        page.restore_preset()
        assert page._graph_steps is None
        settled(6, 9)
        QTest.qWait(40)
        assert len(page.graph.nodes()) == 6
        page.canvas.setUpdatesEnabled(False)
        try:
            page.large_graph_button.click()
            page.restore_preset_button.click()
            settled(6, 9)
            assert not page.canvas.updatesEnabled(), "宿主已关闭刷新时不能代为开启"
        finally:
            page.canvas.setUpdatesEnabled(True)
    print("[通过] 大图按钮分批生成，切页、隐藏、调整尺寸、恢复和同步接管")


def main() -> int:
    app = QApplication.instance() or QApplication([])
    check_fractional_positions()
    check_gesture_visibility()
    check_view_indices()
    check_view_batches()
    page = BlueprintDemoPage()
    page.resize(1280, 800)
    page.show()
    app.processEvents()

    page.build_large_graph()
    app.processEvents()
    assert len(page.graph.nodes()) == LARGE_GRAPH_NODE_COUNT
    assert len(page.graph.edges()) == LARGE_GRAPH_EDGE_COUNT
    nodes = page.graph.nodes()
    for index, node in enumerate(nodes):
        widget = page.canvas.node_widget(node.id)
        assert widget._spinner is None and widget._pulse_timer is None
        assert node.accent == "primary"
        if index >= 20:
            above = nodes[index - 20]
            assert node.pos.y() > above.pos.y() + above.size.height(), index
        if index % 20:
            left = nodes[index - 1]
            assert node.pos.x() > left.pos.x() + left.size.width(), index
    assert page.status_label.text() == (
        f"已构建大图基准（{LARGE_GRAPH_NODE_COUNT} 节点 / "
        f"{LARGE_GRAPH_EDGE_COUNT} 边）"
    )
    page.node_search.setText("demo-large-node-998")
    page.find_button.click()
    assert page.canvas.selected_nodes() == ["demo-large-node-998"]
    assert page.canvas.rect().contains(page.canvas.node_widget("demo-large-node-998").geometry())

    canvas = page.canvas
    widget = canvas.node_widget("demo-large-node-998")
    pin = widget.pin_widget("in-1")
    calls = []
    arrange = widget._arrange_children

    def count_arrangements():
        calls.append(widget._scale)
        arrange()

    widget._arrange_children = count_arrangements
    bounds = pin.geometry()
    initial = QPointF(canvas._offset)
    try:
        QTest.mousePress(canvas._viewport, Qt.MiddleButton, pos=QPoint(10, 20))
        QTest.mouseMove(canvas._viewport, QPoint(24, 32))
        QTest.mouseRelease(canvas._viewport, Qt.MiddleButton, pos=QPoint(42, 48))
        assert canvas._offset == initial + QPointF(32, 28)
        assert not calls and pin.geometry() == bounds
        origin = canvas.scene_to_view(widget.node.pos)
        assert widget.pos() == origin.toPoint()
        canvas.set_zoom(1.0)
        assert calls and pin.geometry() != bounds
        calls.clear()
        widget.node.add_input("later", "新引脚", "any")
        assert calls and widget.pin_widget("later") is not None
        assert widget.pin_widget("later").y() > pin.y()
    finally:
        widget._arrange_children = arrange

    page.restore_preset()
    app.processEvents()
    assert len(page.graph.nodes()) == 6
    assert len(page.graph.edges()) == 9
    assert page.status_label.text() == "已恢复示例图（6 节点 / 9 边）"
    check_graph_buttons(page)
    page.close()
    print("[通过] 蓝图 Demo 提供 1000 节点 / 5000 连线大图基准")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
