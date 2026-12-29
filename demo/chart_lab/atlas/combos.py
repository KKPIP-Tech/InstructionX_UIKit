# -*- coding: utf-8 -*-
"""图鉴 083 至 094。组合模板以调用方的业务输入生成基础图层。"""

from statistics import NormalDist

import numpy as np

from InstructionX_UIKit import theme
from InstructionX_UIKit.charts import templates

from .analysis import _ramp
from .classic import _prices


def sparkline(frame, *, endpoint=True, limits=(0,560), search=None, publish=None, billing=None,
              size=7, line_width=None, smooth=False, marker="circle"):
    """三条服务流量使用同一量程。可单独标记最后一个实测样本。"""
    x = np.arange(96)+frame
    option = None
    for i,name in enumerate(("检索","发布","计费")):
        a = 370.-135.*i+32.*np.sin(.21*x+i)+16.*np.cos(.68*x-i)
        points = (a+94.*np.exp(-((x%72-21.-7*i)/4.)**2)).round().tolist()
        line = templates.sparkline(points,name=name,limits=limits,endpoint=endpoint,color=(search,publish,billing)[i])
        curve = line["series"][0]
        if line_width is not None:
            curve["lineStyle"] = dict(width=line_width)
        if smooth:
            curve["smooth"] = True
        if endpoint:
            dot = line["series"][1]
            dot.update(name=name+"末点",symbolSize=size)
            if marker != "circle":
                dot["symbol"] = marker
        if option is None:
            option = line
        else:
            option["series"].extend(line["series"])
    return option


def percentBar(frame, *, order=None, label_min=14):
    """先汇总各地区渠道原值，再按地区独立归一化。"""
    regions = ["东北","华北","华东","华中","华南","西北","西南"]
    channels = {k:[round(136+67*np.cos(i*1.62+j+frame*.19)+27*j)
                   for i in range(len(regions))] for j,k in enumerate(("门店","线上","分销"))}
    return templates.percent_bar(regions,channels,order=order,label_min=label_min)


def pareto(frame, *, target=.8, view="dual"):
    """按缺陷数降序排列。累计占比首次达到目标的类别由模板定位。"""
    counts = [252,168,106,82,55,34,17,9]
    labels = ["尺寸","表面","偏心","装配","涂层","强度","标签","包装"]
    rows = [(key,100*n+round(100*min(12,n*.15)*np.sin(i+frame*.3)))
            for i,(key,n) in enumerate(zip(labels,counts))]
    result = templates.pareto(rows,names=("缺陷数","累计占比"),target=target,dual_axis=view=="dual")
    if view == "dual":
        return result
    if view == "frequency":
        return result[0]
    curve = result[1]
    if len(curve["series"]) > 1:
        curve["series"][1]["name"] = "首次达标"
    return curve


def population(frame, *, gap=12., width="76%"):
    """各年龄段人数按万人计，左右两组人数均为非负数，量程左右对称。"""
    rows = []
    for i,v in enumerate([35,47,52,65,87,83,69,74,77,88,72,56,46,30,22,16,9]):
        a = round(v*(1.01+.08*np.cos(.7*i+frame*.19)),3)
        b = round(v*(.95+.013*i+.09*np.sin(.64*i+frame*.18)),3)
        rows.append((f"{i*5}–{i*5+4}" if i<16 else "80+",a,b))
    opt = templates.population(rows,names=("男","女"),gap=gap,width=width)
    opt["xAxis"].update(min=-115,max=115,name="万人")
    return opt


def progressRing(frame, *, start_angle=90, width=14, gap=4, target_scale=1., no_target=False):
    """四条产线各有独立的实绩和目标。悬停圆环核对完成比例。"""
    items = [dict(name=f"{k} 线",value=round((.86-.14*i+.12*np.sin(i+frame*.24))*target),
                  target=0 if no_target and k == "D" else round(target*target_scale))
             for i,(k,target) in enumerate(zip("ABCD",[960,820,690,1080]))]
    return templates.progress_ring(items,start_angle=start_angle,width=width,gap=gap)


def controlChart(frame, *, center=20., tolerance=.1, symbol_size=9):
    """按工艺要求给定控制线，越限样本可以按原序号回查。"""
    x = np.arange(48)
    data = 20.+.036*np.sin(x*.53+frame*.18)+.021*np.sin(x*1.71)
    data[[8,23,38]] += [.17,-.18,.2]
    opt = templates.control_chart(data,center=center,low=center-tolerance,high=center+tolerance,
                                  symbol_size=symbol_size,
                                  names=("测量","中心","下限","上限","越限"))
    opt["yAxis"] = dict(name="mm",min=19.7,max=20.3)
    return opt


