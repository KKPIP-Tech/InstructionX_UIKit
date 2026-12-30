# -*- coding: utf-8 -*-
"""模拟行情。停牌、价格通道、均线与聚合口径归宿主，不进入组件库。"""

import numpy as np

from InstructionX_UIKit.components import Button
from .sessions import Session, chart_options


def market(frame, count=96):
    i = np.arange(count)
    p = 100+np.sin(i*.18+frame*.053)*7+np.sin(i*.62)*2+i*.09
    open_ = np.r_[p[0]-1., p[:-1]]
    close = p + np.cos(i*2.7+frame*.11)*2.
    hi = np.maximum(open_, close)+1.3+.7*np.sin(i*3.45)
    lo = np.minimum(open_, close)-1.3-.7*np.cos(i*2.23)
    bars = np.column_stack((open_, close, lo, hi)).round(2).tolist()
    volume = (np.abs(close-open_)*56+24+np.cos(i*1.8)*22).round().astype(int).tolist()
    for j in (17, 18, 51):
        if j < count:
            bars[j] = volume[j] = None
    return bars, volume


def combine(bars, volume, start, stop):
    valid = [i for i in range(start, stop) if bars[i] is not None]
    if not valid:
        return None, None
    return ([bars[valid[0]][0], bars[valid[-1]][1], min(bars[i][2] for i in valid),
             max(bars[i][3] for i in valid)], sum(volume[i] for i in valid))


class Finance(Session):
    cadence = 550
    count = 96

    def build(self):
        self.price = self.panel("price", "价格通道与 5 日均线", 0, 0)
        self.volume = self.panel("volume", "成交量   /   手", 1, 0)
        self.feature("price", "蜡烛", *((label, {1: {"hollow": hollow}}) for label, hollow in (
            ("实体", False), ("上涨空心", "up"), ("下跌空心", "down"), ("全部空心", "both"))))
        self.feature("volume", "柱宽", *((label, {0: {"barWidth": width}}) for label, width in (
            ("标准", .75), ("细柱", .4), ("满宽", 1.))))
        self.grid.setRowStretch(0, 3)
        self.grid.setRowStretch(1, 1)
        self.link(self.price, self.volume)
        self.at = self.count-1
        self.near = Button("最近 32 日", parent=self)
        self.controls.insertWidget(1, self.near)
        self.near.clicked.connect(self.zoom_recent)

    def zoom_recent(self):
        self.price.set_view_range(self.count-32, self.count-1)

    def sample(self):
        labels = [f"D{i+1}" for i in range(self.count)]
        self.bars, self.amount = market(self.phase, self.count)
        mean, limits = [], []
        for i, row in enumerate(self.bars):
            if row is None:
                mean.append(None)
                limits.append([i, None, None])
                continue
            values = [x[1] for x in self.bars[max(0, i-4):i+1] if x is not None]
            level = round(sum(values)/len(values), 2)
            mean.append(level)
            limits.append([i, level-5, level+5])
        self.update_data("price", chart_options(
            dict(type="rangeArea", name="通道", data=limits),
            dict(type="candlestick", name="价格", data=self.bars),
            dict(type="line", name="均线", data=mean, showSymbol=False),
            yAxis={"min": 84, "max": 126}, categories=labels, dataZoom=[{"type": "inside"}]))
        self.update_data("volume", chart_options(
            dict(type="bar", name="成交量", data=self.amount), categories=labels,
            dataZoom=[{"type": "inside"}]))
        self.readout(self.at)

    def readout(self, x):
        self.at = self.count-1 if x is None else min(self.count-1, max(0, int(round(x))))
        row = self.bars[self.at]
        if row is None:
            self.status.setText(f"D{self.at+1}   ·   停牌")
            return
        o, c, l, h = row
        self.status.setText(f"D{self.at+1}    开 {o:.2f}    收 {c:.2f}    低 {l:.2f}    高 {h:.2f}"
                            f"    成交 {self.amount[self.at]} 手")

    def explore(self, event):
        super().explore(event)
        a, b = int(event["start"]), int(event["end"])
        bar, volume = combine(self.bars, self.amount, a, b+1)
        self.status.setText(f"D{a+1}–D{b+1}   ·   区间成交 {volume} 手" if bar else "所选时段停牌")

    def resume(self):
        for view in self._linked:
            view.set_view_range(0, self.count-1, origin="session")
            view.set_cursor(None)
        super().resume()
