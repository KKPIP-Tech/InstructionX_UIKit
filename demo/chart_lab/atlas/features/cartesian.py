# -*- coding: utf-8 -*-
"""直角坐标、统计图和平行坐标的特性。样式由 Demo 交给公开图表配置。"""

from .fields import choice, color, flag, form, number, text
from .lines import gradient, marker, stroke

P = "series.0."
Q = "series.1."
ALL = "series.*."


def width(path, initial, title="线宽", low=.25, high=8., **kwargs):
    return number(title, path, float(initial), low, high, .25, **kwargs)


def alpha(path, initial=1., title="不透明度", **kwargs):
    return number(title, path, float(initial), 0., 1., .05, **kwargs)


def size(path, initial, title="大小", low=1., high=32., **kwargs):
    return number(title, path, float(initial), low, high, 1., **kwargs)


def symbol_range(path):
    return choice("点径", path, ("随数据", None), ("小点", 5.), ("大点", 18.),
                  ("按值缩放", [4., 28.]), hint="第三列是直径。选择区间后，按本批样本的取值范围映射。")


def hollow(path, up=True):
    modes = [("上涨空心", "up"), ("实体", False), ("全部空心", "both"), ("下跌空心", "down")]
    if not up:
        modes[:2] = modes[1::-1]
    return choice("实体", path, *modes)


def bar():
    return form(
        ("柱形", choice("布局", "@layout", ("并列", "grouped"), ("堆叠", "stacked"),
                      ("横向", "horizontal"), ("横向堆叠", "stacked-horizontal"),
                      hint="给两个季度设置相同的 stack 即可堆叠。横向布局会对调类目轴与数值轴。"),
         number("柱宽", ALL+"barWidth", .75, .1, 1., .05, hint="占用当前分组槽位的比例。"),
         number("圆角", ALL+"itemStyle.radius", 0., 0., 20., 1.)),
        ("标注", flag("柱内数值", ALL+"label.show"),
         color("数值", ALL+"label.color", "text.primary", when=((ALL+"label.show", True),))),
        ("参考线", flag("显示目标", "@show_target", hint="并列时标明季度目标，堆叠时标明半年目标，正负柱以零为界。"),
         number("季度目标", "@target", 78, 50, 125, hint="隐藏目标线后恢复默认季度目标 78 万元。", when=(("@show_target", True),))),
        ("目标", flag("正负柱", "@signed", hint="显示相对季度目标的差额。正负色优先于季度颜色和渐变。"),
         color("超出", ALL+"itemStyle.positiveColor", "success", when=(("@signed", True),)),
         color("不足", ALL+"itemStyle.negativeColor", "danger", when=(("@signed", True),))),
        ("填充", color("一季度", P+"color", "primary", when=(("@signed", False),)),
         color("二季度", Q+"color", "success", when=(("@signed", False), ("@gradient", 0))),
         alpha(ALL+"itemStyle.opacity")),
        ("二季度", gradient(when=(("@signed", False),))),
        ("边框", width(ALL+"itemStyle.borderWidth", 0, "描边", low=0.),
         color("边框", ALL+"itemStyle.borderColor", "text.secondary")),
    )


def pictorialBar():
    return form(
        ("容量", marker(P+"symbol", "rect"),
         choice("每格", P+"symbolUnit", ("10", 10), ("5", 5), ("20", 20), ("25", 25)),
         size(P+"symbolMargin", 4, "间距", 0., 16.)),
        ("柱形", size(P+"barWidth", 40, "柱宽", 6., 78.), alpha(P+"itemStyle.opacity"),
         choice("总容量", "$capacity", ("100", {}), ("120", {P+"capacity":120, "yAxis.max":120}),
                ("150", {P+"capacity":150, "yAxis.max":150}))),
        ("颜色", color("已用", P+"itemStyle.color", "primary"), color("余量", P+"emptyColor", "bg.muted"),
         size(P+"itemStyle.radius", 2., "圆角", 0., 18., when=((P+"symbol", 0),))),
        ("参考线", choice("库存线", P+"markLine.data", ("关闭", []),
                       ("补货", [dict(yAxis=45, name="补货")]), ("备货", [dict(yAxis=85, name="备货")]),
                       ("两条", [dict(yAxis=45, name="补货"), dict(yAxis=85, name="备货")]))),
        ("提示", text("已用", P+"usedLabel", "已用 ", 12, when=(("tooltip.valueFormat.precision", 0),)),
         text("余量", P+"availableLabel", "可用 ", 12, when=(("tooltip.valueFormat.precision", 0),))),
    )


