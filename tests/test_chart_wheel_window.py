# -*- coding: utf-8 -*-
"""图表滚轮从实际窗口进入视口，未处理的事件留给滚动容器。"""

import os
from pathlib import Path
import sys

if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 视口滚轮回归需要真实桌面")
    sys.exit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import ThemeManager
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


class _WheelProbe(QObject):
    """仅拦截校准事件，业务输入仍由 Qt 从窗口分派到真实子控件。"""

    position = None

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel:
            self.position = event.position()
            return True
        return False


def wheel_scale(target):
    """不同 Qt 版本的 QTest 滚轮入口可能使用原生像素或逻辑坐标。"""
    ratio = target.devicePixelRatio()
    if ratio == 1:
        return 1.0
    probe = _WheelProbe()
    point = QPointF(120, 120)
    target.installEventFilter(probe)
    try:
        QTest.wheelEvent(target, point, QPoint(0, 120))
    finally:
        target.removeEventFilter(probe)
    assert probe.position is not None, "测试窗口未收到滚轮校准事件"
    for factor in (1.0, ratio):
        if (probe.position * factor - point).manhattanLength() < 0.5:
            return factor
    raise AssertionError(("滚轮坐标换算异常", point, probe.position, ratio))


def exercise(app, backend):
    os.environ["UIKIT_CHART_BACKEND"] = backend
    window = QScrollArea()
    passive(window)
    chart = ChartWidget(window)
    chart.resize(600, 800)
    window.setWidget(chart)
    option = {
        "animation": False, "xAxis": {"type": "category", "data": list("甲乙丙丁戊己庚辛")},
        "dataZoom": [{"type": "inside", "start": 25, "end": 75}],
        "series": [{"type": "line", "data": [2, 3, 5, 6, 1, 4, 8, 9]}],
    }
    chart.set_option(option)
    try:
        # 四分之一档缩放时也保持偶数物理宽高，避免窗口居中后往返取整。
        expose(window, app.primaryScreen(), 656, 520)
        viewport = chart._viewport
        name = getattr(viewport, "active_backend", lambda: "raster")()
        assert name == {"canvas": "canvas-widget"}.get(backend, backend), (backend, name)
        bar = window.verticalScrollBar()
        bar.setValue(100)
        QTest.qWait(60)
        target = viewport._view if backend == "rhi" else window.windowHandle()
        factor = wheel_scale(target)

        def wheel(delta, pixels=0, pos=None):
            center = pos if pos is not None else chart.primary_coord().plot.center()
            local = center if backend == "rhi" else chart.mapTo(window, center)
            point = QPointF(local) * factor
            QTest.wheelEvent(target, point, QPoint(0, delta), QPoint(0, pixels))
            QTest.qWait(60)

        zoom = chart.components[0]
        assert (zoom.start, zoom.end, bar.value()) == (25, 75, 100)
        wheel(120)
        assert abs(zoom.start - 30) < 0.1 and abs(zoom.end - 70) < 0.1, (
            backend, zoom.start, zoom.end)
        assert bar.value() == 100
        wheel(0, -12)
        assert abs(zoom.start - 25) < 0.1 and abs(zoom.end - 75) < 0.1
        assert bar.value() == 100
        wheel(-120, pos=QPoint(2, 300))
        assert bar.value() > 100, (backend, "未放行绘图区外滚动", bar.value())
        scrolled = bar.value()
        option["xAxis"]["data"] = list("一二三四五六七八")
        for mode in ("slider", None):
            if mode is None:
                option.pop("dataZoom")
            else:
                option["dataZoom"] = [{"type": mode}]
            chart.set_option(option)
            bar.setValue(100)
            QTest.qWait(60)
            wheel(-120)
            assert chart.primary_coord().x_axis.categories == option["xAxis"]["data"]
            assert bar.value() == scrolled, (backend, mode, bar.value(), scrolled)
        print(f"[通过] {backend} 绘图区缩放、触控板、滚动容器和移除缩放配置")
    finally:
        dispose(window)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        for mode in ("canvas", "raster", "rhi"):
            exercise(app, mode)
