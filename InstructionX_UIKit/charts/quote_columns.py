# -*- coding: utf-8 -*-
"""量价行修订的私有快照。同一数据版本保留两列极值和断档位置，不串联历史快照。"""

from copy import deepcopy

import numpy as np


class QuoteRows(list):
    """保留原始记录及其精度。只有成功校验的旧行才允许复用。"""

    __slots__ = ("quantity","start","end","ready","low","high","valid","extent","native",
                 "token","predecessor")

    def __init__(self, revised, previous, start, end, quantity):
        super().__init__(revised)
        self.quantity = quantity
        self.ready = False
        self.token = object()
        self.predecessor = None
        if (isinstance(previous,QuoteRows) and previous.ready and previous.quantity == quantity
                and len(previous) == len(self)):
            self.native = previous.native
            self.predecessor = previous.token
            self.start,self.end = start,end
            self.low = previous.low.copy()
            self.high = self.low if quantity else previous.high.copy()
            self.valid = previous.valid.copy()
        else:
            self.native = True
            self.start,self.end = 0,len(self)
            self.low = np.empty(len(self),float)
            self.high = self.low if quantity else np.empty(len(self),float)
            self.valid = np.empty(len(self),bool)
        self.valid[self.start:self.end] = False
        self.low[self.start:self.end] = self.high[self.start:self.end] = np.nan

    def __deepcopy__(self, memo):
        # 导出数据与跨配置复制始终得到普通列表，不暴露也不复用内部校验结果。
        return deepcopy(list(self),memo)

    def seal(self):
        for column in (self.low,self.high,self.valid):
            column.setflags(write=False)
        self.extent = None
        if self.valid.any():
            self.extent = float(np.nanmin(self.low)),float(np.nanmax(self.high))
        self.ready = True

    def intervals(self, begin, end, columns):
        """像素列边界与停牌边界取并集。端点仍为原始列表下标。"""
        n = end-begin
        edges = begin+(np.arange(columns+1,dtype=np.intp)*n+columns-1)//columns
        mask = self.valid[begin:end]
        if not mask.all():
            gaps = begin+1+np.flatnonzero(mask[1:] != mask[:-1])
            edges = np.union1d(edges,gaps)
        active = self.valid[edges[:-1]]
        return edges,active


def structured(option):
    """量价的整行缺口有别于标量 NaN。自定义覆盖的系列继续按原协议处理。"""
    if option.get("chartMode") not in ("ohlc","volume"):
        return False
    from .extensions import adapter
    from .quotes import OHLC, Volume
    return adapter(option) in (OHLC,Volume)
