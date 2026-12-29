# -*- coding: utf-8 -*-
"""图表演示页：InstructionX_UIKit.charts 原生图表引擎全系列演示（ECharts 风格 set_option）。

默认使用直接 Canvas 视口和 Qt 自动选择的 RHI 后端，无 WebView 和 QtCharts 依赖。

- 直角坐标系列：bar / pictorialBar / line / scatter / effectScatter /
  candlestick / boxplot / heatmap（grid 与日历两式）/ parallel / themeRiver；
- 层级占比系列：pie / radar / gauge / funnel / sunburst / treemap；
- 关系流向系列：tree / sankey / graph / lines；
- 坐标系与地图：grid 多系列混合 / polar 折线 / singleAxis 散点 /
  calendar 热力 / map（本 Demo 提供示意地图区域与数据）；
- 组件综合：markPoint + markLine + markArea + visualMap +
  dataZoom（slider + inside）+ brush + toolbox + timeline 三帧切换。

主页面以目录浏览交互图。参数区按需创建当前演示卡，同屏对照再加载全组。
每个系列一张演示卡（``ChartDemoCard``：ChartWidget 最小约 384x264、宽度随
卡片伸缩 + 下方 ``ParamForm`` 精简参数行，每图 2-4 个有意义参数），参数
变化即按新参数 ``set_option`` 重建图表。卡片由 ``ResponsiveCardGrid``
按页面宽度以 1~3 列断点自适应排布（同排等宽、整排撑满），组件综合演示
大图整行撑满。ChartWidget 自身监听 ``theme_changed`` 实时换肤，
亮 / 暗主题切换无需重建页面。示例数据均为中文语义化数据（月度销量 /
城市天气 / 转化漏斗 / 组织架构等）。
"""

import random
import time

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QThread, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QFrame,
    QGridLayout,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QLabel,
    QWidget,
)

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import Button, CheckBox, ComboBox
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Section, hint_label, make_page
from .playground import ParamForm, PlaygroundPanel, ResponsiveCardGrid, add_specs

__all__ = ["create_page", "ChartDemoCard", "ResponsiveCardGrid", "MultiChartWallDemo"]


# ---------------------------------------------------------------------------
# 语义化示例数据（确定性）
# ---------------------------------------------------------------------------

_MONTHS = ["1月", "2月", "3月", "4月", "5月", "6月",
           "7月", "8月", "9月", "10月", "11月", "12月"]
_CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都"]
_WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _walk(n, seed, lo=2.0, hi=10.0, step=1.6):
    """确定性随机游走序列（n 点，[lo, hi]）。"""
    rnd = random.Random(seed)
    v = rnd.uniform(lo, hi * 0.6)
    out = []
    for _ in range(n):
        v = max(lo, min(hi, v + rnd.uniform(-step, step)))
        out.append(round(v, 1))
    return out


# ---------------------------------------------------------------------------
# 演示卡
# ---------------------------------------------------------------------------

class ChartDemoCard(QFrame):
    """图表演示卡：标题 + ChartWidget + 下方精简参数行。

    参数变化即 ``chart.set_option(build(opts))`` 重建图表；主题切换由
    ChartWidget 自行换肤。``build`` 签名为 ``build(opts: dict) -> dict``
    （返回完整 option）。``specs`` 复用 :func:`add_specs` 规格元组。
    """

    def __init__(self, title, build, specs, hint="", size=(384, 264),
                 auto_apply=True, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)  # 命中 QSS 卡片边框
        self.title_text = str(title)
        self._build = build
        self.opts = {}
        # 卡片水平随网格伸缩（同排等宽、整排撑满）
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Preferred)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)

        head = QLabel(self.title_text)
        set_font(head, "font.md", "semibold")
        lay.addWidget(head)
        if hint:
            lay.addWidget(hint_label(hint, role="tertiary"))

        self.chart = ChartWidget(self)
        # size 为最小尺寸：宽度随卡片伸缩（resize 自动重排），高度固定
        self.chart.setMinimumWidth(int(size[0]))
        self.chart.setFixedHeight(int(size[1]))
        self.chart.setSizePolicy(QSizePolicy.Policy.Expanding,
                                 QSizePolicy.Policy.Fixed)
        lay.addWidget(self.chart)

        self.form = ParamForm(self)
        add_specs(self.form, self.opts, specs)
        lay.addWidget(self.form)
        self.controls = self.form.controls
        lay.addStretch(1)  # 行高不一致时内容顶对齐

        self.form.changed.connect(lambda *_: self.apply())
        if auto_apply:
            self.apply()

    def apply(self):
        """按当前参数重建 option 并 set_option（播放入场动画）。"""
        self.chart.set_option(self._build(dict(self.opts)))

    def finish_animation(self):
        """直接跳到动画末帧（测试 / 截图用）。"""
        self.chart.anim.set_progress(1.0)


