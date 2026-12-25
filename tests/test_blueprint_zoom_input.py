# -*- coding: utf-8 -*-
"""真实 Qt 窗口在缩放后立即拖动、拖线和点空白时按已绘制坐标命中。"""

import os
from pathlib import Path
import sys

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 原生窗口命中回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


class RaiseProbe(QObject):
    """记录真实控件层级变化时的刷新开关，不吞掉输入或重绘事件。"""

    def __init__(self, widget):
        super().__init__(widget)
        self.states = []
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ZOrderChange:
            self.states.append(obj.updatesEnabled())
        return False


def exercise(screen, backend):
    os.environ["UIKIT_BLUEPRINT_BACKEND"] = backend
    window = QWidget()
    passive(window)
    graph = BlueprintGraph()
    canvas = BlueprintCanvas(graph, parent=window)
    canvas.setGeometry(35, 54, 980, 550)
    for key, position in (("first", (550, 120)), ("next", (720, 120)), ("other", (280, 310))):
        node = BlueprintNode("test", key, node_id=key)
        node.pos = QPointF(*position)
        node.add_input("i", "输入")
        node.add_output("o", "输出")
        graph.add_node(node)
    graph.clear_history()
    view = canvas._viewport
    try:
        progress = list(canvas.iter_prepare_view(2))
        assert progress == [("nodes", 2, 3), ("nodes", 3, 3)], progress
        assert not graph.can_undo() and not canvas.isVisible()
        for widget in canvas._node_widgets.values():
            assert widget._handles_ready and not widget.isVisible()
        expose(window, screen, 1060, 662)
        QTest.qWait(160)
        if backend == "raster":
            assert not view.supports_node_proxy
        else:
            assert view.active_backend() == ("rhi" if backend == "rhi" else "canvas-widget")
        # 通过原生窗口让 Qt 自己选子控件，不能预先把事件发给期望的节点。
        handle = view._view if backend == "rhi" else window.windowHandle()

        def mouse(kind, point, modifiers=Qt.NoModifier):
            # QQuickView 在小数 DPR 屏幕上单独对齐原生窗口。按最终承载画面
            # 的窗口换算，避免跨两次全局整数坐标映射造成边界偏移。
            local = point if backend == "rhi" else canvas.mapTo(window, point)
            global_pos = handle.mapToGlobal(local)
            event = QMouseEvent(
                kind, QPointF(local), QPointF(global_pos),
                Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton,
                modifiers)
            QApplication.sendEvent(handle, event)

        def zoom(delta):
            anchor = QPointF(100, 100)
            wheel = QWheelEvent(anchor, canvas.mapToGlobal(anchor), QPoint(), QPoint(0, delta),
                                Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
            QApplication.sendEvent(handle if backend == "rhi" else view, wheel)
            assert wheel.isAccepted() and canvas._zooming
            assert canvas._gesture_deferred == view.supports_node_proxy

        check_pin_dots(canvas, mouse)
        first, adjacent = graph.node("first"), graph.node("next")
        start, other = QPointF(first.pos), QPointF(adjacent.pos)
        zoom(120)
        zoom(120)
        press = canvas.scene_to_view(start) + QPointF(44, 12)
        widget = canvas.node_widget("first")
        probe = RaiseProbe(widget)
        mouse(QEvent.MouseButtonPress, press)
        assert canvas._drag and tuple(canvas._drag[1]) == ("first",)
        assert canvas._zoom_window is None and not canvas._gesture_deferred
        assert (canvas._drag[0] - press).manhattanLength() < 1e-6
        # 两轴各自取整会把不到两个逻辑像素的轻微晃动误判为拖动。
        jitter = press + QPointF(1.1, 0.6)
        mouse(QEvent.MouseMove, jitter)
        assert not canvas._drag_moved and first.pos == start
        mouse(QEvent.MouseButtonRelease, jitter)
        assert not graph.can_undo() and first.pos == start
        assert not probe.states and widget.updatesEnabled()

        mouse(QEvent.MouseButtonPress, press)
        delta = QPointF(13.4, 6.8)
        mouse(QEvent.MouseMove, press + delta)
        assert (first.pos - start - delta / canvas.zoom()).manhattanLength() < 1e-6
        assert probe.states == [backend != "canvas"], (backend, probe.states)
        widget.removeEventFilter(probe)
        assert widget.updatesEnabled() == (backend != "canvas")
        # 松手在最后一次移动之后反向越过按下点，只记录一条撤销。
        final = QPointF(15.8, -9.4)
        mouse(QEvent.MouseButtonRelease, press + final)
        assert adjacent.pos == other
        assert widget.updatesEnabled()
        assert (first.pos - start - final / canvas.zoom()).manhattanLength() < 1e-6
        assert graph.undo() and first.pos == start and not graph.can_undo()
        if backend == "canvas":
            check_drag_updates(canvas, widget, mouse, press)

        zoom(-240)
        old = QPointF(canvas.node_widget("next").node.size.width() + other.x(), 135)
        mouse(QEvent.MouseButtonPress, old)
        assert canvas._drag is None and canvas._band is not None
        mouse(QEvent.MouseButtonRelease, old)
        assert not canvas.selected_nodes()

        zoom(240)
        source = canvas.scene_to_view(canvas.pin_scene_pos("first", "o")) + QPointF(4, 0)
        target = canvas.scene_to_view(canvas.pin_scene_pos("other", "i")) + QPointF(3, 0)
        mouse(QEvent.MouseButtonPress, source)
        assert canvas._wire_src and canvas._wire_src[0] == "first"
        mouse(QEvent.MouseMove, target)
        assert canvas._wire_target and canvas._wire_target[0] == "other"
        mouse(QEvent.MouseButtonRelease, target)
        assert len(graph.edges()) == 1
        assert graph.undo() and not graph.edges()

        zoom(-120)
        QTest.qWait(230)
        assert canvas._zoom_window is None and not canvas._zooming
        zoom(120)
        canvas.hide()
        assert canvas._zoom_window is None and not canvas._zoom_settle.isActive()
        assert not canvas._gesture_deferred
        print(f"[通过] {backend} DPR {window.devicePixelRatioF()} 缩放后立即拖动、"
              "小数坐标、轻点阈值、引脚双侧、重叠、改接、撤销、超时及隐藏时清理")
    finally:
        dispose(window)


def check_pin_dots(canvas, mouse):
    """不指定命中控件，核对外侧可见圆点、既有边和节点层级。"""
    graph = canvas.graph
    for pin, sign in (("o", 1), ("i", -1)):
        center = canvas.scene_to_view(canvas.pin_scene_pos("other", pin))
        for dx in (-3, 0, 3, 6):
            point = center + QPointF(dx * sign, 0)
            mouse(QEvent.MouseButtonPress, point)
            if dx == 6:
                assert canvas._wire is None and canvas._band is not None
            else:
                assert canvas._wire_src and canvas._wire_src[0] == "other"
                assert canvas._wire_src[1].id == pin
                canvas._cancel_wire()
            mouse(QEvent.MouseButtonRelease, point)

    source = canvas.scene_to_view(canvas.pin_scene_pos("other", "o")) + QPointF(3, 0)
    target = canvas.scene_to_view(canvas.pin_scene_pos("first", "i")) - QPointF(3, 0)
    mouse(QEvent.MouseButtonPress, source)
    mouse(QEvent.MouseMove, target)
    mouse(QEvent.MouseButtonRelease, target)
    edge, = graph.edges()
    assert (edge.from_node, edge.to_node) == ("other", "first")
    mouse(QEvent.MouseButtonPress, target, Qt.ShiftModifier)
    assert canvas._wire_edge is edge
    replacement = canvas.scene_to_view(canvas.pin_scene_pos("next", "i")) - QPointF(3, 0)
    mouse(QEvent.MouseMove, replacement)
    mouse(QEvent.MouseButtonRelease, replacement)
    assert len(graph.edges()) == 1 and graph.edges()[0].to_node == "next"
    assert graph.undo() and graph.edges()[0].to_node == "first"
    assert graph.undo() and not graph.edges()

    # 后加的节点从下方盖住已有圆点，点击必须属于上层节点。
    cover = BlueprintNode("test", "遮挡", node_id="cover")
    cover.pos = canvas.view_to_scene(source) - QPointF(45, 40)
    cover.add_input("in", "输入")
    graph.add_node(cover)
    mouse(QEvent.MouseButtonPress, source)
    assert canvas._wire is None and "cover" in canvas._drag[1]
    mouse(QEvent.MouseButtonRelease, source)
    # 上层输入圆点落在原节点内部，实际接收鼠标的仍是下层 QWidget。
    above = canvas.scene_to_view(canvas.pin_scene_pos("cover", "in")) - QPointF(3, 0)
    mouse(QEvent.MouseButtonPress, above)
    assert canvas._wire_src and canvas._wire_src[0] == "cover"
    assert canvas._drag is None
    mouse(QEvent.MouseMove, source)
    assert canvas._wire_target and canvas._wire_target[0] == "other"
    mouse(QEvent.MouseButtonRelease, source)
    assert len(graph.edges()) == 1 and graph.edges()[0].to_node == "cover"
    graph.remove_node("cover")
    assert not graph.edges()
    graph.clear_history()


def check_drag_updates(canvas, widget, mouse, press):
    """不改变更新开关的归属，节点出现真实内容时立即恢复。"""
    start = QPointF(widget.node.pos)
    before = widget.pos()

    def start_drag():
        mouse(QEvent.MouseButtonPress, press)
        mouse(QEvent.MouseMove, press + QPointF(30, 12))
        assert widget.pos() == before + QPoint(30, 12)

    def cancel():
        canvas._cancel_drag()
        mouse(QEvent.MouseButtonRelease, press + QPointF(30, 12))
        assert widget.pos() == before and widget.node.pos == start
        assert not canvas.graph.can_undo()

    start_drag()
    assert not widget.updatesEnabled()
    cancel()
    assert widget.updatesEnabled()
    start_drag()
    widget.node.set_status("running")
    assert widget.updatesEnabled() and widget._spinner.isVisible()
    assert widget._spinner.updatesEnabled()
    cancel()
    start_drag()
    assert widget.updatesEnabled()
    cancel()
    widget.node.set_status("idle")
    widget.setUpdatesEnabled(False)
    start_drag()
    cancel()
    assert not widget.updatesEnabled()
    widget.setUpdatesEnabled(True)
    start_drag()
    assert not widget.updatesEnabled()
    label = QLabel("测试内容", widget)
    label.show()
    assert widget.updatesEnabled() and label.updatesEnabled()
    cancel()
    start_drag()
    assert widget.updatesEnabled()
    cancel()
    label.hide()
    label.deleteLater()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for mode in ("canvas", "raster", "rhi"):
            for screen in app.screens()[:2]:
                exercise(screen, mode)
