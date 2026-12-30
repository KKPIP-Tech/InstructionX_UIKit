# -*- coding: utf-8 -*-
"""组合图的模板入参和各个基础图层的特性。"""

from .cartesian import ALL, P, Q, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .lines import gradient, curve, marker, stroke
from .shares import angle


def sparkline():
    dots = (("@endpoint", True),)
    return form(
        ("趋势", flag("标出末点", "@endpoint", True), flag("平滑", "@smooth"),
         choice("量程", "@limits", ("0–560", (0, 560)), ("0–800", (0, 800)), ("0–1200", (0, 1200)))),
        ("样式", width("@line_width", 1.8), marker("@marker", when=dots),
         size("@size", 7, "末点直径", when=dots)),
        ("颜色", color("检索", "@search", "primary"), color("发布", "@publish", "warning"),
         color("计费", "@billing", "text.secondary")),
    )


def percentBar():
    return form(
        ("渠道", choice("顺序", "@order", ("门店优先", None), ("线上优先", ["线上", "门店", "分销"]),
                      ("分销优先", ["分销", "线上", "门店"])),
         number("标签下限", "@label_min", 14, 0, 100, hint="以百分比为单位。设为 0 时不标注。"),
         number("柱宽", ALL+"barWidth", .75, .1, 1., .05)),
        ("柱形", alpha(ALL+"itemStyle.opacity"), size(ALL+"itemStyle.radius", 0., "圆角", 0., 24.),
         width(ALL+"itemStyle.borderWidth", 0, "边框", 0.)),
        ("配色", color("底层", P+"color", "primary"), color("中层", Q+"color", "success"),
         color("顶层", "series.2.color", "warning")),
    )


def pareto():
    bars = (("@view", 0, 1),)
    both = (("@view", 0),)
    return form(
        ("目标", choice("显示", "@view", ("双轴", "dual"), ("仅频数", "frequency"), ("仅累计", "cumulative"),
                      hint="dual_axis 把频数与累计占比放在同一张图的左右两条轴上。"),
         number("达标比例", "@target", .8, .05, 1., .05, when=(("@view", 0, 2),)),
         flag("频数标签", P+"label.show", when=bars)),
        ("双轴曲线", flag("标出测点", Q+"showSymbol", True, when=both),
         width(Q+"lineStyle.width", 2.5, when=both), color("颜色", Q+"color", "success", when=both)),
        ("频数", number("柱宽", P+"barWidth", .75, .1, 1., .05, when=bars),
         size(P+"itemStyle.radius", 0., "圆角", 0., 20., when=bars),
         color("颜色", P+"color", "primary", when=bars)),
    )


def population():
    return form(
        ("人口塔", size("@gap", 12, "中央间距", 0., 64.),
         choice("条宽", "@width", ("76%", "76%"), ("45%", "45%"), ("95%", "95%")),
         size(ALL+"itemStyle.radius", 0, "圆角", 0., 12.)),
        ("系列", color("男", P+"color", "primary"), color("女", Q+"color", "success"),
         alpha(ALL+"itemStyle.opacity")),
    )


def progressRing():
    return form(
        ("目标环", angle("@start_angle", 90), number("环宽", "@width", 14, 3, 18),
         number("间距", "@gap", 4, 0, 8)),
        ("目标", number("目标系数", "@target_scale", 1., .5, 1.5, .05,
                       hint="只改变四条线的目标。超过 100% 时保留原始实绩和完成比例。"),
         flag("D 线无目标", "@no_target", hint="目标为零时保留实绩，完成率未定义。点击最内圈查看。")),
        ("环色", *(color(f"{name} 线", f"series.{i}.color", token)
                   for i, (name, token) in enumerate(zip("ABCD", ("primary", "success", "warning", "danger"))))),
    )


def controlChart():
    out = "series.4."
    return form(
        ("控制线", number("中心", "@center", 20., 19.98, 20.02, .005),
         number("容差", "@tolerance", .1, .04, .12, .005), size("@symbol_size", 9, "越限点")),
        ("测量", curve(P), width(P+"lineStyle.width", 1.8), flag("标出测点", P+"showSymbol")),
        ("越限", marker(out+"symbol"), color("越限点", out+"color", "text.secondary"),
         color("实测", P+"color", "primary")),
        ("配色", color("中心", Q+"color", "success"), color("下限", "series.2.color", "warning"),
         color("上限", "series.3.color", "danger")),
    )


