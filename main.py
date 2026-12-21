#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""InstructionX_UIKit · Demo 演示应用入口。

用法::

    python main.py

流程：创建 QApplication → ThemeManager.instance().apply(app) 应用主题 →
显示 MainWindow（1440x900）。顶部条可随时切换亮 / 暗主题，无需重启。
"""

import os
import sys
from pathlib import Path

# 直接 ``python main.py`` 运行时，脚本所在目录（仓库根）需加入导入路径，
# 以便能导入 InstructionX_UIKit 与 demo 包。
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Demo 的 Mermaid 只加载随包本地文件。本机 Chromium 沙箱会使渲染进程
# 启动失败（状态 7 / 退出码 18）；UIKit 不替其他宿主修改此全局策略。
if sys.platform == "win32" and os.environ.get(
        "QT_QPA_PLATFORM", "").lower() not in ("offscreen", "minimal"):
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--no-sandbox" not in flags.split():
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{flags} --no-sandbox".strip()

from PySide6.QtWidgets import QApplication  # noqa: E402

from InstructionX_UIKit.theme import ThemeManager  # noqa: E402
from demo.brand import window_icon  # noqa: E402
from demo.main_window import MainWindow  # noqa: E402


def main() -> int:
    # RHI 由 Qt 按平台自动选择，不在应用中强制 OpenGL。
    app = QApplication(sys.argv)
    app.setWindowIcon(window_icon())
    ThemeManager.instance().apply(app)  # 生成并设置全局 QSS（默认亮色）
    # MainWindow 构造时已 resize 1440x900，此处不再重复设置
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
