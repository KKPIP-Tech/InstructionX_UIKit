# -*- coding: utf-8 -*-
"""同窗图表、蓝图的遮挡裁剪、透明回退与客户区像素回归。"""

import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if os.environ.get("QT_QPA_PLATFORM", "").lower() in ("offscreen", "minimal", "minimalegl"):
    print("[跳过] 不透明视口合成需要真实桌面")
    sys.exit(0)
os.environ["UIKIT_CHART_BACKEND"] = "canvas"
os.environ["UIKIT_BLUEPRINT_BACKEND"] = "canvas"

import numpy as np
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QWidget

from InstructionX_UIKit.blueprint import BlueprintCanvas, BlueprintGraph, BlueprintNode
from InstructionX_UIKit.charts import ChartWidget, canvas_item_viewport
from InstructionX_UIKit.theme import T, ThemeManager
from tests.perf.native_screen import read_window_client
from tests.perf.qt_window_check import checked_callbacks
from tests.perf.qt_workspace import dispose, expose, passive


class PaintCounts(QObject):
    """只观察当前测试窗口各层收到的绘制事件。"""

    def __init__(self, window, widgets):
        super().__init__(window)
        self.counts = dict.fromkeys(widgets, 0)
        for widget in widgets:
            widget.installEventFilter(self)

    def eventFilter(self, widget, event):
        if event.type() == QEvent.Paint:
            self.counts[widget] += 1
        return False

    def clear(self):
        for widget in self.counts:
            self.counts[widget] = 0


def client_pixels(window):
    image = read_window_client(window).convertToFormat(QImage.Format_RGBA8888)
    assert not image.isNull()
    return np.frombuffer(image.constBits(), np.uint8).reshape(
        image.height(), image.width(), 4)[:, :, :3].copy()


def verify_ink(window, pixels, chart, target):
    """两条路径都必须确实显示数据和节点，两个空白画面相同也算失败。"""
    ratio = pixels.shape[1] / window.width()
    for widget, color, minimum in (
            (chart, chart.series_renderers[0].color(), 200),
            (target, target.accent_color(), 500)):
        pos = widget.mapTo(window, QPoint())
        x, y = round(pos.x() * ratio), round(pos.y() * ratio)
        region = pixels[y:y + round(widget.height() * ratio), x:x + round(widget.width() * ratio)]
        delta = np.max(abs(region.astype(int) - color.getRgb()[:3]), axis=2)
        assert np.count_nonzero(delta < 16) > minimum, type(widget).__name__


def exercise(screen):
    window = QWidget()
    passive(window)
    layout = QHBoxLayout(window)
    chart = ChartWidget(window)
    values = np.sin(np.arange(20000) / 700)
    chart.set_option({"animation": False, "xAxis": {"type": "value"},
                      "yAxis": {"type": "value", "min": -2, "max": 2},
                      "series": [{"type": "line", "data": values, "showSymbol": False}]})
    graph = BlueprintGraph()
    node = BlueprintNode("test", "测试节点")
    node.pos = QPointF(72, 86)
    node.add_input("输入")
    node.add_output("输出")
    graph.add_node(node)
    canvas = BlueprintCanvas(graph, parent=window)
    layout.addWidget(chart)
    layout.addWidget(canvas)
    label = QLabel("前景标记", chart)
    label.setAutoFillBackground(True)
    label.setGeometry(65, 30, 96, 36)
    views = (chart._viewport, canvas._viewport)
    events = PaintCounts(window, [chart, canvas, *views, label])
    try:
        expose(window, screen, 980, 416)
        label.raise_()
        assert all(v.active_backend() == "canvas-widget" for v in views)
        for mode in ("dark", "light"):
            ThemeManager.instance().set_mode(mode)
            QTest.qWait(90)
            for view in views:
                assert view.fillColor() == QColor(T("color.bg.base"))
                assert view.testAttribute(Qt.WA_OpaquePaintEvent)
            images, parent_paints = [], []
            for opaque in (False, True):
                for view in views:
                    if opaque:
                        view._apply_canvas_background()
                    else:
                        view.setAttribute(Qt.WA_OpaquePaintEvent, False)
                window.resize(962, 398)
                QTest.qWait(50)
                window.resize(980, 416)
                QTest.qWait(90)
                events.clear()
                for i in range(5):
                    assert chart.set_stream_data(np.roll(values, i * 50))
                    canvas._update_view()
                    label.setText("前景标记 " + str(i))
                    QTest.qWait(30)
                QTest.qWait(75)
                counts = events.counts
                assert min(counts[v] for v in views) >= 2 and counts[label] > 0
                # 蓝图共享画笔实现，但不应读取图表的配置或计时字段。
                times = chart._perf_snapshot()["draw_ms"]
                assert set(times) == {"prepare", "commands"}
                assert times["commands"] == views[0].paint_times[-1]
                assert views[1].paint_times and views[1]._prepared_version is None
                parent_paints.append((counts[chart], counts[canvas]))
                images.append(client_pixels(window))
                verify_ink(window, images[-1], chart, canvas.node_widget(node.id))
            # 只在旧路径确实重复铺底时对比次数。有的平台会自行合并绘制。
            for before, after in zip(*parent_paints):
                assert after < before or after == before == 0, parent_paints
            delta = np.max(abs(images[0].astype(int) - images[1]), axis=2)
            changed = int((delta > 10).sum())
            assert changed <= delta.size * 0.0001, (changed, delta.shape)
            # 移开上层标签后必须露出原场景，防止两个路径都漏画前景而误过。
            label.hide()
            QTest.qWait(70)
            bare = client_pixels(window)
            assert np.count_nonzero(np.max(abs(bare.astype(int) - images[1]), axis=2) > 20) > 40
            label.show()
            partial = QColor(T("color.bg.base"))
            partial.setAlpha(128)
            for view in views:
                with patch.object(canvas_item_viewport, "T", return_value=partial):
                    view._apply_canvas_background()
                    assert not view.testAttribute(Qt.WA_OpaquePaintEvent)
                view._apply_canvas_background()
                assert view.testAttribute(Qt.WA_OpaquePaintEvent)
            print(f"[通过] {mode} DPR {window.devicePixelRatioF()}，"
                  f"父级绘制次数 {parent_paints}，差异像素 {changed}")
    finally:
        dispose(window)


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    ThemeManager.instance().apply(app)
    with checked_callbacks():
        sizes = set()
        for index in range(len(app.screens())):
            screen = app.screens()[index]
            if screen.devicePixelRatio() not in sizes:
                sizes.add(screen.devicePixelRatio())
                exercise(screen)
        assert sizes
