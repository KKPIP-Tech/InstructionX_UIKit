# -*- coding: utf-8 -*-
"""真实窗口回归：图表/蓝图默认直接 Canvas、首帧绘制与重复页面切换。"""

import os
import sys
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
    print("[跳过] 默认 Canvas 原生窗口回归仅在真实桌面运行")
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks, wait_for_scene  # noqa: E402
from tests._chart_startup import visit_chart_pages  # noqa: E402
from tests.perf.qt_workspace import dispose, passive  # noqa: E402
from tests.perf.native_screen import read_window_client  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QColor, QFontMetricsF, QImage  # noqa: E402
from PySide6.QtTest import QSignalSpy  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import T, ThemeManager  # noqa: E402
from InstructionX_UIKit.blueprint import BlueprintCanvas, PinDirection  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402


def save_window(window, name):
    """只读本次测试窗口客户区，不激活或截取其他应用。"""
    assert window.windowHandle().isExposed()
    image = read_window_client(window)
    path = ROOT / "tests" / "shots" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    assert not image.isNull() and image.save(str(path))
    return path


def check_pin_labels(canvas, screenshot):
    """从主窗口截图核验各引脚文字宽度，防止图表页先显示时中文字形丢失。"""
    image = QImage(str(screenshot)).convertToFormat(QImage.Format_RGBA8888)
    px = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
    origin = canvas.mapTo(canvas.window(), QPoint())
    ratio = image.width() / canvas.window().width()
    bg = np.array(QColor(T("color.bg.elevated")).getRgb()[:3])
    count = 0
    for node in canvas.graph.nodes():
        widget = canvas.node_widget(node.id)
        metrics = QFontMetricsF(widget._pin_font())
        for pin in node.inputs + node.outputs:
            center = canvas.scene_to_view(node.pos + widget.pin_logical_center(pin))
            x = (origin.x() + center.x()) * ratio
            y = (origin.y() + center.y()) * ratio
            scale = ratio * canvas.zoom()
            span = metrics.horizontalAdvance(pin.name) * scale
            if pin.direction == PinDirection.Input:
                left, right = x + 7 * scale, x + 14 * scale + span
            else:
                left, right = x - 14 * scale - span, x - 7 * scale
            patch = px[round(y - 9 * scale):round(y + 9 * scale),
                       round(left):round(right), :3]
            columns = np.any(np.max(np.abs(patch - bg), axis=2) > 50, axis=0)
            ink = np.flatnonzero(columns)
            assert ink.size and ink[-1] - ink[0] + 1 >= 0.7 * span, (
                node.title, pin.name, ink, span)
            count += 1
    assert count >= 18
    print(f"[通过] 图表切到蓝图后的 {count} 个引脚标签墨迹宽度", flush=True)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    window = MainWindow()
    passive(window)

    def painted(view, label):
        wait_for_scene(lambda: view.paint_times and view.sync_times and
                       view._prepared_size == view.size(), f"{label} 完成当前尺寸的首帧", timeout_ms=8000)
        assert view.rhi_api(), label
        if label == "图鉴首张折线图":
            print(f"[首帧] 同步 {len(view.sync_times)} 次，绘制 {len(view.paint_times)} 次，"
                  f"后端 {view.rhi_api()}", flush=True)

    try:
        window.resize(1440, 900)
        window.show()
        wait_for_scene(lambda: window.windowHandle().isExposed(), "主窗口首帧")
        first = visit_chart_pages(window, "canvas-widget", painted)
        save_window(window, "canvas_default_charts.png")
        window.navigate("tokens")
        assert not first.isVisible()
        restored = QSignalSpy(first._viewport.frameSwapped)
        window.navigate("charts")
        wait_for_scene(lambda: first.isVisible() and first._ui_active, "图鉴切回恢复")
        wait_for_scene(lambda: restored.count() > 0, "再次进入图表页完成绘制")
        painted(first._viewport, "切回图表")
        window.navigate("blueprint")
        page = window._page_cache["blueprint"]
        canvases = window.findChildren(BlueprintCanvas)
        assert set(canvases) == {page.canvas, page.owner_canvas}
        for canvas in canvases:
            assert canvas._viewport.active_backend() == "canvas-widget"
        wait_for_scene(lambda: page.canvas.isVisible() and page.canvas._viewport.paint_times,
                       "蓝图编辑画布真实绘制")
        assert not page.owner_canvas.isVisible()
        assert all(page.canvas.rect().contains(page.canvas.node_widget(nid).geometry())
                   for nid in page.preset_ids), "默认视图裁掉了示例节点"
        screenshot = save_window(window, "canvas_default_blueprint.png")
        check_pin_labels(page.canvas, screenshot)
        page.section_switch.set_current(1, animate=False)
        wait_for_scene(lambda: page.owner_canvas.isVisible() and page.owner_canvas._viewport.paint_times,
                       "命名空间画布真实绘制")
        assert not page.canvas.isVisible()
        save_window(window, "canvas_blueprint_guide.png")
        page.section_switch.set_current(0, animate=False)
        window.navigate("tokens")
        assert not page.canvas.isVisible()
        window.navigate("blueprint")
        wait_for_scene(lambda: page.canvas.isVisible() and page.canvas._ui_active, "编辑画布切回后恢复")
        assert not page.owner_canvas.isVisible()
        print("[通过] 默认画布、首次导航、用法页签和页面恢复")
    finally:
        dispose(window)


if __name__ == "__main__":
    with checked_callbacks():
        main()
