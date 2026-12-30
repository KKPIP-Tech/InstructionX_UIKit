# -*- coding: utf-8 -*-
"""可选双窗格图表，共享横坐标、视窗及游标。两个控件均保留独立 QWidget 接口。"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout

from ..theme import T
from .core import ChartWidget
from .frames import _IncompleteBlocks, owned, ordinal, revise
from .schema import preflight


def _domain(option):
    axis = option.get("xAxis") or {}
    if axis.get("type") == "category":
        return "category",tuple(axis.get("data",()))
    return axis.get("scale"),axis.get("min"),axis.get("max")


class LinkedCharts(QWidget):
    """上下图可分别访问；同一批数据在返回事件循环前一起提交。"""

    frame_changed = Signal(object)
    cursor_changed = Signal(object)

    def __init__(self, parent=None, *, ratio=(3,1)):
        super().__init__(parent)
        self.top,self.bottom = ChartWidget(self),ChartWidget(self)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0,0,0,0)
        self._layout.setSpacing(T("layout.card.gap"))
        self._layout.addWidget(self.top)
        self._layout.addWidget(self.bottom)
        self.set_ratio(*ratio)
        self._busy = False
        self._revision = -1
        for chart in (self.top,self.bottom):
            chart.cursor_changed.connect(self._cursor)
            chart.view_range_changed.connect(self._range)

    def set_ratio(self, first, second):
        for k in (first,second):
            ordinal(k,"ratio",1)
        self._layout.setStretch(0,int(first))
        self._layout.setStretch(1,int(second))

    def set_options(self, top, bottom, *, preserve=False):
        for cfg in (top,bottom):
            preflight(cfg)
        if _domain(top)!=_domain(bottom):
            raise ValueError("双图横轴定义必须一致")
        bounds = self.top._links.bounds if preserve else None
        cursor = self.top._links.cursor if preserve else None
        self._busy = True
        try:
            for chart,option in zip((self.top,self.bottom),(top,bottom)):
                chart.set_option(option)
                if bounds:
                    chart.set_view_range(*bounds)
                if cursor is not None:
                    chart.set_cursor(cursor)
            self._revision = -1
        finally:
            self._busy = False

    def set_data(self, top, bottom, *, revision):
        """同一固定横轴下更新两个单系列的数据。序号不递增时拒绝整帧。"""
        revision = ordinal(revision,"revision")
        if revision<=self._revision:
            return False
        changes = []
        for view,data in ((self.top,top),(self.bottom,bottom)):
            if len(view.series_renderers)!=1:
                raise ValueError("双图数据帧需要每图一个系列")
            r, = view.series_renderers
            i = r._series_index
            if revision<=view._frames.revisions.get(i,-1):
                return False
            entry = {i:(owned(data),revision)}
            view._validate_batch(entry)
            changes.append(entry)
        if len(top)!=len(bottom):
            raise ValueError("上下输入的长度不同")
        dom = _domain(self.top._option)
        if dom[0]=="category":
            if len(top)!=len(dom[1]):
                raise ValueError("量价长度与横轴不匹配")
            if (self.top.series_renderers[0].opt.get("chartMode")=="ohlc"
                    and self.bottom.series_renderers[0].opt.get("chartMode")=="volume"):
                from .financial import _valid, _prices
                entries = next(iter(changes[1].values()))[0]
                for i,(price,volume) in enumerate(zip(top,entries)):
                    if _valid(price,False)!=(volume is not None):
                        raise ValueError("停牌缺口未对齐")
                    if volume is not None:
                        a,b = _prices(price)[:2]
                        volume.update(open=a,close=b,up=b>=a)
            elif any((a is None)!=(b is None) for a,b in zip(top,bottom)):
                raise ValueError("停牌缺口未对齐")
        else:
            from .core import parse_data_point
            for i,(a,b) in enumerate(zip(top,bottom)):
                if parse_data_point(a,i)[0]!=parse_data_point(b,i)[0]:
                    raise ValueError(f"两图横坐标不一致，行 {i}")
        for view,change in zip((self.top,self.bottom),changes):
            view._frames.apply(view,change)
        self._revision = revision
        self.frame_changed.emit(revision)
        return True

    def patch_data(self, top, bottom, *, base_revision, revision):
        """以同一基准帧修订上下单系列，复用全帧的对齐和缺口校验。"""
        base = ordinal(base_revision, "base_revision")
        revision = ordinal(revision, "revision")
        if base != max(0,self._revision) or revision <= base:
            return False
        data = []
        for view,patch in ((self.top,top),(self.bottom,bottom)):
            if len(view.series_renderers)!=1:
                raise ValueError("双图修订需要每图一个系列")
            renderer, = view.series_renderers
            if (renderer._series_index in view._frames.retained or
                    view.data_status()["revisions"].get(renderer._series_index,0) != base):
                return False
            try:
                data.append(revise(renderer.opt.get("data",[]),patch))
            except _IncompleteBlocks:
                return view._frames.reject("incomplete-blocks")
        return self.set_data(*data,revision=revision)

    def reset_data_source(self):
        """取消两个视口的旧通道和序号域，保留当前图、范围与游标。"""
        self._revision = -1
        return self.top.reset_data_source(), self.bottom.reset_data_source()

    def _target(self):
        return self.bottom if self.sender() is self.top else self.top

    def _cursor(self,event):
        if not self._busy:
            self._busy = True
            try:
                self._target().set_cursor(event["x"],origin=self.sender())
            finally:
                self._busy = False
            self.cursor_changed.emit(dict(event))

    def _range(self,event):
        if not self._busy:
            self._busy = True
            try:
                self._target().set_view_range(event["start"],event["end"],origin=self.sender())
            finally:
                self._busy = False

    def on_ui_deactivated(self):
        self.top.on_ui_deactivated()
        self.bottom.on_ui_deactivated()

    def on_ui_activated(self):
        self.top.on_ui_activated()
        self.bottom.on_ui_activated()
