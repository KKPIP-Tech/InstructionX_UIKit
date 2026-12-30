# -*- coding: utf-8 -*-
"""监控示例。区间、阈值及定位规则由宿主定义。"""

import numpy as np

from InstructionX_UIKit.charts.series_distribution import histogram_bins
from .sessions import Session, chart_options


class Monitor(Session):
    cadence = 180

    def build(self):
        self.timeline = self.panel("trend", "响应时间   /   ms", 0, 0)
        self.hist = self.panel("hist", "延迟分布   /   次", 0, 1)
        self.feature("trend", "实测",
                     ("折线", {1: dict(showSymbol=False, smooth=False, step=False)}),
                     ("测点", {1: dict(showSymbol=True, smooth=False, step=False)}),
                     ("平滑", {1: dict(showSymbol=False, smooth=True, step=False)}),
                     ("阶梯", {1: dict(showSymbol=False, smooth=False, step="middle")}))
        self.feature("hist", "箱框", *((text, {0: {"itemStyle": {"borderWidth": value}}})
                                  for text, value in (("细线", 1.), ("隐藏", 0.), ("加粗", 3.))))
        self.hist.item_clicked.connect(self.locate)
        self.grid.setColumnStretch(0, 5)
        self.grid.setColumnStretch(1, 2)
        self.following = True
        self.link(self.timeline)
        self.status.setText("选择分布柱定位采样时段，滚轮可查看历史记录。")

    def sample(self):
        x = np.arange(240) + self.phase
        pulse = np.maximum(0., 1.-np.abs((x-4+15.5) % 31-15.5))
        mean = 42+11*np.sin(x/13.)+4*np.cos(x/4.5)
        y = mean+5*np.sin(x*.7)+24*pulse+8*np.cos(x/2.8)
        self.x, self.y = x, y
        self.update_data("trend", chart_options(
            dict(type="rangeArea", name="参考区间", data=np.column_stack((x, mean-8, mean+8))),
            dict(type="line", name="实测", data=np.column_stack((x, y)), showSymbol=False,
                 markLine={"data": [{"yAxis": 65, "name": "上限"}]}),
            yAxis={"min": 0, "max": 100}, dataZoom=[{"type": "inside"}]))
        self.update_data("hist", chart_options(
            dict(type="histogram", name="样本数", data=histogram_bins(y, np.arange(0., 101., 10.))),
            tooltip={"trigger": "item"}, xAxis={"name": "ms"}))
        if self.following:
            self.timeline.set_view_range(x[-100], x[-1], origin="session")

    def readout(self, x):
        if x is not None:
            i = int(round(x-self.x[0]))
            if 0 <= i < len(self.x):
                self.status.setText(f"采样 {self.x[i]:.2f}    {self.y[i]:.2f} ms")

    def locate(self, hit):
        l, h = hit["bounds"]
        found = self.x[(self.y >= l) & (self.y < h if not hit["rightClosed"] else self.y <= h)]
        if len(found):
            self.set_paused(True)
            self.following = False
            self.timeline.set_view_range(found[0]-2, found[-1]+2, origin="session")
            self.timeline.set_cursor(found[0], origin="session")
            self.status.setText(f"{l:g}–{h:g} ms  ·  {len(found)} 次  ·  首次出现在采样 {found[0]:.2f}")

    def explore(self, event):
        self.following = False
        super().explore(event)

    def resume(self):
        self.following = True
        self.timeline.set_cursor(None)
        self.status.setText("跟随最新 100 个样本")
        super().resume()

    def toggle(self):
        if self.paused:
            self.resume()
        else:
            self.set_paused(True)
