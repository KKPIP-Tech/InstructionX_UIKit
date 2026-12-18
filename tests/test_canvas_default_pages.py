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
from tests.perf.qt_window_check import checked_callbacks, activate_window, save_window  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from InstructionX_UIKit.charts import ChartWidget  # noqa: E402
from InstructionX_UIKit.blueprint import BlueprintCanvas  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402


def main():
    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    window = MainWindow()
    window.show()
    errors = []
    completed = set()

    def check_charts():
        if not activate_window(window):
            errors.append("图表测试窗口未能置前")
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
        if not activate_window(window):
            errors.append("蓝图测试窗口未能置前")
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
        save_window(window, "canvas_default_blueprint.png")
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
        QTimer.singleShot(delay, callback)
    code = app.exec()
    return code or int(bool(errors) or completed != {"charts", "blueprint", "guide", "finish"})


if __name__ == "__main__":
    with checked_callbacks():
        code = main()
    sys.exit(code)
