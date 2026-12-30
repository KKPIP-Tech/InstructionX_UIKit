# -*- coding: utf-8 -*-
"""图表应用宿主。示例数据、时钟、筛选和面板间协作均留在 Demo。"""

from time import monotonic_ns

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.components import Button, ComboBox
from .cadence import PlaybackClock
from InstructionX_UIKit.theme import T, set_property
from InstructionX_UIKit.theme import set_font
from PySide6.QtWidgets import QLabel


def label(parent, text, scale, weight="regular", *, role="primary", wrap=False):
    item = QLabel(text, parent)
    set_font(item, scale, weight)
    set_property(item, "role", role)
    item.setWordWrap(wrap)
    return item


def chart_options(*series, categories=None, **overrides):
    """工作台只覆盖需要展示的交互，单图保留库的默认行为。"""
    base = dict(animation=False, chartStyle={"preset": "monitor"}, tooltip={"trigger": "axis"},
                legend={"show": len(series) > 1}, grid={"left": 48, "right": 28,
                "top": 34 if len(series) > 1 else 12, "bottom": 32}, series=list(series))
    if categories is not None:
        base["xAxis"] = dict(type="category", data=list(categories))
    base.update(overrides)
    return base


class Session(QWidget):
    """单个可独立启动的工作台，隐藏不采样，手动暂停不因重新显示而取消。"""

    cadence = 240  # 原单步的模拟时长（毫秒），与每秒提交次数分开。

    def __init__(self, parent=None):
        super().__init__(parent)
        self.charts = {}
        self.choices = {}
        self.headings = {}
        self._styles = {}
        self.targets = []
        self.sequence = 0
        self.phase = 0.
        self._state_due = 0
        self.paused = False
        self._submitting = False
        self._forward = False
        self._linked = []
        self.clock = PlaybackClock(self)
        self.clock.tick.connect(self._tick)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(T("layout.gutter"))
        self.grid = QGridLayout()
        self.grid.setSpacing(T("layout.gutter"))
        layout.addLayout(self.grid, 1)
        tools = QHBoxLayout()
        tools.setSpacing(T("layout.card.gap"))
        self.status = label(self, "", "md", role="secondary", wrap=True)
        self.status.setTextFormat(Qt.PlainText)
        self.state = label(self, "", "md", "medium")
        tools.addWidget(self.status, 1)
        tools.addWidget(self.state)
        self.pause = Button("暂停", parent=self)
        self.pause.clicked.connect(self.toggle)
        self.reset = Button("回到实时", variant="primary", parent=self)
        self.reset.clicked.connect(self.resume)
        self.rate = ComboBox(["60 Hz", "30 Hz"], parent=self)
        self.rate.setAccessibleName("演示数据更新频率")
        self.rate.setToolTip("切换数据更新频率，保持模拟速度。实际显示受数据处理、绘制与设备影响。")
        self.rate.currentIndexChanged.connect(self._speed)
        tools.addWidget(self.rate)
        tools.addWidget(self.pause)
        tools.addWidget(self.reset)
        layout.addLayout(tools)
        self.controls = tools
        self.build()
        self.advance()

    def panel(self, key, title, row, col, rows=1, cols=1, factory=ChartWidget):
        box = QFrame(self)
        set_property(box, "role", "card")
        body = QVBoxLayout(box)
        x, y = T("layout.card.pad_x"), T("layout.card.pad_top")
        body.setContentsMargins(x, y, x, T("layout.card.pad_bottom"))
        body.setSpacing(T("layout.card.gap"))
        heading = label(box, title, "lg", "semibold")
        body.addWidget(heading)
        content = factory(box)
        body.addWidget(content, 1)
        self.grid.addWidget(box, row, col, rows, cols)
        self.charts[key] = content
        self.headings[key] = title
        self.targets.append(content)
        return content

    def feature(self, key, title, *options, target=None):
        """把样式选择放在对应图下。只替换图层样式，保留当前视口和帧版本。"""
        host = self.charts[key].parentWidget()
        row = QHBoxLayout()
        row.setSpacing(T("layout.inline.gap"))
        row.addWidget(label(host, title, "md", role="secondary"))
        control = ComboBox([text for text, _ in options], size="sm", parent=host)
        control.setAccessibleName(self.headings[key]+" · "+title)
        control.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        control.setMinimumWidth(T("space.16")+T("space.12"))
        control.setToolTip("只调整当前图的样式，保留数据和联动范围")
        row.addWidget(control, 1)
        host.layout().addLayout(row)
        self.choices[key] = control
        self._styles[control] = (target if target is not None else self.charts[key], options)
        control.currentIndexChanged.connect(self._style)

    def _style(self, index):
        if index >= 0:
            chart, options = self._styles[self.sender()]
            for series, patch in options[index][1].items():
                if not chart.update_series(series, patch):
                    raise ValueError(f"图表中不存在系列 {series}")

    def settings(self):
        return {key: control.currentIndex() for key, control in self.choices.items()}

    def restore_settings(self, values):
        for key, index in values.items():
            self.choices[key].setCurrentIndex(index)

    def link(self, *charts):
        self._linked = list(charts)
        for v in charts:
            v.cursor_changed.connect(self._cursor)
            v.view_range_changed.connect(self._range)

    def _cursor(self, event):
        if self._forward or self._submitting:
            return
        self._forward = True
        try:
            for view in self._linked:
                if view != self.sender():
                    view.set_cursor(event["x"], origin="session")
            self.readout(event["x"])
        finally:
            self._forward = False

    def _range(self, event):
        if self._forward or self._submitting or event.get("origin") == "session":
            return
        self._forward = True
        try:
            for view in self._linked:
                if view != self.sender():
                    view.set_view_range(event["start"], event["end"], origin="session")
            self.explore(event)
        finally:
            self._forward = False

    def explore(self, event):
        self.set_paused(True)

    def readout(self, x):
        pass

    def update_data(self, key, option):
        """只在首帧设置坐标和样式，后续由宿主按名称同帧交付数据。"""
        chart = self.charts[key]
        if self.sequence == 1:
            chart.set_option(option)
        frame = {s["name"]: s["data"] for s in option["series"] if "data" in s}
        if not chart.submit_frame(frame, sequence=self.sequence, timestamp_ns=self.stamp):
            raise RuntimeError(f"图表 {key} 拒收 {chart.data_status()}")

    def _speed(self, index):
        self.clock.set_rate((60, 30)[index])

    def _tick(self, elapsed):
        if self.paused or not self.isVisible() or self.window().isMinimized():
            self.clock.stop()
            return
        self.advance(elapsed)

    def advance(self, elapsed=None):
        if self._submitting:
            return
        self.phase += 1. if elapsed is None else elapsed*1000./self.cadence
        self.sequence += 1
        self.stamp = monotonic_ns()
        self._submitting = True
        try:
            self.sample()
        finally:
            self._submitting = False
        if elapsed is None or self.stamp >= self._state_due:
            self._state()
            self._state_due = self.stamp + 250_000_000

    def _state(self):
        status = "已暂停" if self.paused else "实时"
        self.state.setText(f"{status}  ·  {self.sequence:04d}")
        self.pause.setText("继续" if self.paused else "暂停")

    def set_paused(self, value):
        self.paused = value
        self.clock.stop()
        if not self.paused and self.isVisible() and not self.window().isMinimized():
            self.clock.start()
        self._state()

    def toggle(self):
        self.set_paused(not self.paused)

    def resume(self):
        self.set_paused(False)
        self.advance()

    def on_ui_deactivated(self):
        self.clock.stop()
        for target in self.targets:
            sync = getattr(target, "on_ui_deactivated", None)
            if sync is not None:
                sync()

    def on_ui_activated(self):
        if self.isVisible() and not self.window().isMinimized():
            for target in self.targets:
                sync = getattr(target, "on_ui_activated", None)
                if sync is not None:
                    sync()
            if not self.paused:
                self.clock.start()

    def hideEvent(self, event):
        self.on_ui_deactivated()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.on_ui_activated()
