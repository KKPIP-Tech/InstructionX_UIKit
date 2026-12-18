# -*- coding: utf-8 -*-
"""图表 Demo 十六图同屏入口回归。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from demo.pages.charts import MultiChartWallDemo


def main() -> int:
    app = QApplication.instance() or QApplication([])
    wall = MultiChartWallDemo()
    wall.resize(960, 720)
    wall.show()
    app.processEvents()

    assert not wall.charts
    wall.load_charts()
    app.processEvents()
    assert len(wall.charts) == 16
    assert all(isinstance(chart, ChartWidget) for chart in wall.charts)
    assert wall.status_label.text() == "已加载 16 图"

    wall.load_charts()
    assert len(wall.charts) == 16
    assert wall.status_label.text() == "已刷新 16 图"

    wall.clear_charts()
    app.processEvents()
    assert not wall.charts
    assert wall.status_label.text() == "已清空"
    wall.close()
    print("[通过] 图表 Demo 提供 16 图同屏加载、刷新和释放入口")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
