# -*- coding: utf-8 -*-
"""主 Demo 默认 Canvas 的拖动中间帧、连线、松手与撤销。"""

import argparse
import os
from pathlib import Path
import sys
from time import perf_counter

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 蓝图拖动中间帧需使用真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from demo.main_window import MainWindow
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import activate_window, checked_callbacks
from tests.perf.qt_workspace import passive


def send_mouse(canvas, target, kind, point):
    """每次按画布局部位置换算目标坐标，不依赖节点控件是否延迟落位。"""
    event = QMouseEvent(
        kind, QPointF(target.mapFrom(canvas, point)), QPointF(canvas.mapToGlobal(point)),
        Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
        Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton, Qt.NoModifier,
    )
    QApplication.sendEvent(target, event)


def capture(canvas, name=None):
    """从系统客户区提取画布像素，避免 grab 主动刷新场景掩盖拖动失效。"""
    window = canvas.window()
    if window.test_client_only:
        image = read_window_client(window)
    elif sys.platform == "win32":
        from tests.perf.native_screen import grab_native_window
        image = grab_native_window(window)
    else:
        point = window.mapToGlobal(QPoint())
        image = window.screen().grabWindow(0, point.x(), point.y(),
                                           window.width(), window.height()).toImage()
    assert not image.isNull(), "真实窗口截图失败"
    origin = canvas.mapTo(window, QPoint())
    scale = image.width() / window.width()
    cropped = image.copy(round(origin.x() * scale), round(origin.y() * scale),
                         round(canvas.width() * scale), round(canvas.height() * scale))
    if name is not None:
        directory = Path(__file__).resolve().parent / "shots"
        directory.mkdir(exist_ok=True)
        source = "client_" if window.test_client_only else ""
        assert cropped.save(str(directory / f"blueprint_drag_{source}{name}.png"))
    rgba = cropped.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(rgba.constBits(), np.uint8).reshape(
        rgba.height(), rgba.width(), 4,
    )[:, :, :3].copy(), scale


def header_pixels(image, scale, origin, accent):
    """计数标题栏内的强调色像素，容纳文字、描边和分数 DPR。"""
    x = round((origin.x() + 10) * scale)
    y = round((origin.y() + 5) * scale)
    patch = image[y:y + round(14 * scale), x:x + round(110 * scale)]
    assert patch.size
    return np.mean(np.max(np.abs(patch.astype(int) - accent), axis=2) < 8)


def body_ink(image, scale, origin, widget):
    """自定义节点体不能只剩空白外框，统计标题及正文的对比像素。"""
    rect = widget._body.geometry().translated(origin)
    area = image[round((rect.top() + 3) * scale):round((rect.bottom() - 3) * scale),
                 round((rect.left() + 3) * scale):round((rect.right() - 3) * scale)]
    assert area.size
    background = np.median(area, axis=(0, 1))
    return np.mean(np.max(np.abs(area.astype(float) - background), axis=2) > 45)


def verify_step(canvas, target, at, previous, accent, initial_ink):
    """比较移动前后不重叠的标题左侧，排除同色旧帧和只移动热区。"""
    until = perf_counter() + 0.5
    while True:
        QTest.qWait(18)
        image, scale = capture(canvas)
        x = round((previous.x() + 5) * scale)
        y = round((previous.y() + 6) * scale)
        strip = image[y:y + round(11 * scale), x:x + round(10 * scale)]
        old = np.mean(np.max(np.abs(strip.astype(int) - accent), axis=2) < 8)
        current = header_pixels(image, scale, at, accent)
        if old < 0.1 and current > 0.4:
            if initial_ink is None or body_ink(image, scale, at, target) > initial_ink * 0.75:
                return
        if perf_counter() >= until:
            raise AssertionError(f"未见标题或节点体移动到 {at}，原位置 {old}，新位置 {current}")