class MultiChartWallDemo(QFrame):
    """Demo 提供的 16 图同屏样例。

    图表数量、标题和序列均由 Demo 提供。组件库只负责每个
    ``ChartWidget`` 的渲染和生命周期，首次选择同屏演示时才创建 16 个视图，
    避免普通图表浏览页承担额外初始化成本。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        from ..chart_lab.cadence import PlaybackClock
        self.charts: list[ChartWidget] = []
        self._phase = 0.
        self._playing = False
        self._compose_after_show = False
        self.clock = PlaybackClock(self)
        self.clock.tick.connect(self._tick)

        layout = QVBoxLayout(self)
        x, y = T("space.3"), T("space.2")
        layout.setContentsMargins(x, y, x, y)
        layout.setSpacing(T("space.2"))
        actions = QHBoxLayout()
        actions.setSpacing(T("layout.inline.gap"))
        title = QLabel("16 图同屏", self)
        set_font(title, "title.sm", "semibold")
        self.load_button = Button("加载 16 图", size="sm", parent=self)
        self.clear_button = Button("清空", size="sm", parent=self)
        self.status_label = QLabel("尚未加载", self)
        set_property(self.status_label, "role", "secondary")
        self.load_button.clicked.connect(self.load_charts)
        self.clear_button.clicked.connect(self.clear_charts)
        actions.addWidget(title)
        actions.addWidget(self.status_label)
        actions.addStretch(1)
        self.play_button = Button("播放", size="sm", parent=self)
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._toggle)
        self.rate = ComboBox(["60 Hz", "30 Hz"], size="sm", parent=self)
        self.rate.setAccessibleName("同屏数据更新频率")
        self.rate.setToolTip("设置 16 组数据每秒更新的目标次数。实际显示速度取决于设备。")
        self.rate.currentIndexChanged.connect(self._rate)
        for button in (self.play_button, self.rate, self.load_button, self.clear_button):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.host = QWidget(self)
        self.grid = QGridLayout(self.host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(T("space.1"))
        layout.addWidget(self.host, 1)


        styles = QHBoxLayout()
        styles.setSpacing(T("layout.inline.gap"))
        self.smooth = CheckBox("平滑", checked=True, size="sm", parent=self)
        self.fill = CheckBox("面积", checked=True, size="sm", parent=self)
        self.endpoint = CheckBox("标出末点", size="sm", parent=self)
        self.shared = CheckBox("统一量程", size="sm", parent=self)
        for box in (self.smooth, self.fill, self.endpoint, self.shared):
            styles.addWidget(box)
            box.toggled.connect(self._style)
        styles.addStretch()
        layout.addLayout(styles)

    @staticmethod
    def _values(index, phase):
        from math import sin
        return [round(40 + index*2 + 6*sin(step*.28 + index + phase)
                      + 4*sin(step*.61 + index*2 + phase*1.4)
                      + (step*(index+3) % 17)/3, 1)
                for step in range(48)]

    def _option(self, index: int) -> dict:
        """整屏共用一个数据时钟。固定量程，不随每帧极值伸缩。"""
        from InstructionX_UIKit.charts.templates import sparkline
        limits = (28, 88) if self.shared.isChecked() else (28+index*2, 58+index*2)
        name = f"监控 {index+1:02d}"
        option = sparkline(self._values(index, self._phase), name=name,
                           limits=limits, endpoint=self.endpoint.isChecked())
        option["title"] = {"text": name}
        series = option["series"][0]
        series["smooth"] = self.smooth.isChecked()
        if self.fill.isChecked():
            series["areaStyle"] = {"opacity": .12}
        return option

    def load_charts(self) -> None:
        """惰性创建 4×4 图表。重复点击只刷新数据，不更换视口。"""
        if self.charts:
            self._tick(.5)
            self.status_label.setText("已刷新 16 图")
            return
        self._compose_after_show = True
        for index in range(16):
            chart = ChartWidget(self.host)
            chart.setMinimumSize(T("space.16")+T("space.10"), T("space.16")+T("space.4"))
            chart.set_option(self._option(index))
            self.grid.addWidget(chart, index // 4, index % 4)
            self.charts.append(chart)
        for column in range(4):
            self.grid.setColumnStretch(column, 1)
        self.play_button.setEnabled(True)
        self.status_label.setText("已加载 16 图")
        self.load_button.setText("刷新")

    def _style(self):
        for index, chart in enumerate(self.charts):
            chart.set_option(self._option(index))

    def _tick(self, elapsed):
        self._phase += 2.*elapsed
        endpoint = self.endpoint.isChecked()
        for index, chart in enumerate(self.charts):
            values = self._values(index, self._phase)
            chart.set_stream_data(values)
            if endpoint:
                chart.set_stream_data([[len(values)-1, values[-1]]], series=1)

    def _toggle(self):
        self._playing = not self._playing
        self.play_button.setText("暂停" if self._playing else "播放")
        self._sync()

    def _rate(self, index):
        self.clock.set_rate((60, 30)[index])

    def _sync(self):
        if self._playing and self.charts and self.isVisible() and not self.window().isMinimized():
            self.clock.start()
        else:
            self.clock.stop()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.WindowStateChange and obj is self.window():
            self._sync()
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        self._compose_after_show = True
        super().showEvent(event)
        self.window().installEventFilter(self)
        self._sync()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._compose_after_show and self.charts:
            # 从另一组 RHI 视口切页时，第一轮合成可能早于 16 个子纹理就绪。
            # 仅补一次宿主合成。此时从 showEvent 排队的刷新已可能被首帧合并。
            self._compose_after_show = False
            self.update()

    def hideEvent(self, event):
        self.clock.stop()
        if not event.spontaneous():
            self.window().removeEventFilter(self)
        super().hideEvent(event)

    def clear_charts(self) -> None:
        """释放同屏图表，保持重复加载可用。"""
        self._compose_after_show = False
        self.clock.stop()
        self._phase = 0.
        self._playing = False
        self.play_button.setEnabled(False)
        self.play_button.setText("播放")
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self.charts.clear()
        self.load_button.setText("加载 16 图")
        self.status_label.setText("已清空")


# ---------------------------------------------------------------------------
# 直角坐标系列构建函数
# ---------------------------------------------------------------------------

def _build_bar(o):
    cat = {"type": "category", "data": _MONTHS[:6]}
    val = {"type": "value", "name": "件"}
    s1 = {"type": "bar", "name": "线下门店",
          "data": [120, 132, 101, 134, 156, 230]}
    s2 = {"type": "bar", "name": "线上商城",
          "data": [220, 182, 191, 234, 290, 330]}
    for s in (s1, s2):
        s["barWidth"] = o["barWidth"]
        s["barBorderRadius"] = o["radius"]
        if o["stack"]:
            s["stack"] = "总量"
    if o["horizontal"]:
        x_axis, y_axis = val, cat
    else:
        x_axis, y_axis = cat, val
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"show": True},
        "grid": {"left": 48, "right": 16, "top": 30, "bottom": 46},
        "xAxis": x_axis, "yAxis": y_axis,
        "series": [s1, s2],
    }


def _build_pictorial(o):
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 48, "right": 16, "top": 30, "bottom": 30},
        "xAxis": {"type": "category", "data": _CITIES},
        "yAxis": {"type": "value", "name": "mm"},
        "series": [{
            "type": "pictorialBar", "name": "年降雨量",
            "symbol": o["symbol"], "symbolRepeat": o["repeat"],
            "symbolSize": o["size"],
            "data": [580, 1200, 1800, 1950, 1450, 950],
        }],
    }


def _build_line(o):
    beijing = [2, 5, 11, 19, 25, 29, 31, 30, 26, 19, 10, 4]
    shanghai = [5, 8, 12, 18, 23, 27, 31, 31, 27, 22, 15, 8]
    series = []
    for name, data in (("北京", beijing), ("上海", shanghai)):
        s = {"type": "line", "name": name, "data": data,
             "showSymbol": o["symbol"]}
        if o["step"] != "none":
            s["step"] = o["step"]
        else:
            s["smooth"] = o["smooth"]
        if o["area"]:
            s["areaStyle"] = {"opacity": 0.18}
        if o.get("stroke", "solid") != "solid" or o.get("width", 2.) != 2.:
            s["lineStyle"] = {"type": o.get("stroke", "solid"), "width": o.get("width", 2.)}
        if o.get("endpoints") and name == "上海":
            s["markPoint"] = {"data": [{"coord": [i, data[i]], "name": f"{data[i]} ℃"}
                                       for i in (0, len(data)-1)]}
        series.append(s)
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"show": True},
        "grid": {"left": 44, "right": 16, "top": 30, "bottom": 46},
        "xAxis": {"type": "category", "data": _MONTHS},
        "yAxis": {"type": "value", "name": "℃"},
        "series": series,
    }


def _build_scatter(o):
    rnd = random.Random(20260701)
    data = []
    for _ in range(o["n"]):
        temp = round(rnd.uniform(2, 34), 1)          # 气温
        hum = round(rnd.uniform(25, 95), 1)          # 湿度
        aqi = rnd.randint(20, 180)                   # 第三维：AQI
        data.append([temp, hum, aqi] if o["zmap"] else [temp, hum])
    series = {"type": "scatter", "name": "城市天气样本", "data": data}
    # 关闭第三维映射 = 固定点径；开启时把 AQI 映射到 [6, 点径]。
    # 此前只在关闭时才写 symbolSize，导致「点径」控件在默认状态（zmap 开）
    # 下是个死控件。
    series["symbolSize"] = o["size"] if not o["zmap"] else [6, o["size"]]
    return {
        "tooltip": {"trigger": "item"},
        "grid": {"left": 44, "right": 16, "top": 30, "bottom": 34},
        "xAxis": {"type": "value", "name": "气温℃"},
        "yAxis": {"type": "value", "name": "湿度%"},
        "series": [series],
    }


def _build_effect_scatter(o):
    from ..instruments.bay import route_nodes
    nodes = route_nodes()
    pts = [list(nodes[key]) for key in ("Berkeley", "Fremont", "Half Moon Bay",
                                       "Hayward", "Novato", "San Rafael")]
    return {
        "tooltip": {"trigger": "item"},
        "grid": {"left": 44, "right": 16, "top": 30, "bottom": 34},
        "xAxis": {"type": "value", "name": "经度", "min": -122.8, "max": -121.8},
        "yAxis": {"type": "value", "name": "纬度", "min": 37.2, "max": 38.3},
        "series": [{
            "type": "effectScatter", "name": "湾区样本点",
            "symbolSize": o["size"],
            "rippleEffect": {"period": o["period"], "scale": o["scale"]},
            "data": pts,
        }],
    }


def _build_candlestick(o):
    rnd = random.Random(955)
    price, data = 12.0, []
    for _ in range(o["n"]):
        open_ = price
        close = max(2.0, open_ + rnd.uniform(-1.6, 1.6))
        high = max(open_, close) + rnd.uniform(0.1, 1.0)
        low = max(0.5, min(open_, close) - rnd.uniform(0.1, 1.0))
        data.append([round(open_, 2), round(close, 2),
                     round(low, 2), round(high, 2)])
        price = close
    series = {"type": "candlestick", "name": "示例股价", "data": data}
    if o["width"] > 0:
        series["barWidth"] = o["width"]
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 48, "right": 16, "top": 30, "bottom": 30},
        "xAxis": {"type": "category",
                  "data": [f"{i + 1}日" for i in range(o["n"])]},
        "yAxis": {"type": "value", "name": "元"},
        "series": [series],
    }


def _build_boxplot(o):
    rnd = random.Random(451)
    groups = [f"{c}组" for c in "ABCDEF"[: o["groups"]]]
    data = []
    for gi in range(o["groups"]):
        vals = sorted(round(rnd.uniform(4, 36), 1) for _ in range(12))
        data.append([vals[0], vals[3], vals[5], vals[8], vals[-1]])
    series = {"type": "boxplot", "name": "加班工时", "data": data}
    if o["width"] > 0:
        series["barWidth"] = o["width"]
    return {
        "tooltip": {"trigger": "item"},
        "grid": {"left": 44, "right": 16, "top": 30, "bottom": 30},
        "xAxis": {"type": "category", "data": groups},
        "yAxis": {"type": "value", "name": "小时"},
        "series": [series],
    }


#: 热力图色带（数据可视化专用，故意硬编码、豁免主题令牌：色带是图表的
#: 数值编码维度，非主题语义色，亮 / 暗主题下保持同一套色带以稳定对比）
_HEAT_RAMP = {
    "blue": ["#EBEFF5", "#3F5E8C"],
    "warm": ["#FDF3E3", "#D6473C"],
}

#: 仪表盘分段色带（同 _HEAT_RAMP：数据可视化色带，豁免主题令牌）
_GAUGE_RAMP = [[0.6, "#3FA46A"], [0.85, "#C78A2B"], [1.0, "#E64545"]]


def _build_heatmap_grid(o):
    hours = [f"{h}时" for h in range(8, 20, 2)]
    rnd = random.Random(77)
    data = []
    for xi in range(len(hours)):
        for yi in range(len(_WEEKDAYS)):
            base = 30 if yi < 5 else 8
            peak = 70 if xi in (2, 3) else 0
            data.append([xi, yi, rnd.randint(0, 20) + base + peak])
    opt = {
        "tooltip": {"trigger": "item"},
        "grid": {"left": 52, "right": 16, "top": 30, "bottom": 30},
        "xAxis": {"type": "category", "data": hours},
        "yAxis": {"type": "category", "data": _WEEKDAYS},
        "series": [{"type": "heatmap", "name": "客流量", "data": data}],
    }
    if o["visualMap"]:
        opt["visualMap"] = {"min": 0, "max": 120,
                            "inRange": {"colors": _HEAT_RAMP[o["ramp"]]},
                            "orient": "vertical"}
    return opt


def _year_data(year, seed=9):
    """生成某年约 200 天的随机活跃度（日历热力数据）。"""
    import datetime as _dt
    rnd = random.Random(seed + year)
    data = []
    day = _dt.date(year, 1, 1)
    while day.year == year:
        if rnd.random() < 0.55:
            data.append([day.isoformat(), rnd.randint(1, 12)])
        day += _dt.timedelta(days=1)
    return data


def _build_heatmap_calendar(o):
    opt = {
        "tooltip": {"trigger": "item"},
        "calendar": {"year": int(o["year"]), "cellSize": o["cell"], "wrap": True},
        "series": [{"type": "heatmap", "name": "代码提交",
                    "coordinateSystem": "calendar",
                    "data": _year_data(int(o["year"]))}],
    }
    if o["visualMap"]:
        opt["visualMap"] = {"min": 0, "max": 12, "orient": "vertical"}
    return opt


def _build_parallel(o):
    subjects = ["语文", "数学", "英语", "物理", "化学"][: o["dims"]]
    rnd = random.Random(33)
    rows = [[rnd.randint(55, 99) for _ in subjects]
            for _ in range(o["n"])]
    return {
        "tooltip": {"trigger": "item"},
        "parallelAxis": [{"name": s, "min": 40, "max": 100}
                         for s in subjects],
        "series": [{"type": "parallel", "name": "学生成绩", "data": rows}],
    }


def _build_themeriver(o):
    topics = ["新机发布", "系统更新", "售后服务", "线下活动", "联名合作"]
    topics = topics[: o["series"]]
    rnd = random.Random(2026)
    data = []
    for mi in range(o["months"]):
        for ti, t in enumerate(topics):
            v = 6 + int(10 * (1 + mi % 3) / (ti + 1)) + rnd.randint(0, 8)
            data.append([f"2026-{mi + 1:02d}", v, t])
    return {
        "tooltip": {"trigger": "item"},
        "legend": {"show": True},
        "series": [{"type": "themeRiver", "name": "话题热度", "data": data}],
    }


# ---------------------------------------------------------------------------
# 层级占比系列构建函数
# ---------------------------------------------------------------------------

def _build_pie(o):
    series = {
        "type": "pie", "name": "部门预算",
        "data": [
            {"name": "研发", "value": 420}, {"name": "市场", "value": 260},
            {"name": "运营", "value": 180}, {"name": "设计", "value": 120},
            {"name": "行政", "value": 80},
        ],
        "label": {"show": True, "position": o["labelPos"]},
    }
    if o["donut"]:
        series["radius"] = ["42%", "72%"]
    else:
        series["radius"] = "72%"
    if o["rose"] != "none":
        series["roseType"] = o["rose"]
    return {
        "tooltip": {"trigger": "item"},
        "legend": {"show": True, "orient": "vertical", "right": 4},
        "series": [series],
    }


def _build_radar(o):
    dims = [("功能", 100), ("性能", 100), ("易用", 100),
            ("稳定", 100), ("生态", 100), ("服务", 100)]
    series = {
        "type": "radar", "name": "产品评估",
        "indicator": [{"name": n, "max": m} for n, m in dims],
        "shape": o["shape"],
        "splitNumber": o["split"],
        "data": [
            {"name": "本季度", "value": [82, 90, 70, 88, 60, 76]},
            {"name": "上季度", "value": [70, 78, 66, 80, 55, 70]},
        ],
    }
    if o["area"]:
        series["areaStyle"] = {"opacity": 0.22}
    return {
        "tooltip": {"trigger": "item"},
        "legend": {"show": True},
        "series": [series],
    }


def _build_gauge(o):
    series = {
        "type": "gauge", "name": "季度目标完成率",
        "min": 0, "max": 100,
        "data": [{"name": "完成率", "value": o["value"]}],
        "pointer": {"show": True, "length": "62%"},
        "anchor": {"show": True},
        "detail": {"show": True},
        "title": {"show": True},
    }
    if o["progress"]:
        series["progress"] = {"show": True, "width": 10}
    if o["segments"]:
        series["axisLine"] = {"lineStyle": {"width": 10, "color": _GAUGE_RAMP}}
    return {"tooltip": {"trigger": "item", "valueFormat": {"unit": "%"}}, "series": [series]}


def _build_funnel(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "funnel", "name": "注册转化",
            "sort": o["sort"], "gap": o["gap"],
            "label": {"show": True, "position": o["labelPos"]},
            "data": [
                {"name": "访问落地页", "value": 100},
                {"name": "点击注册", "value": 64},
                {"name": "填写资料", "value": 42},
                {"name": "完成认证", "value": 26},
                {"name": "首次付费", "value": 12},
            ],
        }],
    }


def _build_sunburst(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "sunburst", "name": "营收构成",
            "radius": ["18%", "92%"],
            "label": {"show": o["labels"], "minAngle": o["minAngle"]},
            "data": [
                {"name": "硬件", "children": [
                    {"name": "手机", "value": 46},
                    {"name": "平板", "value": 22},
                    {"name": "穿戴", "value": 14}]},
                {"name": "软件", "children": [
                    {"name": "云服务", "value": 30},
                    {"name": "应用商店", "value": 18}]},
                {"name": "内容", "children": [
                    {"name": "视频", "value": 12},
                    {"name": "音乐", "value": 8},
                    {"name": "阅读", "value": 5}]},
            ],
        }],
    }


def _build_treemap(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "treemap", "name": "存储占用",
            "gapWidth": o["gap"], "label": {"show": o["labels"]},
            "breadcrumb": {"show": o["crumb"]},
            "data": [
                {"name": "视频", "children": [
                    {"name": "电影", "value": 46},
                    {"name": "剧集", "value": 30}]},
                {"name": "照片", "children": [
                    {"name": "相机相册", "value": 28},
                    {"name": "截图", "value": 6}]},
                {"name": "应用", "value": 24},
                {"name": "文档", "value": 10},
                {"name": "系统", "value": 16},
            ],
        }],
    }


# ---------------------------------------------------------------------------
# 关系流向系列构建函数
# ---------------------------------------------------------------------------

def _build_tree(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "tree", "name": "组织架构",
            "orient": o["orient"], "edge": o["edge"],
            "symbolSize": o["size"],
            "label": {"show": True},
            "data": [{
                "name": "总经理", "children": [
                    {"name": "技术中心", "children": [
                        {"name": "前端组"}, {"name": "后端组"},
                        {"name": "算法组"}]},
                    {"name": "产品中心", "children": [
                        {"name": "产品组"}, {"name": "设计组"}]},
                    {"name": "运营中心", "children": [
                        {"name": "市场组"}, {"name": "客服组"}]},
                ],
            }],
        }],
    }


def _build_sankey(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "sankey", "name": "能源流向",
            "nodeWidth": o["nodeWidth"], "nodeGap": o["nodeGap"],
            "layoutIterations": o["iters"],
            "label": {"show": True},
            "data": [{"name": n} for n in
                     ("煤炭", "水电", "风电", "光伏",
                      "工业", "居民", "交通", "损耗")],
            "links": [
                {"source": "煤炭", "target": "工业", "value": 46},
                {"source": "煤炭", "target": "居民", "value": 12},
                {"source": "水电", "target": "工业", "value": 18},
                {"source": "水电", "target": "居民", "value": 10},
                {"source": "风电", "target": "交通", "value": 8},
                {"source": "风电", "target": "居民", "value": 6},
                {"source": "光伏", "target": "工业", "value": 9},
                {"source": "光伏", "target": "损耗", "value": 3},
                {"source": "煤炭", "target": "损耗", "value": 8},
            ],
        }],
    }


def _build_graph(o):
    return {
        "tooltip": {"trigger": "item"},
        "series": [{
            "type": "graph", "name": "知识图谱",
            "layout": o["layout"],
            "force": {"repulsion": o["repulsion"], "seed": 42},
            "symbolSize": o["size"],
            "label": {"show": True},
            "data": [
                {"name": "芯片", "symbolSize": o["size"] + 8},
                {"name": "手机"}, {"name": "汽车"}, {"name": "家电"},
                {"name": "操作系统"}, {"name": "应用生态"},
                {"name": "云服务"}, {"name": "人工智能"},
            ],
            "links": [
                {"source": "芯片", "target": "手机"},
                {"source": "芯片", "target": "汽车"},
                {"source": "芯片", "target": "家电"},
                {"source": "操作系统", "target": "手机"},
                {"source": "操作系统", "target": "应用生态"},
                {"source": "应用生态", "target": "云服务"},
                {"source": "人工智能", "target": "云服务"},
                {"source": "人工智能", "target": "汽车"},
                {"source": "人工智能", "target": "芯片"},
            ],
        }],
    }


def _build_lines(o):
    from ..instruments.bay import route_nodes
    city = route_nodes()
    routes = [("Novato", "Fremont"), ("Novato", "Half Moon Bay"), ("Novato", "Berkeley"),
              ("Fremont", "Oakland"), ("Fremont", "San Mateo"), ("Half Moon Bay", "Hayward"),
              ("Berkeley", "San Rafael"), ("San Rafael", "Novato"), ("San Mateo", "Oakland")]
    return {
        "tooltip": {"trigger": "item"},
        "grid": {"left": 44, "right": 16, "top": 30, "bottom": 34},
        "xAxis": {"type": "value", "name": "经度", "min": -122.8, "max": -121.8},
        "yAxis": {"type": "value", "name": "纬度", "min": 37.2, "max": 38.3},
        "series": [{
            "type": "lines", "name": "湾区流向（模拟）",
            "lineStyle": {"width": o["width"], "curveness": o["curveness"]},
            "trailEffect": {"show": o["trail"], "period": 4,
                            "symbolSize": 5},
            "data": [{"name": f"{a} → {b}", "coords": [list(city[a]), list(city[b])]}
                     for a, b in routes],
        }],
    }


# ---------------------------------------------------------------------------
# 坐标系与地图构建函数
# ---------------------------------------------------------------------------

def _build_grid_mix(o):
    months = _MONTHS[:8]
    series = [
        {"type": "bar", "name": "销量",
         "data": [120, 200, 150, 260, 220, 300, 280, 340],
         "barWidth": 0.5, "barBorderRadius": 3},
        {"type": "line", "name": "均价",
         "data": [86, 92, 78, 105, 98, 120, 112, 128],
         "smooth": o["smooth"], "yAxisIndex": 0},
    ]
    if o["area"]:
        series[1]["areaStyle"] = {"opacity": 0.15}
    if o["scatter"]:
        series.append({"type": "scatter", "name": "促销节点",
                       "symbolSize": 14,
                       "data": [[1, 200], [3, 260], [5, 300], [7, 340]]})
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"show": True},
        "grid": {"left": 48, "right": 16, "top": 30, "bottom": 46},
        "xAxis": {"type": "category", "data": months},
        "yAxis": {"type": "value", "name": "量"},
        "series": series,
    }


def _build_polar(o):
    directions = ["北", "东北", "东", "东南", "南", "西南", "西", "西北"]
    freq = [12, 8, 15, 22, 18, 9, 6, 10]
    series = {
        "type": "line", "name": "风向频率", "coordinateSystem": "polar",
        "smooth": o["smooth"],
        "data": [[d, v] for d, v in zip(directions, freq)],
    }
    if o["area"]:
        series["areaStyle"] = {"opacity": 0.2}
    return {
        "tooltip": {"trigger": "item"},
        "polar": {"shape": o["shape"]},
        "angleAxis": {"type": "category", "data": directions},
        "radiusAxis": {"type": "value"},
        "series": [series],
    }


def _build_single_axis(o):
    rnd = random.Random(601)
    data = [round(rnd.gauss(75, 12), 1) for _ in range(o["n"])]
    return {
        "tooltip": {"trigger": "item"},
        "singleAxis": {"left": 40, "right": 40, "name": "分数"},
        "series": [{
            "type": "scatter", "name": "期末成绩分布",
            "coordinateSystem": "singleAxis",
            "symbolSize": o["size"],
            "data": data,
        }],
    }


def _build_calendar_coord(o):
    return {
        "tooltip": {"trigger": "item"},
        "calendar": {"year": int(o["year"]), "cellSize": o["cell"], "wrap": True},
        "visualMap": {"min": 0, "max": 12,
                      "inRange": {"colors": _HEAT_RAMP["warm"]},
                      "orient": "vertical"},
        "series": [{"type": "heatmap", "name": "每日步数(千)",
                    "coordinateSystem": "calendar",
                    "data": _year_data(int(o["year"]), seed=41)}],
    }


def _build_map(o):
    from ..instruments.bay import chart_regions
    demo_regions = chart_regions()
    opt = {
        "tooltip": {"trigger": "item"},
        "geo": {"regions": demo_regions},
        "series": [{
            "type": "map", "name": "区域销量", "map": "demo-example",
            "data": [{"name": key, "value": value} for key, value in
                     zip(demo_regions, (82,36,95,71,58,44,27))],
        }],
    }
    if o["visualMap"]:
        opt["visualMap"] = {"min": 0, "max": 100,
                            "inRange": {"colors": _HEAT_RAMP[o["ramp"]]},
                            "orient": o["orient"]}
    return opt


# ---------------------------------------------------------------------------
# 组件综合演示
# ---------------------------------------------------------------------------

_COMP_YEARS = {
    "2024": {"bar": [150, 180, 132, 210, 190, 260, 240, 300, 280, 330, 310, 380],
             "line": [96, 102, 88, 115, 108, 130, 122, 138, 131, 145, 140, 158]},
    "2025": {"bar": [180, 210, 168, 240, 220, 290, 270, 330, 310, 360, 345, 420],
             "line": [104, 112, 98, 126, 118, 142, 133, 150, 142, 156, 150, 172]},
    "2026": {"bar": [210, 250, 200, 280, 260, 330, 310, 370, 350, 400, 390, 460],
             "line": [112, 124, 108, 138, 129, 154, 145, 163, 154, 170, 163, 186]},
}


def _comp_series(o, year):
    """综合演示某年度的完整系列定义（timeline 帧为 list 替换语义，
    帧内必须携带 type/name/标注，不能只给 data）。"""
    y = _COMP_YEARS[year]
    bar = {"type": "bar", "name": "月度销量", "data": y["bar"],
           "barWidth": 0.55, "barBorderRadius": 3}
    line = {"type": "line", "name": "月度均价", "data": y["line"],
            "smooth": True,
            "markPoint": {"data": [{"type": "max"}, {"type": "min"}]},
            "markLine": {"data": _comp_markline(o["markLine"])}}
    if o["markArea"]:
        line["markArea"] = {"data": [[{"xAxis": "3月"}, {"xAxis": "5月"}]]}
    return [bar, line]


def _build_comprehensive(o):
    """组件综合：bar+line + mark* + visualMap + dataZoom + brush + toolbox + timeline。"""
    opt = {
        "title": {"text": "年度销售总览", "subtext": "拖动时间轴切换年度"},
        "tooltip": {"trigger": "axis"},
        "legend": {"show": True},
        "grid": {"left": 52, "right": 56, "top": 56, "bottom": 24},
        "xAxis": {"type": "category", "data": _MONTHS},
        "yAxis": {"type": "value", "name": "量"},
        "series": _comp_series(o, "2024"),
        "dataZoom": [{"type": "slider", "start": 0, "end": o["zoomEnd"]},
                     {"type": "inside"}],
        "brush": {"toolbox": ["rect", "clear"],
                  "outOfBrush": {"opacity": 0.35}},
        "toolbox": {"feature": ["saveAsImage", "dataZoom", "restore"]},
        "timeline": {"data": list(_COMP_YEARS), "autoPlay": False},
        "options": [{"series": _comp_series(o, year)}
                    for year in _COMP_YEARS],
    }
    if o["visualMap"]:
        opt["visualMap"] = {"min": 60, "max": 460,
                            "inRange": {"colors": _HEAT_RAMP["warm"]},
                            "orient": "vertical"}
    return opt


def _comp_markline(kind):
    if kind == "average":
        return [{"type": "average", "name": "均值"}]
    if kind == "max":
        return [{"type": "max", "name": "峰值"}]
    return [{"yAxis": 300, "name": "警戒线"}]


# ---------------------------------------------------------------------------
# 卡片规格表：(标题, 构建函数, 参数规格, 提示)
# ---------------------------------------------------------------------------

_SYMBOL_OPTS = [("矩形", "rect"), ("圆形", "circle"), ("图钉", "pin")]
_STEP_OPTS = [("无", "none"), ("起点", "start"),
              ("中点", "middle"), ("终点", "end")]
_RAMP_OPTS = [("主题蓝", "blue"), ("暖色", "warm")]
_CELL_OPTS = [("自动", "auto"), ("小 10", 10), ("中 14", 14), ("大 18", 18)]
_YEAR_OPTS = [("2024 年", 2024), ("2025 年", 2025), ("2026 年", 2026)]

_CARTESIAN_CARDS = [
    ("bar 柱状图 · 月度销量", _build_bar,
     [("bool", "stack", "堆叠", False),
      ("float", "barWidth", "柱宽占比", 0.6, 0.2, 0.9, {"step": 0.1}),
      ("int", "radius", "圆角", 3, 0, 10),
      ("bool", "horizontal", "水平条形", False)],
     "stack / barWidth / barBorderRadius；yAxis 为 category 时自动水平"),
    ("pictorialBar 象形柱图 · 城市降雨量", _build_pictorial,
     [("choice", "symbol", "符号", "circle", list(_SYMBOL_OPTS)),
      ("bool", "repeat", "重复堆叠", True),
      ("int", "size", "符号尺寸", 12, 6, 24)],
     "symbol / symbolRepeat / symbolSize"),
    ("line 折线图 · 月均气温", _build_line,
     [("bool", "smooth", "平滑", True),
      ("bool", "area", "面积填充", False),
      ("choice", "step", "阶梯", "none", list(_STEP_OPTS)),
      ("bool", "symbol", "全部数据点", True),
      ("bool", "endpoints", "标注上海首尾", False),
      ("choice", "stroke", "线型", "solid", [("实线", "solid"), ("虚线", "dashed"), ("点线", "dotted")]),
      ("float", "width", "线宽", 2., .5, 5., {"step": .5})],
     "关闭全部数据点可单看首尾。阶梯开启时覆盖平滑。"),
    ("scatter 散点图 · 气温×湿度", _build_scatter,
     [("int", "n", "样本数", 40, 8, 120),
      ("bool", "zmap", "第三维映射大小", True),
      ("int", "size", "点径", 24, 6, 24)],
     "symbolSize：关第三维映射时为固定点径，开时把 AQI 映射到 6~点径"),
    ("effectScatter 涟漪散点 · 湾区样本点", _build_effect_scatter,
     [("float", "period", "涟漪周期(秒)", 3.0, 1.0, 6.0, {"step": 0.5}),
      ("float", "scale", "扩散倍数", 2.6, 1.5, 4.0, {"step": 0.1}),
      ("int", "size", "点径", 12, 6, 20)],
     "rippleEffect: {period, scale}（QTimer 驱动扩散圆）"),
    ("candlestick K线 · 示例股价", _build_candlestick,
     [("int", "n", "交易日数", 30, 10, 60),
      ("int", "width", "实体宽(0=自动)", 0, 0, 24)],
     "OHLC 数据；红涨绿跌（colorUp / colorDown 可覆盖）"),
    ("boxplot 箱线图 · 加班工时分布", _build_boxplot,
     [("int", "groups", "组数", 4, 2, 6),
      ("int", "width", "箱体宽(0=自动)", 0, 0, 28)],
     "数据 [min, Q1, 中位, Q3, max]"),
    ("heatmap 热力图(grid) · 时段×星期客流量", _build_heatmap_grid,
     [("bool", "visualMap", "视觉映射", True),
      ("choice", "ramp", "色带", "blue", list(_RAMP_OPTS))],
     "配合顶层 visualMap（inRange.colors）或默认主题色带"),
    ("heatmap 热力图(日历) · 代码提交", _build_heatmap_calendar,
     [("choice", "year", "年份", 2026, list(_YEAR_OPTS)),
      ("choice", "cell", "单元格", "auto", list(_CELL_OPTS)),
      ("bool", "visualMap", "视觉映射", False)],
     "日历按整周换行，单元格尺寸为上限，窄屏也能查看全年"),
    ("parallel 平行坐标 · 学生成绩", _build_parallel,
     [("int", "dims", "维度数", 5, 3, 5),
      ("int", "n", "学生数", 6, 3, 12)],
     "parallelAxis 定义维度；每行数据一条折线穿轴"),
    ("themeRiver 主题河 · 话题热度", _build_themeriver,
     [("int", "series", "话题数", 4, 2, 5),
      ("int", "months", "月数", 8, 4, 12)],
     "数据 [时间, 值, 系列名]；流带平滑 + 居中基线"),
]

_HIERARCHY_CARDS = [
    ("pie 饼图 · 部门预算", _build_pie,
     [("bool", "donut", "环形", True),
      ("choice", "rose", "玫瑰图", "none",
       [("无", "none"), ("半径", "radius"), ("面积", "area")]),
      ("choice", "labelPos", "标签位置", "outside",
       [("外部引线", "outside"), ("内部百分比", "inside"),
        ("中心总计", "center")])],
     "radius: [内,外] 环形 / roseType 南丁格尔 / label.position"),
    ("radar 雷达图 · 产品评估", _build_radar,
     [("choice", "shape", "形状", "polygon",
       [("多边形", "polygon"), ("圆形", "circle")]),
      ("bool", "area", "面积填充", True),
      ("int", "split", "圈环数", 5, 3, 6)],
     "indicator: [{name, max}]；多系列各一个多边形"),
    ("gauge 仪表盘 · 目标完成率", _build_gauge,
     [("int", "value", "目标值(%)", 72, 0, 100),
      ("bool", "progress", "进度弧", True),
      ("bool", "segments", "分段色", True)],
     "min/max / progress / axisLine 色段 / pointer / detail"),
    ("funnel 漏斗图 · 注册转化", _build_funnel,
     [("choice", "sort", "排序", "descending",
       [("降序", "descending"), ("升序", "ascending"),
        ("原序", "none")]),
      ("int", "gap", "层间距", 2, 0, 8),
      ("choice", "labelPos", "标签", "outer",
       [("外侧", "outer"), ("层内", "inside")])],
     "sort / gap / label.position"),
    ("sunburst 旭日图 · 营收构成", _build_sunburst,
     [("bool", "labels", "旋转标签", True),
      ("int", "minAngle", "标签角阈值", 8, 0, 20)],
     "层级 data: [{name, value, children}]；radius 内孔/外半径"),
    ("treemap 矩形树图 · 存储占用", _build_treemap,
     [("bool", "crumb", "路径条", True),
      ("int", "gap", "间隙", 1, 0, 4),
      ("bool", "labels", "名称标签", True)],
     "squarified 布局；breadcrumb / gapWidth / label"),
]

_RELATION_CARDS = [
    ("tree 树图 · 组织架构", _build_tree,
     [("choice", "orient", "方向", "LR",
       [("左右", "LR"), ("上下", "TB")]),
      ("choice", "edge", "边样式", "polyline",
       [("正交折线", "polyline"), ("贝塞尔曲线", "curve")]),
      ("int", "size", "节点直径", 8, 4, 14)],
     "orient: LR/TB；edge: polyline/curve"),
    ("sankey 桑基图 · 能源流向", _build_sankey,
     [("int", "nodeWidth", "节点宽", 14, 6, 24),
      ("int", "nodeGap", "节点间距", 10, 4, 20),
      ("int", "iters", "布局迭代", 6, 0, 12)],
     "nodes/links；layoutIterations 减少流带交叉"),
    ("graph 关系图 · 知识图谱", _build_graph,
     [("choice", "layout", "布局", "force",
       [("力导", "force"), ("圆环", "circular")]),
      ("float", "repulsion", "斥力", 1.0, 0.2, 3.0, {"step": 0.2}),
      ("int", "size", "节点直径", 14, 8, 24)],
     "layout: force（确定性随机种子）/ circular"),
    ("lines 线图 · 湾区流向（模拟）", _build_lines,
     [("float", "curveness", "弯曲度", 0.2, 0.0, 0.5, {"step": 0.05}),
      ("bool", "trail", "移动亮点", True),
      ("int", "width", "线宽", 2, 1, 4)],
     "data: [{coords: [[x1,y1],[x2,y2]]}]；trailEffect 尾迹动画"),
]

_COORD_CARDS = [
    ("grid 坐标系 · 柱线点混合", _build_grid_mix,
     [("bool", "smooth", "折线平滑", True),
      ("bool", "area", "面积填充", False),
      ("bool", "scatter", "叠加散点", True)],
     "xAxis/yAxis + bar/line/scatter 多系列混合"),
    ("polar 坐标系 · 风向频率折线", _build_polar,
     [("choice", "shape", "形状", "polygon",
       [("多边形", "polygon"), ("圆形", "circle")]),
      ("bool", "area", "面积填充", True),
      ("bool", "smooth", "平滑", False)],
     "polar/angleAxis/radiusAxis + line(coordinateSystem=polar)"),
    ("singleAxis 坐标系 · 成绩分布散点", _build_single_axis,
     [("int", "n", "样本数", 40, 10, 100),
      ("int", "size", "点径", 10, 4, 20)],
     "singleAxis + scatter(coordinateSystem=singleAxis)"),
    ("calendar 坐标系 · 每日步数热力", _build_calendar_coord,
     [("choice", "year", "年份", 2026, list(_YEAR_OPTS)),
      ("choice", "cell", "单元格", "auto", list(_CELL_OPTS))],
     "calendar.wrap 开启后，按可用空间调整每行周数与格宽"),
    ("map 地图 · 区域销量（示意数据）", _build_map,
     [("bool", "visualMap", "视觉映射", True),
      ("choice", "ramp", "色带", "blue", list(_RAMP_OPTS)),
      ("choice", "orient", "映射条方向", "vertical",
       [("纵向", "vertical"), ("横向", "horizontal")])],
     "Demo 通过 geo.regions 提供旧金山湾的局部统计区轮廓。"),
]

_COMP_SPECS = [
    ("choice", "markLine", "标线", "average",
     [("平均线", "average"), ("最大值线", "max"), ("警戒线 300", "threshold")]),
    ("bool", "markArea", "标域(3~5月)", True),
    ("bool", "visualMap", "视觉映射", False),
    ("int", "zoomEnd", "缩放窗口(%)", 100, 20, 100),
]

_COMP_KEYS = ("涉及 option 键：series.markPoint / series.markLine / "
              "series.markArea / visualMap / dataZoom(slider+inside) / "
              "brush / toolbox / timeline(+options 三帧)。可交互："
              "滚轮缩放、滑块窗口、矩形刷选、右上角工具按钮、底部时间轴播放。")


# ---------------------------------------------------------------------------
# 页面组装
# ---------------------------------------------------------------------------

def _make_cards(specs) -> list:
    return [ChartDemoCard(title, build, spec, hint=hint)
            for title, build, spec, hint in specs]


class _ComprehensiveHost(QWidget):
    """宽屏图左参数右，空间不足时上下排列，避免撑宽整个滚动页。"""

    _NARROW_CHART_MIN = 200

    def __init__(self, card, panel, hint, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._card = card
        self._wide_chart_min = card.chart.minimumWidth()
        self._wide = None
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(10)

        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.setSpacing(8)
        side_lay.addWidget(panel)
        side_lay.addWidget(hint_label(hint, role="tertiary"))
        side_lay.addStretch(1)
        self._side = side
        self._sync_layout()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_layout()

    def _sync_layout(self):
        required = (self._wide_chart_min + self._side.minimumSizeHint().width()
                    + self._grid.spacing())
        wide = self.width() >= required
        if wide == self._wide:
            return
        self._wide = wide
        self._card.chart.setMinimumWidth(
            self._wide_chart_min if wide else self._NARROW_CHART_MIN)
        while self._grid.count():
            self._grid.takeAt(0)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, int(wide))
        if wide:
            self._grid.addWidget(self._card, 0, 0)
            self._grid.addWidget(self._side, 0, 1)
        else:
            self._grid.addWidget(self._card, 0, 0)
            self._grid.addWidget(self._side, 1, 0)


def _comprehensive_section() -> Section:
    """组件综合演示：大图 + 响应式参数面板 + option 键说明。"""
    box = Section("组件综合演示（标注 / 视觉映射 / 缩放 / 刷选 / 工具箱 / 时间轴）")
    card = ChartDemoCard("年度销售总览 · 组件综合", _build_comprehensive,
                         [], hint="", size=(560, 420), auto_apply=False)
    panel = PlaygroundPanel("演示参数", width=252)
    opts = card.opts
    add_specs(panel.form, opts, _COMP_SPECS)
    panel.form.changed.connect(lambda *_: card.apply())
    card.apply()
    card.panel = panel  # 便于测试访问

    host = _ComprehensiveHost(card, panel, _COMP_KEYS)
    box.layout().addWidget(host)
    box.card = card  # 便于测试访问
    return box


# ---------------------------------------------------------------------------
# 巨量数据综合演示
# ---------------------------------------------------------------------------

#: 巨量数据的默认点数
_MASSIVE_DEFAULT_N = 1_500_000

#: 点数滑块上限（数据接入本身在毫秒级，此处上限取 500 万以显示余量）
_MASSIVE_MAX_N = 5_000_000

# 采集、会话入图与读数显示各自调度。以下配置是目标节拍，实际间隔取决于运行环境。
_LIVE_SAMPLE_INTERVAL_MS = 4
_LIVE_BATCH = 4
_LIVE_RATE = int(_LIVE_BATCH * 1000 / _LIVE_SAMPLE_INTERVAL_MS)
_LIVE_INTERVAL_MS = 8
_LIVE_READOUT_MS = 100
_LIVE_WINDOW = 20_000


class _LiveSensor(QThread):
    """Demo 按截止时间分批模拟信号，只通过线程安全的写入口投递数据。"""

    def __init__(self, write, interval_ms: int = _LIVE_SAMPLE_INTERVAL_MS,
                 batch: int = _LIVE_BATCH, parent=None) -> None:
        super().__init__(parent)
        self._write = write
        self._rnd = np.random.default_rng(7)
        self._interval = max(1, int(interval_ms)) / 1000.0
        self._batch = max(1, int(batch))
        self._phase = 0.0
        self._rate = self._batch / self._interval     # 采样率（点/秒）

    def run(self) -> None:  # noqa: N802 - Qt 覆写
        step = 1.0 / self._rate                      # 相邻采样点的时间间隔
        next_due = time.perf_counter()
        while not self.isInterruptionRequested():
            # 与 _massive_signal 同族（低频趋势 + 中频细节 + 噪声），但相位
            # 连续，故滚动窗口内是一条连续前进的曲线而非重复片段。
            t = self._phase + step * np.arange(self._batch)
            self._phase += step * self._batch
            self._write(np.sin(t * 0.9) * 45.0
                        + np.sin(t * 11.0) * 5.0
                        + self._rnd.normal(0.0, 0.6, self._batch))
            next_due += self._interval
            while not self.isInterruptionRequested():
                remaining = next_due - time.perf_counter()
                if remaining <= 0:
                    break
                # 单次最多睡 2 ms：把系统休眠粒度的影响从「整拍」压到「余数」
                self.msleep(min(2, max(1, int(remaining * 1000))))
            if self.isInterruptionRequested():
                break
            if next_due < time.perf_counter() - self._interval:
                next_due = time.perf_counter()       # 落后逾一拍则重新对齐

    def stop(self) -> None:
        """等待当前小批次写完，保留相位和随机序列供下次显示时续采。"""
        if self.isRunning():
            self.requestInterruption()
            self.wait()


def _massive_signal(n: int, seed: int = 2026, *, cancelled=None):
    """生成巨量传感器风格信号（低频趋势 + 平滑高频细节 + 少量尖峰）。

    频率选择是**为了可读性**：若含高频成分（如 ``sin(i * 0.1)``），150 万点
    在每个像素列内会有数十个振荡，画出来只是一团噪声、y 轴刻度也会叠在一起，
    反而看不出渲染质量。这里让主导成分的周期远大于像素列跨度。

    纯数值向量，直接交给 `set_option`：数值序列会按**引用**持有并零拷贝摄入。
    """
    ys = np.empty(n, dtype=np.float64)
    rnd = np.random.default_rng(seed)
    # 主导低频段（约 40 万个点一个周期，全宽约 4 个周期，舒展可读）
    # + 一条缓变的中频段（约 5000 个点一个周期）+ 噪声
    # 过期请求最多再计算一块。各块沿用同一随机源，分块不改变曲线。
    chunk = 100_000
    for start in range(0, n, chunk):
        if cancelled is not None and cancelled():
            return None
        end = min(start + chunk, n)
        idx = np.arange(start, end, dtype=np.float64)
        ys[start:end] = (np.sin(idx * 0.000016) * 45.0
                         + np.sin(idx * 0.00125) * 5.0
                         + rnd.normal(0.0, 0.6, end - start))
    for s in np.random.default_rng(seed + 1).integers(0, n, 24):
        ys[s] += rnd.uniform(60.0, 120.0)
    return ys


def _sparkline_ticks(n: int) -> list:
    """为巨量数据生成稀疏的 x 轴刻度（避免百万级类别标签拖慢文字绘制）。"""
    count = min(12, max(2, n // 50_000))
    return [int(round(i * (n - 1) / (count - 1))) for i in range(count)]


class _MassiveDataWorker(QThread):
    """后台准备一份静态曲线，GUI 仅在 finished 后读取结果。"""

    def __init__(self, n: int, seed: int = 2026, parent=None):
        super().__init__(parent)
        self._n = int(n)
        self._seed = int(seed)
        self.obsolete = False
        self.result = None
        self.error = None
        self.gen_ms = 0.0

    def run(self) -> None:  # noqa: D102 - QThread 覆写
        t0 = time.perf_counter()
        try:
            self.result = _massive_signal(self._n, self._seed,
                                          cancelled=self.isInterruptionRequested)
        except Exception as exc:  # noqa: BLE001 - 由 GUI 线程显示生成失败原因
            self.error = str(exc)
        self.gen_ms = (time.perf_counter() - t0) * 1000.0

    def cancel(self) -> None:
        """GUI 线程标记过期，即使完成信号已经排队也不会再入图。"""
        self.obsolete = True
        self.requestInterruption()

    def stop(self) -> None:
        """仅在退出或销毁控件时等待正在计算的数据块。"""
        self.cancel()
        self.wait()


class _ChartReadout(QLabel):
    """按完整字段排版，预留数字宽度，避免读数跳动导致图表反复伸缩。"""

    def __init__(self, parent):
        super().__init__(parent)
        self._rows = ()
        self.setTextFormat(Qt.PlainText)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        set_property(self, "role", "secondary")
        self.set_message("准备中…")

    def set_message(self, text):
        self._rows = ()
        self.setText(text)

    def set_rows(self, *rows):
        self._rows = rows
        self._arrange()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._arrange()

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._arrange()

    def _arrange(self):
        if not self._rows:
            return
        fm = self.fontMetrics()
        width = self.contentsRect().width() - fm.horizontalAdvance(" ")
        separator = " ｜ "
        gap = fm.horizontalAdvance(separator)
        lines = []
        for row in self._rows:
            line, used = [], 0
            for text, reserve in row:
                size = max(fm.horizontalAdvance(text), fm.horizontalAdvance(reserve))
                if line and used + gap + size > width:
                    lines.append(separator.join(line))
                    line, used = [], 0
                used += size + (gap if line else 0)
                line.append(text)
            if line:
                lines.append(separator.join(line))
        text = "\n".join(lines)
        if text != self.text():
            self.setText(text)


class _MassiveControls(QFrame):
    """点数、常用规模和实时采集参数共用一套控件，切换时只替换当前行。"""

    def __init__(self, demo):
        super().__init__(demo)
        from ..manual.primitives import Link, label
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        x, y = T("space.3"), T("space.2")
        layout.setContentsMargins(x, y, x, y)
        layout.setSpacing(T("space.2"))
        modes = QHBoxLayout()
        modes.setSpacing(T("layout.inline.gap"))
        self.live = CheckBox("实时滚动流", parent=self)
        self.threaded = CheckBox("后台线程生成", checked=True, parent=self)
        self.threaded.setToolTip("启用后，达到 50 万点的曲线由后台线程生成。")
        modes.addWidget(self.live)
        modes.addWidget(self.threaded)
        modes.addStretch()
        self.reset_button = Button("重置", size="sm", parent=self)
        modes.addWidget(self.reset_button)
        layout.addLayout(modes)
        self.points = ParamForm(self)
        spin = self.points.add_int("数据点数", demo._n, 50_000, _MASSIVE_MAX_N, demo._on_points,
                                  key="points", step=50_000)
        spin.setAccessibleName("数据点数")
        spin.setGroupSeparatorShown(True)
        spin.setKeyboardTracking(False)
        spin.parent().slider.setAccessibleName("数据点数")
        spin.parent().slider.setSingleStep(50_000)
        layout.addWidget(self.points)
        self.presets = QWidget(self)
        choices = QHBoxLayout(self.presets)
        choices.setContentsMargins(0, 0, 0, 0)
        choices.setSpacing(T("layout.inline.gap"))
        choices.addWidget(label(self.presets, "常用规模", "md", role="secondary"))
        self.sizes = {}
        for size in (5, 50, 150, 500):
            button = Link(f"{size} 万", parent=self.presets, scale="md")
            button.setAccessibleName(f"显示 {size} 万点")
            button.clicked.connect(self._choose)
            choices.addWidget(button)
            self.sizes[button] = size*10_000
        choices.addStretch(1)
        layout.addWidget(self.presets)
        self.stream = ParamForm(self)
        window = self.stream.add_choice("滚动窗口", [
            ("500 点（约 0.5 秒）", 500), ("2,000 点（约 2 秒）", 2_000),
            ("20,000 点（约 20 秒）", 20_000), ("100,000 点（约 100 秒）", 100_000),
        ], _LIVE_WINDOW, demo._on_window, key="window")
        window.setAccessibleName("滚动窗口")
        layout.addWidget(self.stream)
        from ..chart_lab.atlas.features.signal import SignalFeatures
        self.features = SignalFeatures(self)
        self.features.changed.connect(demo._signal_style)
        layout.addWidget(self.features)
        self.controls = {"points": spin, "window": window, "live": self.live, "threaded": self.threaded}
        self.live.toggled.connect(self._mode)
        self.live.toggled.connect(demo._on_live)
        self.threaded.toggled.connect(demo._on_threaded)
        self.reset_button.clicked.connect(self.reset)
        self._mode(False)

    def _mode(self, live):
        self.points.setVisible(not live)
        self.presets.setVisible(not live)
        self.threaded.setVisible(not live)
        self.stream.setVisible(live)
        self.features.select(live)

    def _choose(self):
        self.controls["points"].setValue(self.sizes[self.sender()])

    def reset(self):
        self.features.reset()
        self.threaded.setChecked(True)
        self.points.reset()
        self.live.setChecked(False)
        self.stream.reset()


_STATIC_HINT = "每个像素列保留峰值和谷值。参考耗时只计离屏绘制，屏幕帧率需单独测量。"


class MassiveDataDemo(QWidget):
    """巨量数据综合演示：实时滚动流 + 参考光栅化测量 + 后台线程生成。

    演示要点：

    - 从 5 万到 500 万点调整原始数据量，比较不同视口宽度的采样点数。
    - **平台 RHI 呈现**：Qt 自动选择 Direct3D 11、Metal、Vulkan 等后端，
      QPainter 读数只表示参考光栅化耗时，不代表实际窗口呈现帧率；
    - **实时滚动流**：模拟约 1000 点/秒的高速传感器（独立线程按批次提供数据），
      图表只保留最近 N 点并持续左移；读数报实测入图频率与采样吞吐，而不是
      重绘请求数（后者只会量到定时器节奏）；
    - 默认在 QThread 中准备 50 万点及以上的数据，切页或最小化时取消待处理请求。

    本演示**不提供**「关闭采样」档位：采样阈值就是屏幕像素宽，超过它的点
    既看不到也点不到，关掉只会让单帧从毫秒级涨到秒级并令窗口失去响应。
    """

    def __init__(self, parent=None, *, embedded=False):
        super().__init__(parent)
        self._n = _MASSIVE_DEFAULT_N
        self._ys = None
        self._worker = None
        self._pending_count = None
        self._needs_load = True
        self._sensor = None
        self._sess = None
        self._live_paused_at = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # -- 读数条 --------------------------------------------------------
        self.readout = _ChartReadout(self)
        lay.addWidget(self.readout)
        self.hint = hint_label(_STATIC_HINT, role="tertiary")
        lay.addWidget(self.hint)

        # -- 图表 ----------------------------------------------------------
        # 先保留最终图表的布局尺寸，首份数据到达前不显示空的原生画布。
        self._plot = QStackedWidget(self)
        self._plot.setMinimumHeight(T("layout.sidebar.w") if embedded else 340)
        self._plot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.chart = ChartWidget(self._plot)
        self._loading = hint_label("正在准备曲线…", role="secondary")
        self._loading.setWordWrap(False)
        self._loading.setAlignment(Qt.AlignCenter)
        self._plot.addWidget(self._loading)
        self._plot.addWidget(self.chart)
        lay.addWidget(self._plot, 1)

        # -- 参数面板 ------------------------------------------------------
        self.form = self.panel = _MassiveControls(self)
        lay.addWidget(self.panel)

        # 读数刷新计时器：只负责按节奏刷新读数条（不驱动重绘——重绘由流式
        # 会话在有新数据时发起）。间隔取 _LIVE_READOUT_MS，不能是 0。
        self._fps_timer = QTimer(self)
        self._fps_timer.setInterval(_LIVE_READOUT_MS)
        self._fps_timer.timeout.connect(self._on_fps_tick)
        self._benchmark_timer = QTimer(self)
        self._benchmark_timer.setSingleShot(True)
        self._benchmark_timer.setInterval(150)
        self._benchmark_timer.timeout.connect(self._measure_visible_chart)
        self._benchmark_pending = False
        self._res = None
        self.chart.installEventFilter(self)
        # 说明换行、读数行数和字体会共同改变面板所需的高度。
        self._height_timer = QTimer(self)
        self._height_timer.setSingleShot(True)
        self._height_timer.timeout.connect(self._sync_minimum_height)
        self.installEventFilter(self)
        self._scroll_area = None
        QApplication.instance().aboutToQuit.connect(self.stop)

    # -- 参数回调 ----------------------------------------------------------
    def _signal_style(self, _edits):
        """调节绘制参数不重新生成数据，也不重启采集。"""
        if self._plot.currentWidget() is not self.chart:
            return
        if not self.chart.update_series(0, self.panel.features.style_patch()):
            return
        if self._sess is None and self._ys is not None:
            self.chart.set_view_range(*self.panel.features.interval(len(self._ys)))
            self._benchmark_pending = True
            self._schedule_benchmark()

    def _on_points(self, value) -> None:
        self._n = int(value)
        self._rebuild()

    def _on_live(self, enabled) -> None:
        """切换实时滚动流：开则接上模拟传感器，关则回到巨量静态数据。"""
        if enabled:
            self.hint.setText(f"模拟采集目标为每秒 {_LIVE_RATE:,} 点，窗口写满后覆盖最旧的点。入图频率按最近 60 次提交间隔计算。")
            self._start_live()
        else:
            self.hint.setText(_STATIC_HINT)
            self._stop_live()
            self._plot.setCurrentWidget(self._loading)
            self._rebuild()

    def _on_window(self, value) -> None:
        """滚动窗口变化：仅在流开启时立即重建会话。"""
        if self._sess is not None:
            self._start_live()

    def _window(self) -> int:
        ctrl = self.form.controls.get("window")
        try:
            return max(100, int(ctrl.currentData()))
        except Exception:  # noqa: BLE001
            return _LIVE_WINDOW

    def _on_threaded(self, _enabled) -> None:
        self._rebuild()

    def _threaded(self) -> bool:
        ctrl = self.form.controls.get("threaded")
        try:
            return bool(ctrl.isChecked())
        except Exception:  # noqa: BLE001
            return False

    # -- 构建 --------------------------------------------------------------
    def _rebuild(self) -> None:
        """重建离线静态图；实时会话期间离线参数只保存、不重建。"""
        if self._sess is not None:
            return
        self._cancel_generation()
        self._benchmark_timer.stop()
        self._benchmark_pending = False
        self._res = None
        self._needs_load = not self._can_run()
        if self._needs_load:
            return
        n = self._n
        if n >= 500_000 and self._threaded():
            self._readout(f"后台线程生成 {n:,} 点数据…")
            self._loading.setText(f"正在准备 {n:,} 个采样点…")
            self._start_worker(n)
            return
        started = time.perf_counter()
        values = _massive_signal(n)
        self._apply(values, (time.perf_counter() - started) * 1000.0, threaded=False)

    def _cancel_generation(self) -> None:
        self._pending_count = None
        if self._worker is not None:
            self._worker.cancel()

    def _start_worker(self, n: int) -> None:
        if self._worker is not None:
            # 连续调参只留下最后一个请求，不在 GUI 线程等旧任务。
            self._pending_count = n
            return
        self._worker = _MassiveDataWorker(n, parent=self)
        self.destroyed.connect(self._worker.stop)
        self._worker.finished.connect(self._on_generation_finished, Qt.QueuedConnection)
        self._worker.start()

    def _on_generation_finished(self) -> None:
        worker = self._worker
        if worker is None or self.sender() is not worker:
            return
        self._worker = None
        worker.deleteLater()
        pending, self._pending_count = self._pending_count, None
        if self._sess is not None:
            return
        if pending is not None:
            self._start_worker(pending)
        elif not worker.obsolete:
            if worker.error is not None:
                self._readout(f"后台数据生成失败，调整点数可重试。{worker.error}")
                self._loading.setText("曲线生成失败，请调整点数重试。")
            elif worker.result is not None:
                self._apply(worker.result, worker.gen_ms, threaded=True)

    def _apply(self, ys, gen_ms: float, threaded: bool) -> None:
        self._ys = ys
        n = len(ys)
        series = {
            "type": "line",
            "name": "传感器信号",
            "data": ys,
            **self.panel.features.style_patch(),
        }
        # 只调节引擎支持的采样触发阈值，保留像素列极值与原始下标。
        option = {
            "title": {"text": f"巨量数据 · {n:,} 点"},
            # 单系列无需图例：去掉它可为绘图区腾出高度（长信号图更需要纵向空间）
            "legend": {"show": False},
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 72, "right": 28, "top": 48, "bottom": 38},
            "xAxis": {"type": "value"},
            "yAxis": {"type": "value"},
            "series": [series],
        }
        t0 = time.perf_counter()
        self.chart.set_option(option)
        first, last = self.panel.features.interval(n)
        if (first, last) != (0, n-1):
            self.chart.set_view_range(first, last)
        self.chart.anim.stop()
        self.chart.anim.set_progress(1.0)
        set_ms = (time.perf_counter() - t0) * 1000.0
        self._last_set_ms = set_ms
        self._gen_ms = gen_ms
        self._threaded_used = threaded
        self._plot.setCurrentWidget(self.chart)
        self._readout(f"数据点数 {n:,} ｜ 参考绘制耗时待测")
        self._res = None
        self._benchmark_pending = True
        self._schedule_benchmark()

    def _watch_scroll_area(self, page) -> None:
        self._scroll_area = page
        page.verticalScrollBar().valueChanged.connect(self._schedule_benchmark)
        page.verticalScrollBar().rangeChanged.connect(self._schedule_benchmark)

    def _schedule_benchmark(self, *_args) -> None:
        """等巨量数据图进入可见区域且滚动停稳后再测量，避免拖住首屏。"""
        if self._benchmark_pending and self._sess is None and self._can_run():
            self._benchmark_timer.start()

    def _measure_visible_chart(self) -> None:
        if not self._benchmark_pending or self._sess is not None or not self._can_run():
            return
        if self._scroll_area is not None:
            # 不透明的图表子视口会完全覆盖父控件，父控件的 visibleRegion 可能为空。
            viewport = self._scroll_area.viewport()
            rect = QRect(self.chart.mapTo(viewport, QPoint()), self.chart.size())
            if not rect.intersects(viewport.rect()):
                return
        self._refresh_benchmark()

    def _can_run(self) -> bool:
        return self.isVisible() and not self.window().isMinimized()

    def _resume_demo(self) -> None:
        if not self._can_run():
            return
        if self._needs_load:
            self._rebuild()
        self._resume_live()
        self._schedule_benchmark()

    def _pause_demo(self) -> None:
        self._benchmark_timer.stop()
        self._pause_live()
        if self._pending_count is not None or (
                self._worker is not None and not self._worker.obsolete):
            self._needs_load = True
            self._cancel_generation()

    def _sync_minimum_height(self) -> None:
        """让外层滚动页为折行后的文字留足高度，避免图表覆盖参数面板。"""
        if not self.isVisible():
            return
        height = self.layout().totalHeightForWidth(self.width())
        if height >= 0 and self.minimumHeight() != height:
            self.setMinimumHeight(height)

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self and event.type() in (QEvent.Show, QEvent.Resize, QEvent.LayoutRequest):
            if self.isVisible() and not self._height_timer.isActive():
                self._height_timer.start(0)
        elif obj is self.chart and event.type() == QEvent.Resize:
            # 只有绘图区宽度改变才会影响采样桶数。读数换行会改变高度，
            # 不应触发循环测量。连续缩放和滚动共用一个延迟测量请求。
            if (event.size().width() != event.oldSize().width() and self._sess is None
                    and (self._res is not None or self._benchmark_pending)):
                self._benchmark_pending = True
                self._schedule_benchmark()
        elif event.type() == QEvent.WindowStateChange and obj is self.window():
            if obj.isMinimized():
                self._pause_demo()
            elif event.oldState() & Qt.WindowMinimized:
                self._resume_demo()
        return super().eventFilter(obj, event)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.window().installEventFilter(self)
        self._resume_demo()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._height_timer.stop()
        if not event.spontaneous():
            self.window().removeEventFilter(self)
        self._pause_demo()
        super().hideEvent(event)

    def _refresh_benchmark(self) -> None:
        """测量 QPainter 参考光栅化耗时并刷新读数。"""
        if self._sess is not None:
            return
        self._benchmark_timer.stop()
        self._benchmark_pending = False
        try:
            res = self.chart.benchmark(frames=6)
        except Exception as exc:  # noqa: BLE001
            self._readout(f"性能测量失败：{exc!r}")
            return
        self._res = res
        self._update_readout()

    def _update_readout(self) -> None:
        """静态模式单独显示离屏参考值，不用它判断真实窗口帧率。"""
        res = self._res
        n = self._n if self._ys is None else len(self._ys)
        if res.get("overload"):
            self._readout(f"数据点数 {n:,} ｜ 超过安全上限，已暂停绘制，请调小点数")
            return
        cpu = res["cpu_ms"]
        reference = f"{cpu:.2f} ms" if cpu is not None else "—"
        source = "后台生成" if self._threaded_used else "数据生成"
        first, last = self.panel.features.interval(n)
        span = f"   ·   视窗 {first:,}–{last:,}" if last-first+1 < n else ""
        self.readout.set_rows(
            [(f"数据点数 {n:,}"+span, ""), (f"采样后绘制点数 {res['points']:,}", ""),
             (f"{source} {self._gen_ms:.1f} ms", ""), (f"配置 {self._last_set_ms:.1f} ms", "")],
            [(f"QPainter 参考最短 {reference}", ""),
             (f"参考预算 {res['budget_ms']:.1f} ms", ""),
             (f"平台后端 {res.get('rhi', 'software')}", "")],
        )

    def _live_readout(self) -> None:
        """分开显示生产者吞吐、系列实际接收的窗口和最近完成的绘制阶段。"""
        sess = self._sess
        if sess is None:
            return
        elapsed = self._live_elapsed()
        written = sess.ring.total_written
        rate = f"{written / elapsed:,.0f} 点/秒" if written and elapsed > 0 else "—"
        interval = sess.mean_apply_interval()
        hz = f"{1 / interval:.1f} Hz" if interval > 0 else "—"
        apply_ms = sess.last_apply_seconds * 1000
        duration = f"{apply_ms:.2f} ms" if apply_ms > 0 else "—"
        stats = self.chart._perf_snapshot()
        drawing = []
        for key, label in (("prepare", "场景准备"), ("commands", "绘制指令"),
                           ("snapshot", "快照生成"), ("raster", "软件绘制")):
            if key in stats["draw_ms"]:
                ms = stats["draw_ms"][key]
                drawing.append((f"{label} {ms:.2f} ms", f"{label} 888.88 ms"))
        if not drawing:
            drawing.append(("等待绘制", "绘制指令 888.88 ms"))
        self.readout.set_rows(
            [(f"滚动窗口 {sess.ring.capacity:,} 点", ""),
             (f"已入图 {stats['raw_points']:,}", "已入图 888,888"),
             (f"覆盖旧点 {sess.ring.dropped:,}", "覆盖旧点 888,888,888")],
            [(f"采集 {rate}", "采集 8,888 点/秒"),
             (f"实测入图 {hz}", "实测入图 888.8 Hz"),
             (f"入图耗时 {duration}", "入图耗时 888.88 ms")],
            [*drawing, (f"平台后端 {stats['graphics_api']}", "平台后端 Direct3D11")],
        )

    def _live_elapsed(self) -> float:
        """计算有效采样时长，排除离开页面和窗口最小化的时间。"""
        if self._sess is None:
            return 0.0
        end = self._live_paused_at or time.perf_counter()
        return max(0.0, end - self._live_t0)

    def _readout(self, text: str) -> None:
        self.readout.set_message(text)

    # -- 实时滚动流 --------------------------------------------------------
    def _start_live(self) -> None:
        """接上模拟传感器：生产者线程 → 环形缓冲 → 按帧入图。

        与「离线巨量数据」的区别在于这是个**持续流**：数据只增不减地写入定长
        环形缓冲，窗口满后丢最旧点，图表始终显示最近 ``window`` 个点。
        """
        self._stop_live()
        self._needs_load = False
        self._cancel_generation()
        self._benchmark_timer.stop()
        self._benchmark_pending = False
        window = self._window()
        self.chart.set_option({
            "title": {"text": f"实时滚动 · 最近 {window:,} 点"},
            "legend": {"show": False},
            "tooltip": {"trigger": "axis"},
            "grid": {"left": 72, "right": 28, "top": 48, "bottom": 38},
            "xAxis": {"type": "category", "data": []},
            # 固定 y 轴而不用 auto_scale：量程固定才能看出曲线在滚动而不是被
            # 每帧重新拉伸。范围按生成器的理论极值取（两个正弦分量 ±50 与
            # ±5 叠加 + 噪声），留一点余量。
            "yAxis": {"type": "value", "min": -58, "max": 58},
            "series": [{"type": "line", "name": "传感器信号", "data": [],
                        **self.panel.features.style_patch()}],
        })
        self.chart.anim.stop()
        self.chart.anim.set_progress(1.0)
        self._plot.setCurrentWidget(self.chart)
        self._sess = self.chart.stream(series="传感器信号", window=window,
                                       interval=_LIVE_INTERVAL_MS / 1000.0,
                                       auto_scale=False)
        self._live_t0 = time.perf_counter()
        self._live_paused_at = self._live_t0
        self._res = None
        self._sensor = _LiveSensor(self._sess.write, parent=self)
        self.destroyed.connect(self._sensor.stop)
        self._live_readout()
        if self._can_run():
            self._resume_live()

    def _pause_live(self) -> None:
        """保留会话和历史曲线，暂停演示采集及读数刷新。"""
        if self._sensor is None or self._live_paused_at is not None:
            return
        self._fps_timer.stop()
        self._sensor.stop()
        self._live_paused_at = time.perf_counter()

    def _resume_live(self) -> None:
        """只恢复此前开启的采集，不重建会话或补发隐藏时段的数据。"""
        if self._sensor is None or self._live_paused_at is None:
            return
        self._live_t0 += time.perf_counter() - self._live_paused_at
        self._live_paused_at = None
        self._sensor.start()
        self._fps_timer.start()

    def _stop_live(self) -> None:
        """断开传感器并结束流式会话（可重复调用）。"""
        self._pause_live()
        sensor, self._sensor = self._sensor, None
        if sensor is not None:
            sensor.deleteLater()
        sess, self._sess = self._sess, None
        if sess is not None:
            sess.close()
        self._live_paused_at = None

    def _on_fps_tick(self) -> None:
        """定时刷新读数，不驱动入图或额外离屏绘制。"""
        if self._live_paused_at is None:
            self._live_readout()

    def stop(self) -> None:
        """停止实时滚动与后台线程（页面销毁 / 测试收尾用）。"""
        self._needs_load = False
        self._benchmark_timer.stop()
        self._benchmark_pending = False
        self._res = None
        self._stop_live()
        self._pending_count = None
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.stop()
            worker.deleteLater()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 覆写
        """关闭时停掉后台线程（否则 Qt 会报线程仍在运行的销毁告警）。"""
        self.stop()
        super().closeEvent(event)


def _applications_section():
    from ..chart_lab.window import Launchers
    box = Section("应用场景", description="打开工作台查看多图联动，或在独立图鉴窗口逐项播放、修订数据和复制脚本。")
    box.layout().addWidget(Launchers(box))
    return box


def create_comparison_page() -> QWidget:
    """按需并排对照参数示例，巨量曲线和同屏性能演示单独启动。"""
    sec_cart = Section("直角坐标系列（11 种 · grid / 平行 / 日历）")
    sec_cart.layout().addWidget(ResponsiveCardGrid(_make_cards(_CARTESIAN_CARDS)))

    sec_hier = Section("层级占比系列（6 种）")
    sec_hier.layout().addWidget(ResponsiveCardGrid(_make_cards(_HIERARCHY_CARDS)))

    sec_rel = Section("关系流向系列（4 种）")
    sec_rel.layout().addWidget(ResponsiveCardGrid(_make_cards(_RELATION_CARDS)))

    sec_coord = Section("坐标系与地图（4 坐标系 + map 系列）")
    sec_coord.layout().addWidget(ResponsiveCardGrid(_make_cards(_COORD_CARDS)))

    return make_page(
        "参数对照", "分别调整各图参数，比较不同表现方式。",
        [sec_cart, sec_hier, sec_rel, sec_coord, _comprehensive_section()])


def create_page() -> QWidget:
    from ..chart_lab.atlas.gallery import Gallery
    gallery = Gallery()
    page = make_page(
        "图表", "从左侧选择图表，查看动态预览、参数示例和可运行的 Python 代码。", [gallery])
    page.gallery = gallery
    gallery.attach(page)
    return page
