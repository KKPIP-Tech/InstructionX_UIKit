# -*- coding: utf-8 -*-
"""核对实际视口完成的绘制阶段、配置隔离及激活周期。"""

import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, passive


def exercise(backend):
    os.environ["UIKIT_CHART_BACKEND"] = backend
    expected = {"raster": {"raster"}, "canvas": {"prepare", "commands"},
                "rhi": {"snapshot"}}[backend]
    chart = ChartWidget()
    passive(chart)
    chart.resize(640, 360)

    def read():
        result = chart._perf_snapshot()
        assert result["raw_points"] == 4
        return result["draw_ms"]

    def measured():
        deadline = time.monotonic() + 3.0
        while set(read()) != expected and time.monotonic() < deadline:
            QTest.qWait(10)
        result = chart._perf_snapshot()
        values = result["draw_ms"]
        assert set(values) == expected, result
        assert all(math.isfinite(value) and value >= 0 for value in values.values())
        assert (result["graphics_api"] == "software") == (backend == "raster")
        viewport = chart._viewport
        if backend == "canvas":
            assert values["commands"] == viewport.paint_times[-1]
        elif backend == "rhi":
            assert values["snapshot"] == viewport.mean_sync_ms(window=1)
        values.clear()
        assert set(read()) == expected

    try:
        chart.set_option({"animation": False,
                          "series": [{"type": "line", "data": [0, 3, 1, 4]}]})
        assert read() == {}
        chart.show()
        measured()
        chart.update_option({"title": {"text": "新的配置"}})
        assert read() == {}
        measured()
        for index in range(10):
            assert chart.set_stream_data([index, 3, 1, 4])
            QTest.qWait(5)
        measured()
        chart.hide()
        assert not chart._viewport._draw_times and not read()
        chart.show()
        measured()
        print(f"[通过] {backend} 配置隔离、流式更新和切页恢复 {read()}")
    finally:
        dispose(chart)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        if app.platformName() in ("offscreen", "minimal", "minimalegl"):
            exercise("raster")
        else:
            for mode in ("canvas", "raster", "rhi"):
                exercise(mode)