def qqPlot(frame, *, reference=(1.,0.), tails=(.05,.95), tail_symbol="diamond", symbol_size=7.,
           middle="circle", tail_color=None):
    """使用相同的分位位置配对样本和理论分位数，突出两端偏差。"""
    normal = NormalDist()
    x = np.array([normal.inv_cdf((i+.5)/80) for i in range(80)])
    y = np.sort(x+.055*x**3+.09*np.sin(x*5.+.26*frame))
    opt = templates.qq_plot(np.column_stack((x,y)),name="残差",reference_name="参考线" if reference!=(1.,0.) else "标准正态",
                             reference=reference,tails=tails,tail_symbol=tail_symbol,symbol_size=symbol_size)
    for item in opt["series"][1]["data"]:
        if tails[0] < item["details"]["probability"] < tails[1]:
            item["symbol"] = middle
        elif tail_color:
            item["color"] = tail_color
    return opt


def _signals(frame):
    """矩阵与点选散点图共用同一窗口、变量顺序和样本。"""
    names = ["转速","流量","温度","压力","电流","振动"]
    x = np.linspace(0,12,140)
    a = np.sin(x)
    b = np.cos(x*.63+frame*.14)
    return names, np.array([a,a+b*.3,b,b*.83-a*.58,a+.85*np.sin(3.*x),-b+.58*np.cos(x)])


def correlation(frame, *, precision=2, negative=None, neutral=None, positive=None, missing=False):
    """六组设备指标按相同时间窗求相关系数，以零为色阶中心。"""
    names, samples = _signals(frame)
    coef = np.corrcoef(samples)
    cells = [[i, j, None if missing and 5 in (i, j) else float(coef[j,i])]
             for j in range(6) for i in range(6)]
    colors = None
    if negative or neutral or positive:
        colors = (negative or theme.T("color.primary"),neutral or theme.T("color.bg.elevated"),
                  positive or theme.T("color.danger"))
    return templates.correlation(names,cells,name="相关系数",precision=precision,colors=colors)


def depthBook(frame, *, opacity=.25, spread=True):
    """同一快照的买卖档分别从最优报价向外累计。"""
    def side(sign):
        return [[round(23.+sign*.01*(i+1),2),round(35+23*np.sin(i*.44+sign*frame*.23)+i*.9)]
                for i in range(32)]
    return templates.depth_book(side(-1),side(1),names=("买入","卖出"),opacity=opacity,spread=spread)


def ohlcBar(frame, *, tick_length=8., wick_width=1.5):
    """按日期排列商品四价，左侧短线表示开盘价，右侧为收盘价。"""
    days,data = _prices(frame,32)
    opt = templates.ohlc_bar(days,data,name="商品",tick_length=tick_length,wick_width=wick_width)
    opt["yAxis"] = dict(min=20,max=42,name="元 / 吨")
    return opt


def windRose(frame, *, calm=4., maximum=20., gap=.12, sectors=16, cutoffs=(3, 6)):
    """风频按方向和风速分档统计，静风占比单列。"""
    directions = ["北","北东北","东北","东东北","东","东东南","东南","南东南",
                  "南","南西南","西南","西西南","西","西西北","西北","北西北"]
    x = np.arange(16)*np.pi/8.
    weights = np.array([(.8+.64*np.cos(2.*x-.9+frame*.06)+.12*np.cos(i+x))**(i+1)
                        for i in range(3)])
    values = weights/weights.sum()*(100.-calm)
    # 合并相邻风向的频率，北向跨过首尾。聚合的量程同步扩大，避免截断峰值。
    span = len(directions)//sectors
    if span > 1:
        directions = directions[::span]
        values = np.roll(values, span//2, axis=1).reshape(3, sectors, span).sum(axis=2)
    lo, hi = cutoffs
    if cutoffs != (3, 6):
        # Demo 假设每个原始档内 1 m/s 子档等频，以便重新划分风速档。
        bins = np.repeat(values/3., 3, axis=0)
        values = (bins[:lo].sum(axis=0), bins[lo:hi].sum(axis=0), bins[hi:].sum(axis=0))
    names = (f"0–{lo} m/s", f"{lo}–{hi} m/s", f"{hi}+ m/s")
    return templates.wind_rose(directions, dict(zip(names, values)),
                               calm=calm, maximum=maximum*span, gap=gap)


def filledArea(frame, *, baseline=200., missing=True, gradient=None):
    """蓄水量以指定基线填充，仪表断报时在缺口两侧分别闭合。"""
    values = [round(680-225*np.cos(i*.48+.14*frame)+52*np.sin(i*.92)) for i in range(24)]
    if missing:
        values[13] = None
    labels = [f"{1+i//12} 年 {1+i%12} 月" for i in range(24)]
    opt = templates.filled_area(values,categories=labels,name="蓄水量",baseline=baseline,
                                area_style=dict(opacity=.36,**_ramp(gradient)),line_style=dict(width=2.5))
    opt["yAxis"] = dict(min=200,max=1050,name="万 m³")
    return opt
