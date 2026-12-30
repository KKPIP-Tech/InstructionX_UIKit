# -*- coding: utf-8 -*-
"""图鉴 105 至 120。坐标、标记、交互和文字组件使用原有的配置入口。"""

from datetime import date, timedelta

import numpy as np

from InstructionX_UIKit import theme

from .analysis import _one, _option
from .classic import _prices, heatmap as _heatmap


def _scale(maximum, low, high):
    option = dict(min=0,max=maximum,orient="vertical")
    if low or high:
        option["inRange"] = dict(colors=[low or theme.T("color.primary.subtle"),high or theme.T("color.primary")])
    return option


def _months():
    return [f"{i+1}月" for i in range(12)]


def grid(frame):
    """交付量按万台计，与计划使用同一组横向类目。悬停对照同月读数。"""
    plan = [75,96,102,120,110,105,128,132,120,146,152,165]
    actual = [n+round(17*np.sin(.22*frame+i),3) for i,n in enumerate(plan)]
    return _option(dict(type="bar",name="交付",data=actual),
                   dict(type="line",name="计划",data=plan,lineStyle=dict(width=2.6)),
                   x=_months(),y=dict(name="万台",unit="万台",min=0,max=200),
                   grid=dict(left=62,top=34,right=46,bottom=54),tooltip=dict(trigger="axis"))


def polar(frame, *, start=0, clockwise=True):
    """两个季节按同一组方位统计风频，默认从正北顺时针排列。"""
    directions = ["北","东北","东","东南","南","西南","西","西北"]
    # 把方位和对应的测值一起排列，保持同一方向上的悬停比较。
    order = [(start+(i if clockwise else -i)) % 8 for i in range(8)]
    directions = [directions[i] for i in order]
    series = []
    for i,k in enumerate(("夏季","冬季")):
        theta = np.arange(8)*np.pi/4+.5+frame*.06+i*2.9
        v = 1.+.82*np.sin(theta)+.12*np.sin(theta*3)
        series.append(dict(type="line",coordinateSystem="polar",name=k,unit="%",
                           areaStyle=dict(opacity=.16),data=[[d,float(f)] for d,f in zip(directions,v[order]/v.sum()*100)]))
    return _option(*series,polar=dict(shape="circle"),tooltip=dict(trigger="axis"),
                   angleAxis=dict(type="category",data=directions),
                   radiusAxis=dict(type="value",min=0,max=30))


def singleAxis(frame):
    """对照两班在同一成绩轴上的得分分布。"""
    rng = np.random.default_rng(7)
    groups = []
    for i,name in enumerate(("一班","二班")):
        scores = np.clip(rng.normal(67.+10*i+4*np.sin(.21*frame+i),9.,26),40.,100.)
        groups.append(dict(type="scatter",coordinateSystem="singleAxis",name=name,unit="分",
                           symbolSize=12,offset=18*(2*i-1),data=scores.round(1).tolist()))
    return _option(*groups,singleAxis=dict(left=42,right=42,min=40,max=100,name="分数"))


def calendar(frame, *, low=None, high=None):
    """按自然日聚合的提交量。空白日期未上报，零值表示当天无提交。"""
    start = date(2026,5,1)
    daily = []
    for n in range(123):
        d = start+timedelta(days=n)
        count = round((1 if d.weekday()<5 else .18)*(8+6*np.sin(.65*n+.22*frame)+2*np.sin(n*1.2)))
        if n not in (11,30,78):
            daily.append([d.isoformat(),count])
    return _option(dict(type="heatmap",name="提交",unit="次",data=daily,coordinateSystem="calendar"),
                   calendar=dict(range=["2026-05-01","2026-08-31"],wrap=True,cellSize=36),
                   visualMap=_scale(16,low,high))


def markArea(frame):
    """会员活动区间默认锚定三月至六月，比较前后几个月的新增会员数。"""
    data = [round(180+22*i+32*np.sin(.3*frame+i)+145*(2<=i<=5)) for i in range(12)]
    span = [[dict(xAxis="3月",name="活动期"),dict(xAxis="6月")]]
    return _one("line","新增会员",data,x=_months(),y=dict(name="人",unit="人",min=0,max=520),
                markArea=dict(data=span),lineStyle=dict(width=2.4))


def markPoint(frame):
    """默认标出七天负载的最大值与最小值。切到下一帧后重新计算极值。"""
    data = [round(59+26*np.sin(frame*.3+i)+7*np.cos(2*i),2) for i in range(7)]
    return _one("line","负载",data,x=[f"周{s}" for s in "一二三四五六日"],y=dict(name="%",unit="%",min=0,max=112),
                markPoint=dict(data=[dict(type="min",name="谷值"),dict(type="max",name="峰值")]))


def markLine(frame):
    """八条产线的滑动平均产量。初始虚线位于每小时 75 件。"""
    data = [round(75+18*np.sin(i*.8+frame*.23),2) for i in range(8)]
    return _one("bar","时产量",data,x=[f"{s} 线" for s in "ABCDEFGH"],y=dict(min=0,max=110,name="件",unit="件"),
                markLine=dict(data=[dict(name="目标",yAxis=75)],lineStyle=dict(type="dashed")))


