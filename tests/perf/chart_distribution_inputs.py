# -*- coding: utf-8 -*-
"""排程、瀑布与直方图。图墙的小视口和单图的全负载各自冻结规模。"""

import numpy as np

from tests.perf.chart_flat_scene import Input, SEED, view_option


class Distribution(Input):
    types = {"F01":"rangeBar","F02":"waterfall","F03":"histogram","band":"rangeArea"}

    def __init__(self, key, *, slot=None):
        self.kind = self.types[key]
        self.slot = slot or 0
        small = slot is not None
        self.count = {"F01":80 if small else 2000, "F02":32 if small else 200,
                      "F03":32 if small else 128, "band":2000}[key]
        self.settings = dict(kind=self.kind,rows=self.count,slot=slot)
        n = self.count
        self.x = np.arange(n, dtype=np.float64)
        self.xaxis = self.yaxis = None
        self.domain = (0,n-1)
        if key=="F01":
            self.lanes = 10 if small else 100
            self.settings.update(categories=self.lanes)
            self.xaxis = dict(min=0,max=1000)
            self.yaxis = [f"L{i}" for i in range(self.lanes)]
            self.domain = (0,1000)
        elif key=="F02":
            self.xaxis = [str(i) for i in range(n)]
            self.yaxis = dict(min=-90,max=170)
        elif key=="F03":
            self.xaxis = dict(min=0,max=n)
            self.domain = (0,n)
            self.raw = np.random.default_rng(SEED+self.slot).beta(2,4,10000)
            self.settings.update(samples=len(self.raw)+2)
        else:
            self.yaxis = dict(min=-2,max=2)

    def matrix(self, number):
        phase = number*.051+self.slot
        x,n = self.x,self.count
        if self.kind=="rangeBar":
            span = 1000*self.lanes/n
            a = (x//self.lanes + .18 + .15*np.sin(phase+x))*span
            b = a+span*(.36+.24*np.cos(x*.33+phase))
            # 横跨视窗的任务，两个端点均可能在窗口之外。
            a[0],b[0] = 0,1000.
            return np.column_stack((x%self.lanes,a,b))
        if self.kind=="waterfall":
            delta = 13*np.cos(x*.76+phase)+2*np.sin(x*.17-phase)
            return [dict(kind="start",value=75),
                    *(dict(kind="delta",value=v) if i%19 else dict(kind="subtotal")
                      for i,v in enumerate(delta[1:-1],1)),
                    dict(kind="total")]
        if self.kind=="histogram":
            sample = self.raw*(.76+.13*np.sin(phase))*n
            counts,edges = np.histogram(np.r_[0.,sample,float(n)],bins=np.arange(n+1))
            return np.column_stack((edges[:-1],edges[1:],counts))
        center = .61*np.sin(x*.035+phase)+.5*np.cos(x*.02-phase)
        center[(x%409)==31] = np.nan
        return np.column_stack((x,center-.42,center+.42))

    def option(self):
        return view_option([dict(name=self.kind,type=self.kind,data=self.matrix(0))],
                           x=self.xaxis,y=self.yaxis)

    def frame(self,number):
        return {self.kind:self.matrix(number)}
