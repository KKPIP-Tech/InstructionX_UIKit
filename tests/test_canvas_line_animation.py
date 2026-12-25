# -*- coding: utf-8 -*-
"""直接 Canvas 折线插值、断点、流式接管和中间帧像素回归。"""

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 折线动画像素回归需要真实桌面")
    sys.exit(0)
os.environ["UIKIT_CHART_BACKEND"] = "canvas"

import numpy as np
from PySide6.QtCanvasPainter import QCanvasPainterWidget
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


def series(data, **options):
    return {"type": "line", "name": "对照线", "data": data,
            "lineStyle": {"width": 4}, **options}


def measure_line(viewport, renderer, x):
    """在两个标记点之间取一列，直接读取真实视口的折线像素。"""
    image = QCanvasPainterWidget.grabFramebuffer(viewport).convertToFormat(QImage.Format_RGBA8888)
    assert not image.isNull()
    ratio = image.width() / viewport.width()
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)
    colors = pixels[:, round(x * ratio), :3].astype(int)
    color = np.array(renderer.color().getRgb()[:3])
    ys = np.flatnonzero(np.max(abs(colors - color), axis=1) <= 22)
    assert len(ys), "未读到折线"
    return (float(np.mean(ys)) + 0.5) / ratio


def exercise_missing(chart):
    """直接读客户区，核对流数据在单路径、断线和恢复间来回切换。"""
    values = np.full(20000, 45.)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value"},
                      "series": [series(values, showSymbol=False, sampling=None)]})
    renderer = chart.series_renderers[0]
    coord = chart.primary_coord()
    counts = []
    for missing in (False, True, False):
        data = values.copy()
        if missing:
            data[8000:12000] = np.nan
            data[12050:12054] = [-np.inf, np.inf, 54., 33.]
        assert chart.set_stream_data(data)
        QTest.qWait(140)
        image = read_window_client(chart).convertToFormat(QImage.Format_RGBA8888)
        assert not image.isNull()
        pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1, 4)
        delta = abs(pixels[:, :, :3].astype(int) - renderer.color().getRgb()[:3])
        ink = np.max(delta, axis=2) < 16
        scale = image.width() / chart.width()
        top = round(coord.plot.top() * scale) + 2
        bottom = round(coord.plot.bottom() * scale) - 2

        def measure(left, right):
            x1 = round(coord.map_point(left, 45.).x() * scale)
            x2 = round(coord.map_point(right, 45.).x() * scale)
            return int(ink[top:bottom, x1:x2].sum())

        assert coord.y_axis.vmax >= 45
        assert measure(1000, 7000) > 200 and measure(13000, 19000) > 200
        counts.append(measure(8400, 11700))
        assert (renderer._gpu_geometry is None) == missing
        if missing:
            assert renderer.value_at_index(8500) is None
            assert 12052 in renderer._data_indices and 12053 in renderer._data_indices
            assert counts[-1] == 0, counts
        else:
            assert counts[-1] > 100, counts
    print(f"[通过] DPR {scale}，两万点流数据缺测前、缺测中、恢复后的中段像素 {counts}")


def exercise(screen):
    chart = ChartWidget()
    passive(chart)
    chart.set_option({"animation": False, "xAxis": {"type": "value", "min": 0, "max": 4},
                      "yAxis": {"type": "value", "min": 0, "max": 10},
                      "series": [series([2] * 5)]})
    try:
        expose(chart, screen, 640, 360)
        viewport = chart._viewport
        assert viewport.active_backend() == "canvas-widget"
        chart.update_option({"animation": True, "series": [series([8] * 5)]})
        assert chart.anim.is_running()
        renderer = chart.series_renderers[0]
        coord = chart.primary_coord()
        actual = []
        for t in (0, 0.25, 0.5, 0.75, 1):
            chart.anim.set_progress(t)
            viewport._sync_now()
            model = viewport._line_views[0]
            assert model._anim_t == t
            # 旧数据为 2，新数据为 8。直接用坐标系换算期望值。
            point = coord.map_point(2.5, 2 + 6 * t)
            assert abs(model._points[2].y() - point.y()) < 1e-6
            y = measure_line(viewport, renderer, point.x())
            assert abs(y - point.y()) < 1.2, (t, y, point.y())
            actual.append(y)
        assert all(a > b for a, b in zip(actual, actual[1:]))
        chart.update_option({"series": [series([4, 4, None, 4, 4], smooth=True,
                                                areaStyle={"opacity": 0.2})]})
        chart.anim.set_progress(0.5)
        viewport._sync_now()
        model = viewport._line_views[0]
        assert model._points[2] is None and len(model._paths) == len(model._areas) == 2
        assert model._points[0] == chart.primary_coord().map_point(0, 6)
        assert chart.set_stream_data([1, 1, 1, 1, 1])
        viewport._sync_now()
        assert model._anim_t == 1 and not chart.anim.is_running()
        assert model._source_points is chart.series_renderers[0]._points
        assert model._points[2] == chart.primary_coord().map_point(2, 1)
        paths = model._paths
        viewport._sync_now()
        assert model._paths is paths and len(paths) == 1
        print(f"[通过] DPR {chart.devicePixelRatioF()}，五帧实测纵坐标 {np.round(actual, 2)}，"
              "分段、面积、流数据和静止帧一致")
        exercise_missing(chart)
    finally:
        dispose(chart)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    theme = ThemeManager.instance()
    theme.apply(app)
    with checked_callbacks():
        for mode in ("light", "dark"):
            theme.set_mode(mode)
            sizes = set()
            for index in range(len(app.screens())):
                # 前一个窗口关闭后不能继续持有其 QScreen 的 Python 包装。
                screen = app.screens()[index]
                if screen.devicePixelRatio() not in sizes:
                    sizes.add(screen.devicePixelRatio())
                    exercise(screen)
            assert sizes
