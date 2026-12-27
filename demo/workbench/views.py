# -*- coding: utf-8 -*-
"""组合工作台的图表扩展与蓝图。示例序列、拓扑和节点类型都在窗口内创建。"""

from functools import partial
from math import cos, sin
from uuid import uuid4

from PySide6.QtCore import QEasingCurve, QPointF, QTimer, Qt, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from InstructionX_UIKit.blueprint import (
    BlueprintCanvas, BlueprintGraph, NodeRegistry, register_node_type,
)
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.theme import T, ThemeManager, set_font


def chart_data(t):
    """按短片进场时的相位计算三组数值，供图表的流式入口使用。"""
    names = "ABCDE"
    bars = [[48 + 16 * sin(j * .65 + i * 1.9 + .73 * t) + 9 * cos(1.27 * j - .6 * t)
             for j in range(8)] for i in range(3)]
    slices = [dict(name=name, value=value + 6 * sin(t * .79 + 3 * j))
              for j, (name, value) in enumerate(zip(names, (33, 24, 17, 13, 11)))]
    radar = [dict(name=str(i + 1), value=[
        58 + 28 * sin(.56 * t + j * 2 + i * 2.53) + 5 * cos(3.64 * j + t)
        for j in range(6)
    ]) for i in range(2)]
    return bars, slices, radar


def chart_options():
    """调色板以当前主题主色为基准，四张图表使用相同的色序。"""
    names = "ABCDE"
    bars, slices, radar = chart_data(0)
    links = [dict(source=names[a], target=names[b], value=v + 2.4 * sin(4.8 + a * 3.4 + b))
             for a, b, v in ((0, 3, 15), (0, 4, 7), (1, 3, 10), (1, 4, 8), (2, 4, 19))]
    options = (
        dict(series=[dict(type="bar", data=row, barWidth=.74) for row in bars],
             grid=dict(left=30, right=12, top=12, bottom=24),
             xAxis=dict(type="category", data=list("ABCDEFGH")),
             yAxis=dict(type="value", min=0, max=80)),
        dict(series=[dict(type="pie", data=slices, radius=["48%", "85%"],
                          label=dict(show=False))]),
        dict(series=[dict(type="radar", shape="polygon", splitNumber=4, data=radar,
                          indicator=[dict(name=name, max=100) for name in "ABCDEF"],
                          areaStyle=dict(opacity=.27))]),
        dict(series=[dict(type="sankey", nodeGap=12, nodeWidth=10, layoutIterations=15,
                          data=[dict(name=name) for name in names], links=links)]),
    )
    primary = QColor(T("color.primary"))
    palette = [QColor.fromHsv((primary.hue() + offset) % 360,
                              min(255, round(primary.saturation() * saturation)),
                              min(255, round(primary.value() * brightness))).name()
               for offset, saturation, brightness in (
                   (0, 1.7, 1.3), (-48, 1.7, 1.1), (33, 1.2, 1.3),
                   (178, 1.7, 1.24), (123, 1.1, 1.18))]
    return [dict(option, legend=dict(show=False), color=palette) for option in options]


