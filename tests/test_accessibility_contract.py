# -*- coding: utf-8 -*-
"""核心组件无障碍名称、描述和状态契约测试。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from InstructionX_UIKit import accessibility_state, set_accessible  # noqa: E402
from InstructionX_UIKit.components import DataGrid, IconButton  # noqa: E402
from InstructionX_UIKit.desktop import (  # noqa: E402
    BottomPanel,
    CommandPalette,
    CommandRegistry,
    TabWorkspace,
)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)

    icon = IconButton(text="+", accessible_name="新增项目")
    set_accessible(icon, description="创建一个由宿主提供的新项目")
    state = accessibility_state(icon)
    assert state["name"] == "新增项目"
    assert state["description"] == "创建一个由宿主提供的新项目"
    assert state["role"] == "IconButton"
    assert state["focusable"]

    grid = DataGrid()
    assert accessibility_state(grid)["name"] == "数据表格"
    custom_grid = DataGrid(accessible_name="订单表格")
    assert accessibility_state(custom_grid)["name"] == "订单表格"

    tabs = TabWorkspace()
    assert accessibility_state(tabs)["name"] == "标签工作区"
    bottom = BottomPanel("日志", QLabel("由调用方提供的内容"))
    assert accessibility_state(bottom)["name"] == "日志"
    bottom.set_title("")
    assert accessibility_state(bottom)["name"] == "底部面板"

    palette = CommandPalette(CommandRegistry())
    assert palette.search_input().accessibleName() == "命令搜索"
    assert palette.results_view().accessibleName() == "命令结果"

    for widget in (icon, grid, custom_grid, tabs, bottom, palette):
        widget.close()
        widget.deleteLater()
    app.processEvents()
    print("[通过] 核心组件无障碍名称、描述和状态")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
