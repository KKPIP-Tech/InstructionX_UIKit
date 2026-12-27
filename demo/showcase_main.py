# -*- coding: utf-8 -*-
"""组合工作台独立入口。传入 --english 打开英文版，--classic 打开原集成示例。

该入口只创建 QApplication、主题和 Demo 工作台，不加载 InstructionX 主窗口、
服务容器或业务模块。示例数据和交互回调全部由 Showcase 页面提供。
"""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.theme import ThemeManager
from .brand import window_icon
from .pages.showcase_workbench import ShowcaseWorkbench

__all__ = ["main"]


def main() -> int:
    """启动独立 Showcase 工作台。"""
    if sys.platform == "win32" and os.environ.get(
        "QT_QPA_PLATFORM", ""
    ).lower() not in ("offscreen", "minimal"):
        flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        if "--no-sandbox" not in flags.split():
            os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
                f"{flags} --no-sandbox"
            ).strip()
    app = QApplication(sys.argv)
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)
    if "--classic" in sys.argv:
        window = ShowcaseWorkbench()
    else:
        from .manual.examples.desktop import showcase_workbench
        window = showcase_workbench(english="--english" in sys.argv)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
