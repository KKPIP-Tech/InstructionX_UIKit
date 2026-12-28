# -*- coding: utf-8 -*-
"""两万条交易记录同窗回放。量价、均线和通道由宿主在同一版本修订。"""

import numpy as np

from InstructionX_UIKit.charts import templates
from tests.perf.chart_flat_scene import Input


class Price(Input):
    def __init__(self):
        self.count = n = 20000
        self.domain = (0,n-1)
        self.last = 0
        self.windows = (5,20,60)
        self.settings = dict(trades=n,averages=self.windows,gaps=[39,40,18550,19936,19937],
                             schema="开、收、低、高，缺失日占位")
        xs = np.arange(n)
        close = 108.+20.*np.sin(xs*.013)+1.9*np.cos(xs*.11)
        self.open = close+1.7*np.sin(xs*.28)
        self.close = close.copy()
        self.close[self.settings["gaps"]] = np.nan
        self.volume = (230+70*np.sin(xs*.24)).round().astype(int)

    def levels(self,number):
        c = self.close.copy()
        c[-1] += 7.*np.sin(.17*number)
        v = self.volume.copy()
        v[-1] += round(900*(1.-np.cos(number*.07)))
        return c,v

    def series(self,number):
        c,v = self.levels(number)
        o = self.open
        candles = np.column_stack((o,c,np.minimum(o,c)-2.,np.maximum(o,c)+2.)).tolist()
        volumes = v.tolist()
        for i in self.settings["gaps"]:
            candles[i] = volumes[i] = None
        categories = [str(i) for i in range(self.count)]
        a,b = templates.price_volume(categories,candles,volumes,names=("价格","成交量"))
        means = []
        for k in self.windows:
            kernel = np.ones(k)
            count = np.convolve(np.isfinite(c),kernel)[:len(c)]
            mean = np.convolve(np.nan_to_num(c),kernel)[:len(c)]/count
            mean[~np.isfinite(c)] = np.nan
            means.append(dict(name=f"MA{k}",type="line",showSymbol=False,data=mean))
        band = np.column_stack((np.arange(len(c)),c-4.,c+4.))
        price,amount = a["series"][0],b["series"][0]
        amount.update(gridIndex=1,yAxisIndex=1)
        return [dict(type="rangeArea",name="通道",data=band),price,*means,amount]

    def option(self):
        return dict(chartStyle={"preset":"monitor"},animation=False,
                    tooltip=dict(trigger="axis"),grid=[dict(top=0,height="70%"),dict(top="71%",height="29%")],
                    xAxis=dict(type="category",data=[str(i) for i in range(self.count)]),
                    yAxis=[dict(gridIndex=0,min=70,max=150),dict(gridIndex=1,min=0)],
                    series=[dict(s,frameGroup="market") for s in self.series(0)])

    def send(self,chart,number,stamp):
        c,v = self.levels(number)
        close,op = float(c[-1]),float(self.open[-1])
        entries = {"价格":[[op,close,min(op,close)-2.,max(op,close)+2.]],
                   "成交量":[dict(open=op,close=close,up=close>=op,value=int(v[-1]))],
                   "通道":[[self.count-1,close-4.,close+4.]]}
        for k in self.windows:
            entries[f"MA{k}"] = [float(np.nanmean(c[-k:]))]
        patches = {k:dict(start=self.count-1,end=self.count,rows=value)
                   for k,value in entries.items()}
        ok = chart.patch_frame(patches,base_revision=self.last,revision=number,
                               sequence=number,timestamp_ns=stamp)
        if ok:
            self.last = number
        return ok

    def move(self, chart, number):
        width = int(30+(self.count-30)*(.5+.5*np.cos(number*.025)))
        first = int((self.count-width)*(.5+.5*np.cos(number*.011)))
        last = first+width-1
        focus = min(last,first+int(width*(.5+.49*np.sin(number*.16))))
        if not chart.set_view_range(first,last) or not chart.set_cursor(focus):
            raise AssertionError("交易域主副图窗口设置失败")
