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

import collections  # noqa: E402
import numpy as np  # noqa: E402
from tests.perf.qt_window_check import checked_callbacks  # noqa: E402
from tests.perf.qt_workspace import passive  # noqa: E402
from tests.perf.native_screen import read_window_client  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFontMetricsF, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import T, ThemeManager  # noqa: E402
from InstructionX_UIKit.charts import ChartWidget  # noqa: E402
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
    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    window = MainWindow()
    passive(window)
    window.show()
    errors = []
    completed = set()

    def check_charts():
        charts = window._page_cache["charts"].findChildren(ChartWidget)
        counts = collections.Counter(c._viewport.active_backend() for c in charts)
        print(f"[图表] 数量={len(charts)} 后端={dict(counts)}", flush=True)
        if len(charts) != 28 or counts != {"canvas-widget": 28}:
            errors.append(f"图表默认后端错误: {dict(counts)}")
        for chart in charts[:3]:
            viewport = chart._viewport
            print(f"[首帧] sync={len(viewport.sync_times)} "
                  f"paint={len(viewport.paint_times)} api={viewport.rhi_api()}", flush=True)
            if not viewport.paint_times:
                errors.append("图表视口没有发生真实 paint")
        save_window(window, "canvas_default_charts.png")
        completed.add("charts")

    def check_blueprint():
        canvases = window.findChildren(BlueprintCanvas)
        counts = collections.Counter(c._viewport.active_backend() for c in canvases)
        print(f"[蓝图] 数量={len(canvases)} 后端={dict(counts)}", flush=True)
        if len(canvases) != 2 or counts != {"canvas-widget": 2}:
            errors.append(f"蓝图默认后端错误: {dict(counts)}")
        page = window._page_cache["blueprint"]
        if not page.canvas.isVisible() or not page.canvas._viewport.paint_times:
            errors.append("编辑画布没有发生真实 paint")
        if page.owner_canvas.isVisible():
            errors.append("编辑时仍在显示命名空间画布")
        if not all(page.canvas.rect().contains(page.canvas.node_widget(nid).geometry())
                   for nid in page.preset_ids):
            errors.append("默认视图裁掉了示例节点")
        screenshot = save_window(window, "canvas_default_blueprint.png")
        check_pin_labels(page.canvas, screenshot)
        completed.add("blueprint")
        page.section_switch.set_current(1, animate=False)

    def check_guide():
        page = window._page_cache["blueprint"]
        if page.canvas.isVisible() or not page.owner_canvas.isVisible():
            errors.append("用法页签的可见画布不正确")
        if not page.owner_canvas._viewport.paint_times:
            errors.append("命名空间画布没有发生真实 paint")
        save_window(window, "canvas_blueprint_guide.png")
        page.section_switch.set_current(0, animate=False)
        completed.add("guide")

    def finish():
        page = window._page_cache["blueprint"]
        if not page.canvas.isVisible() or not page.canvas._ui_active:
            errors.append("重新进入蓝图后编辑画布未恢复")
        for error in errors:
            print(f"[失败] {error}")
        completed.add("finish")
        window.close()
        app.exit(1 if errors else 0)

    steps = [
        (500, lambda: window.navigate("charts")),
        (4000, check_charts),
        (5000, lambda: window.navigate("tokens")),
        (6000, lambda: window.navigate("charts")),
        (8000, lambda: window.navigate("blueprint")),
        (10500, check_blueprint),
        (11700, check_guide),
        (12700, lambda: window.navigate("tokens")),
        (13700, lambda: window.navigate("blueprint")),
        (15200, finish),
    ]
    for delay, callback in steps:
        QTimer.singleShot(delay, window, callback)
    code = app.exec()
    return code or int(bool(errors) or completed != {"charts", "blueprint", "guide", "finish"})


if __name__ == "__main__":
    with checked_callbacks():
        code = main()
    sys.exit(code)
