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

from tests.perf.qt_window_check import checked_callbacks  # noqa: E402
from tests.perf.qt_workspace import passive  # noqa: E402
from PySide6.QtCore import QTimer, qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from InstructionX_UIKit.charts import ChartWidget  # noqa: E402
from InstructionX_UIKit.blueprint import BlueprintCanvas  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402

warnings = []
finished = False


def on_qt_message(_mode, _context, message):
    print(f"[Qt] {message}", flush=True)
    if "Failed to create depth/stencil buffer for offscreen readback" in message:
        warnings.append(message)


def finish(window, app):
    global finished
    if finished:
        return
    finished = True
    print(f"[验收] 首次导航异常={warnings}", flush=True)
    window.close()
    app.quit()


def main():
    app = QApplication(sys.argv)
    ThemeManager.instance().apply(app)
    qInstallMessageHandler(on_qt_message)
    window = MainWindow()
    passive(window)
    window.show()
    pages = [("charts", ChartWidget), ("blueprint", BlueprintCanvas)]

    def advance():
        if not pages:
            finish(window, app)
            return
        key, _ = pages[0]
        window.navigate(key)
        assert window._current == key
        QTimer.singleShot(2000, window, verify)

    def verify():
        key, cls = pages[0]
        views = [widget._viewport for widget in window.findChildren(cls) if widget.isVisible()]
        expected = 28 if key == "charts" else 1
        if len(views) != expected or not all(
                view.active_backend() == "rhi" and view._sync_times
                and view._view.isSceneGraphInitialized() and view._scene._snapshot is not None
                for view in views):
            QTimer.singleShot(100, window, verify)
            return
        assert window.windowHandle().isExposed() and window._current == key
        for view in views:
            frame = view._scene._snapshot
            assert not frame.image.isNull()
            assert frame.image.size() == view.size() * view.devicePixelRatioF()
        print(f"[验收] {key} 已同步 {len(views)} 个可见 RHI 视口", flush=True)
        pages.pop(0)
        QTimer.singleShot(500, window, advance)

    def timeout():
        if not finished:
            warnings.append(f"未完成场景同步，剩余页面 {[key for key, _ in pages]}")
            finish(window, app)

    QTimer.singleShot(500, window, advance)
    QTimer.singleShot(20000, window, timeout)
    app.exec()
    if pages or not finished or warnings:
        print("[失败] 首次导航出现空视口回读或窗口未正常退出")
        return 1
    print("[通过] Chart / Blueprint 首次导航无空视口回读")
    return 0


if __name__ == "__main__":
    with checked_callbacks():
        code = main()
    sys.exit(code)
