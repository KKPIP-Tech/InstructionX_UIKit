# -*- coding: utf-8 -*-
"""共享时间坐标的工程工作台。采样窗、变换和缺测规则均由 Demo 决定。"""

import numpy as np

from .sessions import Session, chart_options


class Engineering(Session):
    cadence = 380
    count = 48
    bins = 24
    amplitude_limit = 1.6  # 两路同频同相时的幅度上界。

    def build(self):
        self.wave = self.panel("channels", "多通道波形   /   V", 0, 0)
        self.map = self.panel("map", "时频强度   /   Hz", 1, 0)
        self.slice = self.panel("spectrum", "频率切片   /   Hz", 0, 1, 2)
        self.feature("channels", "波形",
                     ("折线", {k: dict(showSymbol=False, smooth=False) for k in (0, 1)}),
                     ("带测点", {k: dict(showSymbol=True, smooth=False) for k in (0, 1)}),
                     ("平滑", {k: dict(showSymbol=False, smooth=True) for k in (0, 1)}))
        self.feature("map", "间隙", ("分隔", {0: {"gap": 2.}}), ("连续", {0: {"gap": 0.}}))
        self.feature("spectrum", "切片",
                     ("带测点", {0: dict(showSymbol=True, lineStyle={"width": 1.8})}),
                     ("连线", {0: dict(showSymbol=False, lineStyle={"width": 2.})}),
                     ("仅测点", {0: dict(showSymbol=True, lineStyle={"width": 0.})}))
        self.grid.setColumnStretch(0, 5)
        self.grid.setColumnStretch(1, 2)
        self.grid.setRowStretch(0, 2)
        self.grid.setRowStretch(1, 3)
        self.at = None
        self.time = [f"{i*8} ms" for i in range(self.count)]
        self.freq = np.arange(1, self.bins+1)*10
        self.link(self.wave, self.map)

    def sample(self):
        n = self.count
        t = np.arange(n)+self.phase
        samples = np.arange(128)/128
        f = (10+6*np.sin(t/10)).round()
        a = np.sin(2*np.pi*(samples[None, :]*f[:, None]+t[:, None]/25))
        b = .6*np.cos(2*np.pi*(samples[None, :]*4-t[:, None]/9))
        intensity = 2*np.abs(np.fft.rfft(a+b, axis=1)[:, 1:self.bins+1])/128
        invalid = np.floor(t).astype(int) % 53 == 16
        intensity[invalid] = np.nan
        self.intensity = intensity
        cells = [[int(x), int(y), float(intensity[x, y])]
                 for x, y in np.argwhere(np.isfinite(intensity))]
        self.update_data("channels", chart_options(
            dict(type="line", name="通道 A", data=[None if off else float(v) for off, v in zip(invalid, a[:, 3])]),
            dict(type="line", name="通道 B", data=[None if off else float(v) for off, v in zip(invalid, b[:, 3])]),
            categories=self.time, dataZoom=[{"type": "inside"}], yAxis={"min": -1.2, "max": 1.2, "unit": "V"}))
        self.update_data("map", chart_options(
            dict(type="heatmap", name="幅值", data=cells, unit="V", gap=2.,
                 colorScale={"min": 0., "max": self.amplitude_limit, "show": True, "unit": "V"}),
            categories=self.time,
            yAxis={"type": "category", "data": [f"{y} Hz" for y in self.freq]},
            tooltip={"trigger": "item"}))
        self.readout(self.at)

    def readout(self, x):
        self.at = x
        i = self.count-1 if x is None else min(self.count-1, max(0, int(round(x))))
        values = self.intensity[i]
        data = [[float(f), None if not np.isfinite(v) else float(v)] for f, v in zip(self.freq, values)]
        if self._submitting:
            self.update_data("spectrum", chart_options(dict(type="line", data=data, name="频率响应",
                        showSymbol=True, symbolSize=5), xAxis={"type": "value", "unit": "Hz"},
                        yAxis={"min": 0, "max": self.amplitude_limit, "unit": "V"}))
        else:
            self.slice.set_series_data(0, data)
        if not np.isfinite(values).any():
            self.status.setText(f"{i*8} ms   ·   缺测")
            return
        peak = np.nanargmax(values)
        self.status.setText(f"{i*8} ms   ·   峰值 {self.freq[peak]} Hz   ·   幅值 {values[peak]:.3f} V")

    def resume(self):
        for v in self._linked:
            v.set_view_range(0, self.count-1, origin="session")
            v.set_cursor(None)
        self.at = None
        super().resume()
