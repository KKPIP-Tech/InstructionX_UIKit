# -*- coding: utf-8 -*-
"""真实窗口回归：首次进入 Chart / Blueprint 不得触发空视口离屏回读。

离屏全量测试中自动跳过；实机通过交互测试启动器运行本脚本。
"""

import os
import sys
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal"):
    print("[跳过] 空 Scene Graph 回读仅存在于真实窗口 RHI 路径")
    sys.exit(0)

os.environ["UIKIT_CHART_BACKEND"] = "rhi"
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "rhi"

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.perf.qt_window_check import checked_callbacks, wait_for_scene  # noqa: E402
from tests._chart_startup import visit_chart_pages  # noqa: E402
from tests.perf.qt_workspace import dispose, passive  # noqa: E402
from PySide6.QtCore import qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from InstructionX_UIKit.blueprint import BlueprintCanvas  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402

def main():
    app = QApplication.instance() or QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    warnings = []

    def on_qt_message(_mode, _context, message):
        print(f"[Qt] {message}", flush=True)
        if "Failed to create depth/stencil buffer for offscreen readback" in message:
            warnings.append(message)

    def synced(view, label):
        def ready():
            frame = view._scene._snapshot
            return (view._sync_times and view._view.isSceneGraphInitialized()
                    and frame is not None and not frame.image.isNull()
                    and frame.image.size() == view.size() * view.devicePixelRatioF())

        wait_for_scene(ready, label + " 的完整 RHI 场景与原生尺寸快照", timeout_ms=8000)
        assert view.isVisible() and view.window().windowHandle().isExposed(), label
        assert not warnings, (label, warnings)

    previous = qInstallMessageHandler(on_qt_message)
    try:
        window = MainWindow()
        passive(window)
        try:
            window.resize(1440, 900)
            window.show()
            wait_for_scene(lambda: window.windowHandle().isExposed(), "主窗口首帧")
            visit_chart_pages(window, "rhi", synced)
            window.navigate("blueprint")
            assert window._current == "blueprint"
            canvases = [c for c in window.findChildren(BlueprintCanvas) if c.isVisible()]
            assert len(canvases) == 1
            canvas = canvases[0]
            assert canvas is window._page_cache["blueprint"].canvas
            assert canvas._viewport.active_backend() == "rhi"
            synced(canvas._viewport, "蓝图编辑画布")
        finally:
            dispose(window)
    finally:
        qInstallMessageHandler(previous)
    assert not warnings, warnings
    print("[通过] 图表和蓝图首次导航无空视口回读")


if __name__ == "__main__":
    with checked_callbacks():
        main()