def scatter():
    assigned = ((ALL+"colorScale", 0),)
    mapped = ((ALL+"colorScale", 1, 2, 3, 4, 5, 6),)
    seconds = dict(dimension=1, min=12, max=38, unit="s")
    diameter = dict(dimension=2, min=6, max=17, unit="px")
    return form(
        ("散点", marker(P+"symbol", title="模具 A"), marker(Q+"symbol", "diamond", title="模具 B"),
         symbol_range(ALL+"symbolSize")),
        ("外观", alpha(ALL+"itemStyle.opacity", .76), width(ALL+"itemStyle.borderWidth", 1., "描边", 0.),
         color("边框", ALL+"itemStyle.borderColor", "text.secondary")),
        ("颜色", color("模具 A", P+"color", "primary", when=assigned),
         color("模具 B", Q+"color", "success", when=assigned)),
        ("色阶", choice("映射", ALL+"colorScale", ("按系列", None), ("按测值", seconds),
                      ("按点径", diameter), ("测值分段", dict(seconds, type="piecewise", levels=[20,24,28])),
                      ("点径分段", dict(diameter, type="piecewise", levels=[9,12,15])),
                      ("测值发散", dict(seconds, type="diverging", center=25)),
                      ("点径发散", dict(diameter, type="diverging", center=11.5)),
                      hint="以相同量程对比两组样本。点径取原始第三列，不受显示大小影响。"),
         flag("显示色标", ALL+"colorScale.show", when=mapped)),
    )


def effectScatter():
    r = P+"rippleEffect."
    return form(
        ("涟漪", flag("固定波纹", r+"static"), number("扩散", r+"scale", 4., 1.2, 8., .2),
         alpha(r+"strength", .55, "强度")),
        ("节奏", choice("时钟", r+"clock", ("随数据", "data"), ("计时器", "timer")),
         number("周期秒", r+"period", 3., .2, 8., .2, when=((r+"clock", 1),)),
         choice("范围", r+"indices", ("告警组", [0,1,3,4,7]), ("首个点", [0]), ("全部", None), ("关闭", []))),
        ("测点", marker(P+"symbol"), size(P+"symbolSize", 15, "点径"), alpha(P+"itemStyle.opacity", .76)),
        ("描边", width(P+"itemStyle.borderWidth", 1., low=0.),
         color("填充", P+"color", "primary", when=((P+"colorScale", 0),)),
         color("轮廓", P+"itemStyle.borderColor", "primary")),
        ("色阶", choice("按高度", P+"colorScale", ("关闭", None),
                      ("连续", dict(dimension=1, min=0, max=75, unit="m")),
                      ("分段", dict(dimension=1, type="piecewise", levels=[25,50], min=0, max=75, unit="m")),
                      ("发散", dict(dimension=1, type="diverging", center=37.5, min=0, max=75, unit="m"))),
         flag("显示色标", P+"colorScale.show", when=((P+"colorScale", 1, 2, 3),))),
    )


def candlestick():
    return form(
        ("蜡烛", hollow(P+"hollow"), choice("宽度", P+"barWidth", ("自适应", None),
                                           ("窄", 5.), ("中", 11.), ("宽", 22.)),
         width(P+"itemStyle.borderWidth", 2, "边框", 0.)),
        ("影线", width(P+"upperWickWidth", 1.6, "上影线", 0.),
         width(P+"lowerWickWidth", 1.6, "下影线", 0.), alpha(P+"itemStyle.opacity")),
        ("配色", color("上涨", P+"colorUp", "danger"), color("下跌", P+"colorDown", "success"),
         number("小数位", P+"valueFormat.precision", 2, 0, 5)),
        ("轮廓", color("影线与边框", P+"itemStyle.borderColor", "text.primary")),
    )