def check_drag(page, index):
    canvas = page.canvas
    viewport = canvas._viewport
    graph = page.graph
    node_id = page.preset_ids[index]
    target = canvas.node_widget(node_id)
    node = graph.node(node_id)
    canvas.center_on(node_id)
    graph.clear_history()
    QTest.qWait(150)
    start = QPointF(node.pos)
    origin = target.pos()
    accent = target.accent_color().getRgb()[:3]
    press = origin + QPoint(44, 12)
    moved = []
    connection = canvas.node_moved.connect(lambda nid, pos: moved.append((nid, pos)))
    send_mouse(canvas, target, QEvent.MouseButtonPress, press)
    QTest.qWait(120)
    initial_ink = None
    if target._body is not None:
        initial_image, scale = capture(canvas, f"{index}_before")
        initial_ink = body_ink(initial_image, scale, origin, target)
        assert initial_ink > 0.01
    old_key = viewport._scene_key
    submitted = []
    def on_frame():
        translations = tuple(c[1] for c in viewport._component_scene.commands
                             if c[0] == "translate")
        submitted.append((perf_counter(), viewport._scene_key, translations))

    frames = viewport.frameSubmitted.connect(on_frame)
    timings = []
    previous_origin = origin
    try:
        for step in range(1, 9):
            offset = QPoint(20 * step, -3 * step)
            previous = len(submitted)
            started = perf_counter()
            send_mouse(canvas, target, QEvent.MouseMove, press + offset)
            expected = canvas.scene_to_view(start) + QPointF(offset)
            while perf_counter() - started < 0.25:
                QApplication.processEvents()
                matched = next((stamp for stamp, key, positions in submitted[previous:]
                                if key != old_key and expected in positions), None)
                if matched is not None:
                    break
                QTest.qWait(1)
            else:
                raise AssertionError(f"拖动第 {step} 步未出现坐标 {expected}")
            timings.append((matched - started) * 1000)
            assert canvas.scene_to_view(node.pos) == expected
            assert target.pos() == expected.toPoint(), (step, target.pos(), expected, canvas.zoom())
            assert target.updatesEnabled() == (target._body is not None)
            for pin in node.inputs + node.outputs:
                handle = target.pin_widget(pin.id, pin.direction)
                # 引脚圆心在边界上，Qt 只把父控件内的半个热区用于命中。
                hit = handle.geometry().intersected(target.rect()).center()
                pos = target.mapTo(canvas, hit)
                assert canvas.childAt(pos) is handle, (pin.id, pos, canvas.childAt(pos))
                center = handle.mapTo(canvas, handle.rect().center())
                assert (canvas.scene_to_view(handle.scene_center()) - QPointF(center)).manhattanLength() <= 3
            if target._body is not None:
                assert target._body.isVisible() and target._body.updatesEnabled()
            assert not moved and not graph.can_undo()
            old_key = viewport._scene_key
            for edge in graph.edges_of(node_id):
                edge_view = canvas._edge_widgets[edge.id]
                assert edge_view._p1 == edge_view.source_pos()
                assert edge_view._p2 == edge_view.target_pos()
            verify_step(canvas, target, origin + offset, previous_origin, accent, initial_ink)
            previous_origin = origin + offset
        QTest.qWait(60)
        image, scale = capture(canvas, f"{index}_moving")
        assert header_pixels(image, scale, origin + offset, accent) > 0.4
        assert header_pixels(image, scale, origin, accent) < 0.1
        if target._body is not None:
            assert body_ink(image, scale, origin + offset, target) > initial_ink * 0.75
        release = offset + QPoint(7, 5)
        send_mouse(canvas, target, QEvent.MouseButtonRelease, press + release)
        QTest.qWait(85)
        final = start + QPointF(release) / canvas.zoom()
        assert node.pos == final and moved == [(node_id, final)], (node.pos, moved)
        assert target.pos() == origin + release and target.updatesEnabled()
        image, scale = capture(canvas, f"{index}_released")
        assert header_pixels(image, scale, origin + release, accent) > 0.4
        if target._body is not None:
            assert body_ink(image, scale, origin + release, target) > initial_ink * 0.75
        assert graph.undo() and not graph.can_undo() and node.pos == start
        assert graph.redo() and node.pos == final
        print(f"[通过] {node.type_name} 拖动 8 个中间位置与最终像素、边、撤销，"
              f"事件至提交中位数 {np.median(timings):.2f} 毫秒，最大 {max(timings):.2f} 毫秒")
    finally:
        canvas.disconnect(connection)
        viewport.disconnect(frames)


def check_overlap(page):
    """正文、画布绘制与命中控件的叠放顺序应一致，撤销后恢复遮挡。"""
    canvas = page.canvas
    viewport = canvas._viewport
    custom = canvas.node_widget(page.preset_ids[3])
    normal = canvas.node_widget(page.preset_ids[4])
    for top, bottom in ((custom, normal), (normal, custom)):
        canvas.center_on(bottom.node.id)
        QTest.qWait(110)
        press = top.pos() + QPoint(38, 12)
        dest = bottom.pos() + QPoint(24, 12)
        send_mouse(canvas, top, QEvent.MouseButtonPress, press)
        send_mouse(canvas, top, QEvent.MouseMove, dest)
        QTest.qWait(120)
        assert viewport.childAt(dest) is top
        commands = viewport._canvas_renderer._component_scene.commands
        assert [c[1] for c in commands if c[0] == "translate"][-1] == canvas.scene_to_view(
            top.node.pos)
        image, scale = capture(canvas, f"{top.node.type_name}_overlap")
        assert header_pixels(image, scale, top.pos(), top.accent_color().getRgb()[:3]) > 0.4
        if top is custom:
            assert custom.mask().isEmpty()
            assert body_ink(image, scale, top.pos(), top) > 0.01
        else:
            assert not custom.mask().isEmpty()
            assert not custom.mask().contains(QPoint(40, 95))
            assert custom.mask().contains(QPoint(40, custom.height() - 8))
        send_mouse(canvas, top, QEvent.MouseButtonRelease, dest)
        assert page.graph.undo()
        QTest.qWait(110)
        assert custom.mask().isEmpty()
    print("[通过] 普通节点与自定义节点双向遮挡、输入层级和撤销")


