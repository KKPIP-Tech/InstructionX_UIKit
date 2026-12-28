# -*- coding: utf-8 -*-
"""行情视图几何和宿主可选的快照合并工具。交易日历、更新频率和复权由宿主决定。"""

from math import isfinite
from numbers import Integral

from .extensions import Layer, mode
from .frames import rows
from .quote_columns import QuoteRows


def levels(data):
    values = {}
    for i,(price,quantity) in enumerate(data):
        if not isfinite(price) or not isfinite(quantity) or quantity < 0:
            raise ValueError(f"价档 {i} 需要有限报价和非负数量")
        if quantity:
            values[price] = i,quantity
        else:
            values.pop(price,None)
    return values


class DepthBook:
    """档位数量为更新后的绝对量，零删除。出现缺号必须换入完整快照。"""

    def __init__(self, bids, asks, *, sequence):
        self.replace(bids,asks,sequence=sequence)

    def replace(self,bids,asks,*,sequence):
        if not isinstance(sequence,Integral) or sequence < 0:
            raise ValueError("序号需要非负整数")
        def side(data):
            return {price:qty for price,(_,qty) in levels(data).items()}
        self.bids,self.asks = side(bids),side(asks)
        self.sequence = sequence
        self.needs_snapshot = False

    def apply(self, bids=(), asks=(), *, sequence):
        if not isinstance(sequence,Integral) or sequence < 0:
            raise ValueError("序号需要非负整数")
        if self.needs_snapshot or sequence<=self.sequence:
            return False
        if sequence != self.sequence+1:
            self.needs_snapshot = True
            return False
        def merge(before,changes):
            result = before.copy()
            for price,quantity in changes:
                if not isfinite(price) or not isfinite(quantity) or quantity < 0:
                    raise ValueError("价档需要有限报价和非负数量")
                if not quantity:
                    result.pop(price,None)
                else:
                    result[price]=quantity
            return result
        self.bids,self.asks = merge(self.bids,bids),merge(self.asks,asks)
        self.sequence = sequence
        return True

    def option(self,**kwargs):
        from .templates import depth_book
        return depth_book(self.bids.items(), self.asks.items(), **kwargs)


def ohlc(data, *, start=0):
    for i,row in enumerate(rows(data),start):
        if isinstance(row,dict):
            row = row.get("value")
        if row is not None and not hasattr(row, "__len__"):
            raise ValueError(f"data[{i}] 需要开收低高四个值或空档")
        if row is None or not len(row) or all(v is None for v in row):
            continue
        if len(row)!=4 or any(v is None or not isfinite(v) for v in row):
            raise ValueError(f"data[{i}] 需要开收低高四个值或空档")
        a,b,low,high = row
        if not low<=min(a,b)<=max(a,b)<=high:
            raise ValueError(f"data[{i}] 最高最低价未覆盖开收价")
        yield i,a,b,low,high


def aggregate(price,volume,groups):
    """每段为半开区间。分组由宿主指定，成交量必须是区间增量。"""
    if len(price)!=len(volume):
        raise ValueError("量价行数不相等")
    parsed = {i:(a,b,lo,hi) for i,a,b,lo,hi in ohlc(price)}
    candles,volumes,last = [],[],0
    for start,end in groups:
        if not last<=start<end<=len(price):
            raise ValueError("区间需要按序、不重叠且位于量价序列内")
        last = end
        values, quantity = [],0
        for i in range(start,end):
            row = parsed.get(i)
            qty = volume[i]
            if row is None and qty is None:
                continue
            if row is None or qty is None or not isfinite(qty) or qty<0:
                raise ValueError(f"量价数据不一致，行 {i}")
            quantity += qty
            values.append(row)
        candles.append([values[0][0],values[-1][1],min(row[2] for row in values),
                        max(row[3] for row in values)] if values else None)
        volumes.append(quantity if values else None)
    return candles, volumes


class _PriceLayer(Layer):
    def hit_test(self,pos):
        from .quote_batches import _HitRows
        if isinstance(self._hits,_HitRows):
            return self._hits.at(pos)
        return super().hit_test(pos)


@mode("candlestick","ohlc")
class OHLC(_PriceLayer):
    @staticmethod
    def validate(opt,option):
        data = opt.get("data",[])
        if isinstance(data,QuoteRows) and not data.quantity:
            if not data.ready:
                for i,_,_,low,high in ohlc(data[data.start:data.end],start=data.start):
                    data.valid[i] = True
                    data.low[i],data.high[i] = low,high
                    # 非原生浮点价格仍按原对象比较和返回，避免大整数或十进制价格舍入。
                    if type(low) is not float or type(high) is not float:
                        data.native = False
                data.seal()
        else:
            for _ in ohlc(data):
                pass
        for key in ("tickLength","wickWidth","bodyWidth"):
            if key in opt and (not isfinite(opt[key]) or opt[key]<=0):
                raise ValueError(f"{key} 需要正数")

    def build(self,geom):
        from .financial import quote_layer
        quote_layer(self,geom,quantity=False)

    def value_at_index(self,index):
        from .financial import lookup
        return lookup(self,index)


@mode("bar","volume")
class Volume(_PriceLayer):
    _quote_volume = True

    @staticmethod
    def validate(opt,option):
        data = rows(opt.get("data",[]))
        cached = isinstance(data,QuoteRows) and data.quantity
        if cached and data.ready:
            return
        start,end = (data.start,data.end) if cached else (0,len(data))
        for i in range(start,end):
            row = data[i]
            if row is None:
                continue
            if not isinstance(row,dict) or not isfinite(row.get("value",float("nan"))) or row["value"]<0:
                raise ValueError("成交量需要非负数")
            if "up" not in row or not all(isfinite(row[k]) for k in ("open","close") if k in row):
                raise ValueError("成交量需要涨跌方向和有效的对照价")
            if cached:
                data.valid[i] = True
                data.low[i] = row["value"]
        if cached:
            data.seal()

    def build(self,geom):
        from .financial import quote_layer
        quote_layer(self,geom,quantity=True)

    def value_at_index(self,index):
        from .financial import lookup
        return lookup(self,index)