def boxplot():
    return form(
        ("箱体", size(P+"barWidth", 48, "箱宽", 6., 88.), alpha(P+"itemStyle.opacity", .22),
         size(P+"itemStyle.radius", 0, "圆角", 0., 12.)),
        ("中位线", width(P+"medianLineStyle.width", 3), stroke(P+"medianLineStyle.type"),
         color("颜色", P+"medianLineStyle.color", "primary")),
        ("须线", width(P+"whiskerStyle.width", 1.2), stroke(P+"whiskerStyle.type"),
         width(P+"itemStyle.borderWidth", 1.4, "箱框", 0.)),
        ("异常点", marker(P+"outlierStyle.symbol", "diamond"), size(P+"outlierStyle.symbolSize", 9, "点径"),
         alpha(P+"outlierStyle.opacity", .35)),
        ("轮廓", color("箱框", P+"itemStyle.borderColor", "primary"),
         color("须线", P+"whiskerStyle.color", "primary")),
        ("异常点样式", color("填充", P+"outlierStyle.color", "primary"),
         width(P+"outlierStyle.borderWidth", 1., "描边", 0.), color("边框", P+"outlierStyle.borderColor", "primary")),
        ("读数", color("填充", P+"itemStyle.color", "primary"), number("小数位", P+"valueFormat.precision", 1, 0, 5)),
    )


def cell_scale(lower, high, *, shown=True):
    mid = (lower+high)/2.
    return ("映射", choice("色阶", "$levels", ("连续", {}),
                        ("发散", {P+"colorScale.type":"diverging", P+"colorScale.center":mid}),
                        ("分段", {P+"colorScale.type":"piecewise",
                                  P+"colorScale.levels":[(lower+mid)/2,mid,(mid+high)/2]})),
            flag("显示色标", P+"colorScale.show", shown), alpha(P+"itemStyle.opacity"))


def heatmap():
    return form(
        ("色块", flag("显示数值", P+"label.show", True), size(P+"gap", 4, "间距", 0., 12.),
         size(P+"itemStyle.radius", 4, "圆角", 0., 16.)),
        cell_scale(0, 140),
        ("描边", width(P+"itemStyle.borderWidth", 0, low=0.), color("边框", P+"itemStyle.borderColor", "border")),
        ("筛选", choice("范围", P+"colorScale.filter", ("全部", None), ("低客流", [0, 35]),
                      ("正常", [35, 85]), ("高客流", [85, 140])),
         flag("显示缺报", P+"colorScale.showMissing", True),
         color("缺报", P+"colorScale.missingColor", "bg.muted", when=((P+"colorScale.showMissing", True),))),
    )


def parallel():
    filters = (("不限", {}), ("高吞吐", {0:[78,100]}),
               ("高能效", {1:[82,100]}), ("双条件", {0:[72,100],1:[65,100]}))
    active = (P+"axisFilters", *range(1, len(filters)))
    return form(
        ("维度", choice("轴序", P+"axisOrder", ("原序", [0,1,2,3,4]), ("逆序", [4,3,2,1,0]),
                      ("价格优先", [4,0,1,2,3]), hint="按 parallelAxis 中的原始列号设置轴序。也可直接拖动轴名。"),
         choice("筛选", P+"axisFilters", *filters, hint="在轴上拖出范围，单击轴线即可清除这一列的筛选。"),
         choice("突出", P+"highlightAxis", ("关闭", None), ("吞吐", 0), ("稳定性", 3), ("价格", 4))),
        ("操作", flag("允许拖轴", P+"reorder", True), flag("允许筛选", P+"filterable", True),
         alpha(P+"inactiveOpacity", .075, "未选中", when=(active,))),
        ("线条", width(P+"lineStyle.width", 2.), alpha(P+"lineStyle.opacity", .54),
         stroke(P+"lineStyle.type")),
    )


def themeRiver():
    names = ["安装","升级","咨询","维修"]
    return form(
        ("河流", number("平滑度", P+"smooth", .7, 0., 1., .1), size(P+"gap", 3, "间距", 0., 16.),
         choice("层序", P+"seriesOrder", ("原序", names), ("逆序", names[::-1]), ("交错", names[::2]+names[1::2]))),
        ("轮廓", width(P+"lineStyle.width", 1.2, low=0.), alpha(P+"lineStyle.opacity", .94, "线条"),
         alpha(P+"itemStyle.opacity", .74, "填充")),
        ("悬停读数", text("合计名称", P+"totalLabel", "合计", 10, hint="移入河流图可同时查看单个主题与该时刻的合计值。")),
        ("主题色", *(color(name, P+"categoryColors."+name, token)
                     for name, token in zip(names, ("primary","success","warning","danger")))),
    )