def check_graph_switch(page, large):
    """核对重显后的第一次提交及稳定客户区，禁止旧图先提交再更新。"""
    from InstructionX_UIKit.blueprint.node_widget import TITLE_H

    canvas = page.canvas
    viewport = canvas._viewport
    button = page.large_graph_button if large else page.restore_preset_button
    revision = page.graph.revision
    submitted = []

    def observe():
        scene = viewport._canvas_renderer._component_scene
        submitted.append((scene.key.revision if scene else None, page.graph.revision))

    connection = viewport.frameSubmitted.connect(observe)
    try:
        button.click()
        assert canvas.isHidden() and page._graph_steps is not None
        deadline = perf_counter() + 15
        while (not submitted or page._graph_steps is not None) and perf_counter() < deadline:
            QTest.qWait(2)
        assert page._graph_steps is None and canvas.updatesEnabled()
        current = page.graph.revision
        assert current > revision
        assert submitted and all(actual == model == current for actual, model in submitted), submitted
        if sys.platform == "win32" and canvas.window().test_client_only:
            # Qt 刚提交时，PrintWindow 可能仍读取到上一次的桌面合成结果。
            # 只等本进程已提交的画面，不处理 Qt 事件，也不允许后续提交替代首帧。
            import ctypes

            flush = ctypes.WinDLL("dwmapi").DwmFlush
            flush.argtypes = []
            flush.restype = ctypes.c_long
            count = len(submitted)
            result = flush()
            assert result == 0, f"等待桌面合成失败，HRESULT={result:#x}"
            assert len(submitted) == count, "等待桌面合成期间发生了额外的 Qt 提交"
    finally:
        viewport.disconnect(connection)
    assert len(page.graph.nodes()) == (1000 if large else 6)
    assert len(page.graph.edges()) == (5000 if large else 9)
    scale = canvas.zoom()
    for label in ("首次提交后", "稳定后"):
        if label == "稳定后":
            QTest.qWait(200)
        image, dpr = capture(canvas)
        hits = []
        for node in page.graph.nodes():
            origin = canvas.scene_to_view(node.pos)
            x, y = origin.x(), origin.y()
            width, height = node.size.width() * scale, TITLE_H * scale
            if x < 0 or y < 0 or x + width > canvas.width() or y + height > canvas.height():
                continue
            color = canvas.node_widget(node.id).accent_color().getRgb()[:3]
            stripe = image[round((y + height * 0.24) * dpr):round((y + height * 0.76) * dpr),
                           round((x + width * 0.08) * dpr):round((x + width * 0.92) * dpr)]
            assert stripe.size, node.id
            ratio = np.mean(np.max(np.abs(stripe.astype(int) - color), axis=2) < 12)
            assert ratio > 0.3, (label, node.id, ratio, (x, y, width, height))
            hits.append(node.id)
        assert len(hits) >= (45 if large else 6), (large, label, len(hits))
        print(f"[通过] {'大图' if large else '示例图'}{label}，"
              f"{len(hits)} 个完整可见标题均在预期位置，修订号 {current}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", action="store_true",
                        help="不置前，仅检查测试窗口客户区，不代表桌面最终呈现")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.test_client_only = args.client
    if args.client:
        passive(window)
        print("定向 Qt 输入，仅检查测试窗口的客户区")
    window.resize(1440, 900)
    window.show()
    window.navigate("blueprint")
    try:
        # 首次初始化桌面与画布的时间不计入后续各个拖动帧的等待上限。
        assert QTest.qWaitForWindowExposed(window, 5000), "蓝图测试窗口未实际显示"
        QTest.qWait(600)
        if args.client:
            assert window.windowHandle().isExposed()
        else:
            assert activate_window(window)
        page = window._page_cache["blueprint"]
        assert page.canvas._viewport.active_backend() == "canvas-widget"
        check_drag(page, 1)
        check_drag(page, 3)
        page.restore_preset()
        QTest.qWait(170)
        check_overlap(page)
        if args.client:
            check_graph_switch(page, True)
            check_graph_switch(page, False)
    finally:
        window.close()
        QTest.qWait(60)
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        result = main()
    raise SystemExit(result)