def qqPlot():
    return form(
        ("分位数", choice("尾部", "@tails", ("5%", (.05, .95)), ("10%", (.1, .9)),
                       ("20%", (.2, .8)), ("不区分", (0., 1.))),
         marker("@tail_symbol", "diamond", title="尾部标记"), size("@symbol_size", 7, "点径")),
        ("符号", marker("@middle", title="中间段"), color("尾部", "@tail_color", "success", when=(("@tails", 0, 1, 2),)),
         color("描边色", Q+"itemStyle.borderColor", "success")),
        ("参考线", choice("斜率", "@reference", ("1", (1., 0.)), ("0.75", (.75, 0.)), ("1.25", (1.25, 0.))),
         width(P+"lineStyle.width", 2), stroke(P+"lineStyle.type", first="dashed")),
        ("样式", color("测点", Q+"itemStyle.color", "success"), alpha(Q+"itemStyle.opacity", .85),
         width(Q+"itemStyle.borderWidth", 1, "边框", 0.)),
    )


def correlation():
    return form(
        ("矩阵", flag("显示系数", P+"showLabel", True),
         number("小数位", "@precision", 2, 0, 6, when=((P+"showLabel", True),)),
         alpha(P+"opacity")),
        ("缺测", flag("振动缺报", "@missing", hint="不提供振动数据，矩阵对应的行列没有可计算的系数。"),
         text("缺测文字", P+"missingText", "–", 8, when=(("@missing", True),)),
         color("缺测颜色", P+"colorScale.missingColor", "border", when=(("@missing", True),))),
        ("色阶", color("负相关", "@negative", "primary"), color("零相关", "@neutral", "bg.elevated"),
         color("正相关", "@positive", "danger")),
    )


def depthBook():
    return form(
        ("深度", flag("买卖价差", "@spread", True), alpha("@opacity", .25, "填充"),
         flag("标出端点", ALL+"endpoints")),
        ("阶梯", width(ALL+"lineStyle.width", 2), stroke(ALL+"lineStyle.type"),
         choice("连接", ALL+"step", ("向外", None), ("中阶梯", "middle"), ("前阶梯", "start"),
                ("后阶梯", "end"))),
        ("颜色", color("买入", P+"color", "primary"), color("卖出", Q+"color", "success")),
    )


def ohlcBar():
    return form(
        ("四价", size("@tick_length", 8, "短划线", 1., 14.), width("@wick_width", 1.5, "线宽"),
         alpha(P+"itemStyle.opacity")),
        ("配色", color("上涨", P+"colorUp", "danger"), color("下跌", P+"colorDown", "success")),
    )


def windRose():
    return form(
        ("分档", choice("风向", "@sectors", ("16 方位", 16), ("8 方位", 8), ("4 方位", 4)),
         choice("风速分界", "@cutoffs", ("3、6 m/s", (3, 6)), ("2、5 m/s", (2, 5)), ("4、7 m/s", (4, 7)))),
        ("风频", number("扇区间距", "@gap", .12, 0., .75, .02),
         number("基准上限", "@maximum", 20., 20., 45., hint="按 16 方位给定。8 方位量程加倍，4 方位乘以四。"),
         number("静风占比", "@calm", 4., 0., 30.)),
        ("风速", color("低速", P+"color", "primary"), color("中速", Q+"color", "success"),
         color("高速", "series.2.color", "warning")),
    )


def filledArea():
    return form(
        ("面积", number("基线", "@baseline", 200., 200., 950., 25.), flag("断报", "@missing", True),
         alpha(P+"areaStyle.opacity", .36, "填充")),
        ("填充方式", gradient()),
        ("轮廓", width(P+"lineStyle.width", 2.5), stroke(P+"lineStyle.type"), flag("标出端点", P+"endpoints")),
        ("形态", choice("连接", P+"step", ("折线", None), ("前阶梯", "start"),
                      ("中阶梯", "middle"), ("后阶梯", "end")),
         color("填充", P+"areaStyle.color", "primary"), color("轮廓", P+"lineStyle.color", "primary")),
    )
