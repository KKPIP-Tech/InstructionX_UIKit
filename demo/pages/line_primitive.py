# -*- coding: utf-8 -*-
"""QRhi 折线图元演示。信号生成、浏览区间与自动移动策略均由本页提供。"""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QEvent, QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
from InstructionX_UIKit.components import Button, SegmentedControl, Slider
from InstructionX_UIKit.theme import T, set_font, set_property

from .common import Card, flow_row, make_page


def _waveform(count: int, start: int, stop: int) -> np.ndarray:
    """生成相同周期、不同采样密度的波形，包含短脉冲和缓慢变化的包络。"""
    phase = np.arange(start, stop, dtype=np.float64) * (12 * np.pi / (count - 1))
    wave = np.sin(phase) + 0.32 * np.sin(phase * 5)
    wave *= 0.7 + 0.26 * np.cos(phase * 0.4)
    for index, height in ((3 * count // 10, 1.56), (7 * count // 10, -1.56)):
        if start <= index < stop:
            wave[index - start] = height
    return wave


class LinePrimitiveExample(Card):
    """通过公开 API 更换数据和移动可见窗口，只在控件可见时播放。"""

    COUNTS = (50_000, 1_500_000, 5_000_000)
    DIVISORS = (1, 4, 10)

    def __init__(self, parent=None):
        super().__init__("波形浏览", parent=parent)
        self.view = LinePrimitiveView(self)
        self.view.setAccessibleName("含两个短脉冲的示例折线")
        self.view.setMinimumHeight(T("layout.control.h.md") * 9)
        self.sizes = SegmentedControl(["5 万点", "150 万点", "500 万点"], parent=self)
        self.sizes.setAccessibleName("样本数量")
        self.span = SegmentedControl(["全部", "四分之一", "十分之一"], parent=self)
        self.span.setAccessibleName("可见范围")
        self.position = Slider(minimum=0, maximum=1000, parent=self)
        self.position.setAccessibleName("可见范围起点")
        self.play = Button("自动浏览", variant="primary", parent=self)
        self.reset = Button("回到全图", parent=self)
        self.pulse = Button("加入局部脉冲", parent=self)
        self.range_text = self._label()
        self.statistics = self._label()
        self._playing = False
        self._pending = None
        self._loader = QTimer(self)
        self._loader.setSingleShot(True)
        self._loader.timeout.connect(self._next_chunk)
        self._ticker = QTimer(self)
        self._ticker.setInterval(40)
        self._ticker.timeout.connect(self._advance)
        self._readout = QTimer(self)
        self._readout.setSingleShot(True)
        self._readout.timeout.connect(self._show_stats)

        layout = self.layout()
        layout.addWidget(flow_row(self.sizes, self.span, self.play, self.reset, self.pulse))
        layout.addWidget(self.view)
        layout.addWidget(self.position)
        layout.addWidget(self.range_text)
        layout.addWidget(self.statistics)
        self.sizes.currentChanged.connect(self._load)
        self.span.currentChanged.connect(self._set_range)
        self.position.valueChanged.connect(self._set_range)
        self.position.sliderPressed.connect(self._pause)
        self.pulse.clicked.connect(self._toggle_pulse)
        self.play.clicked.connect(self._toggle)
        self.reset.clicked.connect(self._reset)
        self.view.frame_submitted.connect(self._schedule_stats)
        self.view.backend_changed.connect(self._schedule_stats)
        self.view.installEventFilter(self)
        self._load()

    def _label(self):
        label = QLabel(self)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        set_property(label, "role", "secondary")
        set_font(label, "sm")
        return label

    def _load(self):
        self._pause()
        self._count = self.COUNTS[self.sizes.current()]
        self._loader.stop()
        self._pending = None
        self._loaded = 0
        self._pulse_at = None
        self.pulse.setText("加入局部脉冲")
        for control in (self.span, self.position, self.play, self.reset, self.pulse):
            control.setEnabled(False)
        self._pending = np.empty(self._count, dtype=np.float64)
        self._next_chunk()

    def _next_chunk(self):
        if self._pending is None:
            return
        start, stop = self._loaded, min(self._loaded + 100_000, self._count)
        self._pending[start:stop] = _waveform(self._count, start, stop)
        self._loaded = stop
        if stop < self._count:
            self.range_text.setText(f"正在生成示例波形    {stop:,} / {self._count:,} 点")
            if self.isVisible() and not self.window().isMinimized():
                self._loader.start(1)
            return
        self.view.set_data(self._pending)
        self._pending = None
        for control in (self.span, self.play, self.reset, self.pulse):
            control.setEnabled(True)
        self._set_range()

    def _toggle_pulse(self):
        self._pause()
        if self._pulse_at is None:
            lo, hi = self.view.render_stats()["visible_range"]
            self._pulse_at = (lo + hi) // 2
            self.view.update_data(self._pulse_at, [1.42])
            self.pulse.setText("移除局部脉冲")
        else:
            index = self._pulse_at
            self.view.update_data(index, _waveform(self._count, index, index + 1))
            self._pulse_at = None
            self.pulse.setText("加入局部脉冲")
        self._schedule_stats()

    def _set_range(self):
        if self._pending is not None:
            return
        length = self._count // self.DIVISORS[self.span.current()]
        whole = length == self._count
        if whole:
            self._pause()
            with QSignalBlocker(self.position):
                self.position.setValue(0)
        self.position.setEnabled(not whole)
        start = (self._count - length) * self.position.value() // self.position.maximum()
        stop = start + length
        if self.view.render_stats()["visible_range"] != (start, stop):
            self.view.set_visible_range(start, stop)
        self.range_text.setText(
            f"显示第 {start + 1:,} 至 {stop:,} 点，共 {self._count:,} 点")
        self._schedule_stats()

    def _pause(self):
        self._playing = False
        self._ticker.stop()
        self.play.setText("自动浏览")

    def _toggle(self):
        if self._playing:
            self._pause()
            return
        if self.span.current() == 0:
            self.span.set_current(1)
        if self.position.value() == self.position.maximum():
            self.position.setValue(0)
        self._playing = True
        self.play.setText("暂停浏览")
        if self.isVisible() and not self.window().isMinimized():
            self._ticker.start()

    def _advance(self):
        self.position.setValue(self.position.value() + 4)
        if self.position.value() == self.position.maximum():
            self._pause()

    def _reset(self):
        self._pause()
        self.span.set_current(0)

    def eventFilter(self, obj, event):
        # 软件后端没有硬件提交信号。绘制完成后再读取实际采样数量。
        if obj is getattr(self, "view", None) and event.type() == QEvent.Paint:
            self._schedule_stats()
        if event.type() == QEvent.WindowStateChange and obj is self.window():
            self._sync_timers()
        return super().eventFilter(obj, event)

    def _schedule_stats(self, *_args):
        if self.isVisible() and not self.window().isMinimized() and not self._readout.isActive():
            self._readout.start(100 if self._playing else 0)

    def _show_stats(self):
        stats = self.view.render_stats()
        backend = stats["backend"]
        if backend == "pending":
            text = "等待图形设备初始化"
        elif backend == "raster":
            text = f"软件绘制    采样 {stats['sampled_count']:,} 点    无顶点上传"
        else:
            text = (f"{backend}    采样 {stats['sampled_count']:,} 点    "
                    f"顶点 {stats['vertices']:,} 个    缓冲区 {stats['buffer_bytes'] / 1024:g} KiB"
                    f"    最近更新 {stats['last_upload_bytes']:,} 字节"
                    f"    累计上传 {stats['uploads']:,} 次")
        if text != self.statistics.text():
            self.statistics.setText(text)
        self.statistics.setToolTip(stats["fallback_reason"])

    def _sync_timers(self):
        if not self.isVisible() or self.window().isMinimized():
            self._stop_timers()
            return
        if self._pending is not None:
            self._loader.start(1)
        elif self._playing:
            self._ticker.start()
        self._schedule_stats()

    def _stop_timers(self):
        self._loader.stop()
        self._ticker.stop()
        self._readout.stop()

    def hideEvent(self, event):
        self.window().removeEventFilter(self)
        self._stop_timers()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.window().installEventFilter(self)
        self._sync_timers()


def create_page() -> QWidget:
    """进入页面时只生成默认的五万点样本。"""
    return make_page(
        "LinePrimitiveView 折线原型（QRhi）",
        "切换采样数量，观察两处短脉冲是否保留。选择局部范围后可拖动滑块，"
        "也可自动浏览。点击加入局部脉冲，在可见区间中央更新一个点。",
        [LinePrimitiveExample()],
    )