def graphic(frame, *, border=False):
    """在圆环中央叠加状态说明，圆环按任务的完成百分比分配角度。"""
    n = round(57+31*np.sin(frame*.18),2)
    items = [dict(name="已完成",value=n),dict(name="待完成",value=100-n)]
    caption = [dict(type="rect",left="center",top="center",shape=dict(x=-63,y=-20,width=126,height=40,r=8)),
               dict(type="circle",left="center",top="center",shape=dict(cx=-44,r=5)),
               dict(type="text",left="center",top="center",shape=dict(x=-30,y=-11),
                    style=dict(text="任务进度",fontSize=16))]
    if border:
        caption[0]["style"] = dict(stroke=theme.T("color.border"))
    return _option(dict(type="pie",name="任务",data=items,valueFormat=dict(unit="%",precision=2),radius=["53%","79%"]),graphic=caption)


def dataZoom(frame, *, mode="both", start=25, end=75):
    """全天用电功率。拖动滑块改变范围，图内滚轮缩放。"""
    x = np.arange(288)
    y = 115.-72*np.cos((x-12)*np.pi/144)+13*np.sin(x*.23+.2*frame)+19*np.sin(x*.04)
    zoom = []
    if mode != "inside":
        zoom.append(dict(type="slider",start=start,end=end))
    if mode != "slider":
        zoom.append(dict(type="inside") if zoom else dict(type="inside",start=start,end=end))
    return _option(dict(type="line",name="功率",data=y.round(1).tolist(),showSymbol=False,
                        areaStyle=dict(opacity=.22)),x=[f"{n//12:02d}:{5*(n%12):02d}" for n in x],
                   y=dict(name="kW",unit="kW",min=0,max=245),tooltip=dict(trigger="axis"),
                   dataZoom=zoom)


def brush(frame):
    """框选成绩区间，观察选区内外样本的透明度变化。"""
    rng = np.random.default_rng(33)
    x = np.clip(rng.normal(72.,10.,108),39.,99.)
    y = np.clip(21.+.74*x+rng.normal(0.,7.,len(x))+5*np.sin(.24*frame+x),35.,100.)
    return _option(dict(type="scatter",name="成绩",unit="分",data=np.column_stack((x,y)).round(1).tolist(),symbolSize=10),
                   x=dict(type="value",name="语文",unit="分",min=30,max=100),y=dict(name="数学",min=30,max=100),
                   brush=dict(toolbox=["rect","clear"],outOfBrush=dict(opacity=.2)))


def visualMap(frame, *, low=None, high=None):
    """同一组客流值在固定色阶上比较，工作日与周末共享量程。"""
    opt = _heatmap(frame)
    series = opt["series"][0]
    for key in ("colorScale","label","gap","itemStyle"):
        series.pop(key)
    opt["visualMap"] = _scale(140,low,high)
    return opt


def timeline(frame, *, kind="bar", width=None, tint=None, labels=False, curve=False):
    """点选季度节点切换整组销售数据。每个季度都有完整系列配置。"""
    periods = []
    for j in range(4):
        data = [round(240+35*j+18*i+85*np.sin(i+j+frame*.23)) for i in range(6)]
        layer = dict(type=kind,name="销售额",data=data)
        if kind == "bar":
            if width is not None:
                layer["barWidth"] = width
            if labels:
                layer["label"] = dict(show=True)
        else:
            layer.update(showSymbol=True,smooth=curve)
        if tint:
            layer["color"] = tint
        periods.append(dict(series=[layer]))
    return _option(*periods[0]["series"],x=["东区","西区","中区","北区","南区","新区"],
                   y=dict(name="万元",unit="万元",min=0,max=540),timeline=dict(data=["一季度","二季度","三季度","四季度"],
                   autoPlay=False,playInterval=1200),options=periods)


def toolbox(frame):
    """通过工具箱选择区间、恢复范围或导出当前价格图。"""
    days,candles = _prices(frame)
    return _option(dict(type="line",name="收盘价",data=[v[1] for v in candles]),
                   x=days,y=dict(name="元",unit="元",min=20,max=38),dataZoom=[dict(type="inside")],
                   toolbox=dict(feature=["saveAsImage","dataZoom","restore"]))


def title(frame):
    """主标题标明指标，副标题提供统计周期和单位。"""
    data = [round(760+185*np.sin(i*1.53+frame*.19)) for i in range(6)]
    return _option(dict(type="bar",name="月产量",unit="件",data=data),
                   x=["冲压","切削","焊装","涂装","装配","检测"],y=dict(min=0,max=1100),
                   title=dict(text="各车间产量",subtext="2026 年 7 月  ·  件",left="center"))


def legend(frame, *, extra=False):
    """点选图例切换团队显隐。十组示例在窄窗口下自动换行。"""
    names = ["设计", "开发", "验证", "交付"]
    if extra:
        names.extend(("用户研究与访谈", "图形与交互设计", "前端工程与集成",
                      "基础设施与运维", "质量保证与评审", "客户服务与支持"))
    groups = [dict(type="bar",name=k,stack="work",data=[
        round(150.+75.*np.sin(frame*.22+i+j)) for i in range(12)])
        for j,k in enumerate(names)]
    return _option(*groups,x=_months(),y=dict(name="小时",unit="小时",min=0,max=1750 if extra else 855),legend=dict(show=True),
                   tooltip=dict(trigger="axis"))


def tooltip(frame):
    """沿横轴悬停，对照同月两个地区的订单数量。"""
    groups = [dict(type="line",name=k,smooth=True,data=[
        round(230.+18.*i+78.*np.sin(frame*.18+i+j*1.9)) for i in range(12)])
        for j,k in enumerate(("东区","西区"))]
    return _option(*groups,x=_months(),y=dict(name="单",unit="单",min=0,max=550),tooltip=dict(trigger="axis"))
