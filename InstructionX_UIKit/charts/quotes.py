# -*- coding: utf-8 -*-
"""行情视图几何和宿主可选的快照合并工具。交易日历、更新频率和复权由宿主决定。"""

from math import isfinite
from numbers import Integral

from PySide6.QtCore import QPointF, QRectF

from ..theme import T
from .extensions import Layer, mode
from .frames import rows
from .primitives import ink, rectangle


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


def ohlc(data):
    for i,row in enumerate(rows(data)):
        if isinstance(row,dict):
            row = row.get("value")
        if row is None or not len(row) or all(v is None for v in row):
            continue
        if len(row)!=4 or not all(map(isfinite,row)):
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


@mode("candlestick","ohlc")
class OHLC(Layer):
    @staticmethod
    def validate(opt,option):
        list(ohlc(opt.get("data",[])))
        for key in ("tickLength","wickWidth","bodyWidth"):
            if key in opt and (not isfinite(opt[key]) or opt[key]<=0):
                raise ValueError(f"{key} 需要正数")

    def build(self,geom):
        self._indexed = {}
        c,p = self._coord,geom.plot
        band = c.x_axis.band_width(0.,p.width()) or p.width()/max(1,len(self.opt["data"]))
        length = min(self.opt.get("tickLength",9.),band*.42)
        width = self.opt.get("wickWidth",1.5)
        for i,a,b,low,high in ohlc(self.opt.get("data",[])):
            center = c.map_point(i,low)
            top = c.map_point(i,high)
            left = c.map_point(i,a)
            right = c.map_point(i,b)
            color = ink(self.opt.get("colorUp" if b>=a else "colorDown"),
                        T("color.danger" if b>=a else "color.success"))
            geom.line([top,center],color,width)
            if self.opt.get("ticks",True):
                geom.line([left-QPointF(length,0),left],color,width)
                geom.line([right,right+QPointF(length,0)],color,width)
            else:
                body = min(self.opt.get("bodyWidth",20.),band*.65)
                box = QRectF(left.x()-body/2,min(left.y(),right.y()),body,max(1.,abs(left.y()-right.y())))
                hollow = self.opt.get("hollow",False) and b>a
                geom.box(box,ink(T("color.bg.canvas")) if hollow else color,color,width)
            rect = QRectF(top.x()-length,top.y()-2,length*2,center.y()-top.y()+4)
            categories = c.x_axis._all_categories
            self.hit(rectangle(rect),i,[a,b,low,high],right,x=i,rawValue=[a,b,low,high],
                     time=categories[i] if i<len(categories) else i)
            self._indexed[i] = self._hits[-1][1]

    def value_at_index(self,index):
        return self._indexed.get(self._full_index(index))


@mode("bar","volume")
class Volume(Layer):
    @staticmethod
    def validate(opt,option):
        for row in rows(opt.get("data",[])):
            if row is not None and (not isfinite(row["value"]) or row["value"]<0):
                raise ValueError("成交量需要非负数")

    def build(self,geom):
        self._indexed = {}
        c = self._coord
        width = c.x_axis.band_width(0,geom.plot.width())*.65
        for i,row in enumerate(rows(self.opt.get("data",[]))):
            if row is None:
                continue
            y,up = row["value"],row["up"]
            color = ink(self.opt.get("colorUp" if up else "colorDown"), T("color.danger" if up else "color.success"))
            a,b = c.map_point(i,y), c.map_point(i,0)
            box = QRectF(a.x()-width*.5,a.y(),width,max(b.y()-a.y(),1.))
            geom.box(box,ink(color,opacity=.72))
            self.hit(rectangle(box),i,y,a,x=i,rawValue=y,up=up)
            self._indexed[i] = self._hits[-1][1]

    def value_at_index(self,index):
        return self._indexed.get(self._full_index(index))