class ChartCard(QFrame):
    """给原生图表视口留出独立区域，防止图表盖过标题。"""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setProperty("role", "card")
        self.title = QLabel(title, self)
        set_font(self.title, "md", "semibold")
        self.chart = ChartWidget(parent=self)
        self.chart.setAccessibleName(title)
        self.chart.setMinimumSize(0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        pad = T("space.4")
        gap = T("layout.icon.gap")
        size = self.title.sizeHint()
        self.title.setGeometry(pad, T("space.3"), size.width(), size.height())
        h = max(1, self.height() - 2 * gap)
        w = min(round(self.width() * .72), round(h * 447 / 254))
        x = max(pad + size.width() + gap, round(self.width() * .57 - w / 2))
        self.chart.setGeometry(x, gap, max(1, min(w, self.width() - x - gap)), h)


class ChartsPage(QWidget):
    """由 PageContributionHost 挂载。首次切到标签时才填入数据并播放动效。"""

    def __init__(self, parent, en=False):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setProperty("role", "canvas")
        self.titles = (("Bars", "Donut", "Radar", "Sankey") if en else
                       ("柱状图", "环形图", "雷达图", "桑基图"))
        self.charts = []
        self.grid = QGridLayout(self)
        x, y = T("space.3") + T("space.05"), T("space.3")
        self.grid.setContentsMargins(x, y, x, y)
        self.grid.setSpacing(T("layout.gutter"))
        # 先让 Qt 根据真实子控件选择顶层 RHI 表面。提前调用 winId() 或首显后
        # 再挂载全部画布，部分平台会保留光栅后备缓冲，令每个视口降级。
        for index, title in enumerate(self.titles):
            cell = ChartCard(self, title)
            self.grid.addWidget(cell, *divmod(index, 2))
            self.charts.append(cell.chart)
        self._dirty = True
        self._entrance = QVariantAnimation(self)
        self._entrance.setStartValue(0.)
        self._entrance.setEndValue(6.)
        self._entrance.setDuration(3260)
        self._entrance.setEasingCurve(QEasingCurve.InOutCubic)
        self._entrance.valueChanged.connect(self._advance)
        ThemeManager.instance().theme_changed.connect(self._refresh)

    def _advance(self, phase):
        if self.window().isMinimized() or not self.isVisible():
            self._entrance.stop()
            return
        if any(chart.anim.is_running() for chart in self.charts):
            return
        bars, slices, radar = chart_data(phase)
        for index, values in enumerate(bars):
            self.charts[0].set_stream_data(values, series=index)
        self.charts[1].set_stream_data(slices)
        self.charts[2].set_stream_data(radar)

    def _refresh(self):
        self._dirty = True
        if self.isVisible():
            self._populate()

    def _populate(self):
        if self._dirty:
            self._entrance.stop()
            for chart, option in zip(self.charts, chart_options()):
                chart.set_option(option)
            self._dirty = False
            self._entrance.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._populate()
        if self._entrance.state() == QVariantAnimation.Paused:
            self._entrance.resume()

    def hideEvent(self, event):
        if self._entrance.state() == QVariantAnimation.Running:
            self._entrance.pause()
        super().hideEvent(event)


def populate_graph(canvas, owner, en):
    """创建数据源、参数、筛选、时间窗、合并、统计和输出之间的十条连线。"""
    words = {
        "Source": "数据源", "Values": "数值", "Time": "时间", "Filter": "筛选",
        "Min": "下限", "Rows": "记录", "Window": "时间窗", "Span": "跨度",
        "Index": "索引", "Join": "合并", "Data": "数据", "Average": "平均值",
        "Count": "数量", "Mean": "均值", "Peak": "最大值", "Max": "最大值",
        "Chart": "图表", "Settings": "参数",
    }

    def pins(names):
        return [dict(id=f"p{i}", name=name if en else words[name], data_type="float")
                for i, name in enumerate(names)]

    specs = (
        ("Source", (45, 166), (), ("Values", "Time"), "primary"),
        ("Filter", (300, 73), ("Values", "Min"), ("Rows",), "primary.hover"),
        ("Window", (300, 299), ("Time", "Span"), ("Index",), "instrument.selected"),
        ("Join", (543, 292), ("Rows", "Index"), ("Data",), "success"),
        ("Average", (807, 80), ("Data", "Count"), ("Mean",), "primary"),
        ("Peak", (807, 314), ("Data",), ("Max",), "warning"),
        ("Chart", (1052, 182), ("Mean", "Max"), (), "success"),
        ("Settings", (45, 349), (), ("Min", "Span"), "text.tertiary"),
    )
    nodes = []
    for title, position, inputs, outputs, accent in specs:
        key = "workbench." + title.lower()
        register_node_type(key, title if en else words[title], "Blueprint" if en else "蓝图",
                           inputs=pins(inputs), outputs=pins(outputs), accent=accent, owner=owner)
        nodes.append(canvas.add_node_at(key, QPointF(*position)))
    for a, output, b, input_index in (
        (0, 0, 1, 0), (0, 1, 2, 0), (7, 0, 1, 1), (7, 1, 2, 1), (1, 0, 3, 0),
        (2, 0, 3, 1), (3, 0, 4, 0), (3, 0, 5, 0), (4, 0, 6, 0), (5, 0, 6, 1),
    ):
        canvas.graph.add_edge(nodes[a].id, f"p{output}", nodes[b].id, f"p{input_index}")
    canvas.graph.clear_history()


class GraphPage(QWidget):
    """打开后保留节点编辑和缩放，每扇窗口独立持有自己的节点类型。"""

    def __init__(self, parent, en=False):
        super().__init__(parent)
        self.en = en
        self.canvas = None
        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(0, 0, 0, 0)
        self._first_fit = QTimer(self, singleShot=True)
        self._first_fit.timeout.connect(self._fit)

    def showEvent(self, event):
        super().showEvent(event)
        if self.canvas is None:
            owner = "demo.workbench." + uuid4().hex
            self.canvas = BlueprintCanvas(BlueprintGraph(), parent=self, owner=owner)
            self.canvas.destroyed.connect(partial(NodeRegistry.instance().clear_owner, owner))
            self.content.addWidget(self.canvas)
            populate_graph(self.canvas, owner, self.en)
            self._first_fit.start(0)

    def _fit(self):
        self.canvas.fit_view()
