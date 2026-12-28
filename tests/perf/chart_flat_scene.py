# -*- coding: utf-8 -*-
"""二维公开接口负载。输入全部由测试程序构造，固定种子和数据窗口。"""

import math

import numpy as np

from InstructionX_UIKit.charts import ChartWidget
from tests.perf.chart_replay import ReplayScene

SEED = 20261228


def view_option(series, *, x=None, y=None, **extra):
    def axis(values):
        if isinstance(values, list):
            return dict(type="category", data=values)
        return dict(type="value", **(values or {}))
    return dict(animation=False, xAxis=axis(x), yAxis=axis(y),
                series=series, tooltip=dict(trigger="axis"), **extra)


class FlatScene(ReplayScene):
    """设置后只更新数据与视口，计时包含生成数据、校验和派生几何的全部开销。"""

    def __init__(self, key, profile, source):
        self.source = source
        self.window = chart = ChartWidget()
        self.targets = {key:chart}
        self.settings = dict(key=key, seed=SEED, **source.settings)
        chart.set_option(source.option())
        chart.anim.set_progress(1.)
        self.setup(profile)

    def write(self, number, stamp):
        if not self.source.send(self.window, number, stamp):
            raise RuntimeError(str(self.window.data_status()))

    def move(self, number):
        self.source.move(self.window, number)


class Input:
    """循环平移及缩放，视窗端点使用原始横坐标。"""

    def send(self, chart, number, stamp):
        return chart.submit_frame(self.frame(number), sequence=number, timestamp_ns=stamp)

    def move(self, chart, number):
        axis = chart.primary_coord().x_axis
        category = axis.type == "category"
        left = .27 + .21*math.sin(number*.019)
        width = .43 + .079*math.cos(number*.028)
        start, end = self.domain
        x = start + left*(end-start)
        y = x + width*(end-start)
        focus = x+(y-x)*(.5+.45*math.sin(number*.061))
        if category:
            x,y,focus = int(x),int(y),int(focus)
        if not chart.set_view_range(x, y) or not chart.set_cursor(focus):
            raise AssertionError((self.domain, x,y,focus))


class Waveforms(Input):
    """四路流、八路波形或带断点和阈值的联合监控。每次替换最近两万行。"""

    def __init__(self, key):
        self.key = key
        self.count = 20000
        self.lanes = {"B06":4,"D01":4,"E01":8}[key]
        self.bands = 2 if key=="D01" else 0
        self.settings = dict(lines=self.lanes, bands=self.bands, rows=self.count, step=500,
                             pulse_period=4093, missing_period=5939)
        self.domain = (0,self.count-1)
        self.x = np.arange(self.count, dtype=np.float64)

    def frame(self, number):
        at = self.x + number*self.settings["step"]
        result = {}
        for lane in range(self.lanes):
            y = np.sin((.009+lane*.002)*at+lane)+.27*np.cos(at*.033-lane)
            y[int((203+lane*509-at[0])%4093)::4093] = 1.94
            y[int((503+lane*173-at[0])%5939)::5939] = np.nan
            result[f"wave{lane}"] = y
            if lane<self.bands:
                result[f"band{lane}"] = np.column_stack((self.x,y-.22,y+.22))
        return result

    def option(self):
        f = self.frame(0)
        group = [dict(name=name,type="rangeArea" if name.startswith("band") else "line",
                      frameGroup="acquisition",data=f[name],showSymbol=False)
                 for name in sorted(f)]
        if self.bands:
            group[-1]["markLine"] = dict(data=[dict(yAxis=1.5,name="阈值")])
        return view_option(group, x=dict(min=0,max=self.count-1), y=dict(min=-2.3,max=2.3))


class LargeLine(Input):
    """在原版数据中注入尖峰和缺口，逐步从全量视口放大到窗口。"""

    def __init__(self,key):
        from tests.perf.run_large_chart_baseline import SEED, make_values
        count = {"B02":1500000,"B03":1500000,"B04":5000000,"B05":5000000}[key]
        self.values = make_values(count)
        self.center = count//2
        self.values[self.center] = 1.98
        self.values[self.center+8] = np.nan
        self.settings = dict(lines=1, rows=count, pulse=self.center, gap=self.center+8,
                             generator_seed=SEED+count)
        self.domain = (0,count-1)

    def option(self):
        return view_option([dict(type="line",name="长序列",showSymbol=False,data=self.values)],
                           y=dict(min=-2,max=2))

    def move(self,chart,number):
        level = (.5-.5*math.cos(number*.023))
        span = max(1., (self.center-1)*(.0001**level))
        center = self.center+min(span*.71,(self.center-1-span))*math.sin(number*.071)
        if not chart.set_view_range(center-span,center+span) or not chart.set_cursor(self.center):
            raise AssertionError("大图平移或游标失败")
        hit = chart.item_at(chart.primary_coord().map_point(self.center,1.98))
        if not hit or hit.get("dataIndex")!=self.center:
            raise AssertionError(f"尖峰命中错误 {hit}")


def chart_scene(key, profile):
    if key in ("B03","B05"):
        if profile!="view":
            raise ValueError("大图交互只使用 view")
        return FlatScene(key,profile,LargeLine(key))
    if key in ("B06","D01","E01"):
        return FlatScene(key,profile,Waveforms(key))
    if key in ("F01","F02","F03"):
        from tests.perf.chart_distribution_inputs import Distribution
        return FlatScene(key,profile,Distribution(key))
    if key in ("A01","A02","C02","C03"):
        from tests.perf.chart_wall_scene import Wall
        return Wall(key,profile)
    if key in ("E02","E03","H05"):
        from tests.perf.chart_spectrum_inputs import HeatView, SpectrumInput
        if key=="E02" and profile!="view":
            raise ValueError("静态热图使用 view 回放")
        return FlatScene(key,profile,HeatView() if key=="E02" else SpectrumInput())
    if key=="G01":
        from tests.perf.chart_price_input import Price
        return FlatScene(key,profile,Price())
    if key in ("H01","H02","H03","H06","H07","H08"):
        from tests.perf.chart_professional_inputs import Professional
        return FlatScene(key,profile,Professional(key))
    if key in ("H04","I01","I02","I03","I04","I05","I06"):
        from tests.perf.chart_field_inputs import PlanarField
        return FlatScene(key,profile,PlanarField(key))
    if key=="L01":
        from tests.perf.chart_laboratory import Laboratory
        return Laboratory(profile)
    raise ValueError(f"未知二维负载 {key}")
