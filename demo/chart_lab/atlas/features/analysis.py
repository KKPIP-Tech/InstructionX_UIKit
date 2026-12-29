# -*- coding: utf-8 -*-
"""区间、分布、质量、事件、交易与层级关系的交互配置。"""

from .cartesian import P, Q, ALL, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .fields2d import scale
from .lines import curve, gradient, stroke
from .shares import angle


def rangeArea():
    return form(
        ("区间", alpha(P+"areaStyle.opacity", .22, "填充"), color("底色", P+"areaStyle.color", "primary"),
         flag("边线", P+"lineStyle.show", True)),
        ("填充", gradient(), flag("缺测区间", "@missing")),
        ("上下界", width(P+"lineStyle.width", 1.2), stroke(P+"lineStyle.type"),
         color("颜色", P+"lineStyle.color", "primary")),
        *((label, choice("线型", P+edge+"LineStyle.type", ("随上下界", None), ("实线", "solid"),
                       ("虚线", "dashed"), ("点线", "dotted")),
           width(P+edge+"LineStyle.width", 1.2), color("颜色", P+edge+"LineStyle.color", "primary"))
          for label,edge in (("上边界","upper"),("下边界","lower"))),
        ("实测", curve(Q), width(Q+"lineStyle.width", 2.4), flag("标出测点", Q+"showSymbol")),
        ("对照", flag("预期区间", "!visible.预期区间", True), flag("实测", "!visible.实测", True),
         color("实测颜色", Q+"color", "success")),
    )


def rangeBar():
    return form(
        ("分组", choice("方向", "@vertical", ("横向", False), ("纵向", True)),
         number("组间距", ALL+"groupGap", .2, 0., .85, .05),
         size(ALL+"itemStyle.radius", 3, "圆角", 0., 14.),
         width(ALL+"itemStyle.borderWidth", 0, "描边", 0.)),
        ("填充", gradient(), color("边框", ALL+"itemStyle.borderColor", "text.secondary")),
        ("计划", flag("显示计划", "!visible.计划", True), alpha(P+"itemStyle.opacity", .58),
         color("颜色", P+"color", "primary")),
        ("实际", flag("显示实际", "!visible.实际", True), alpha(Q+"itemStyle.opacity"),
         color("颜色", Q+"color", "success")),
    )


def histogram():
    return form(
        ("分箱", choice("输入", "@mode", ("频数表", "explicit"), ("原始样本", "samples"),
                      hint="binMode 决定分箱方式。切到数据页，可对照同一组边界下的频数表和原始样本。"),
         choice("箱宽 ms", "@step", ("10", 10), ("5", 5), ("20", 20), ("25", 25)),
         flag("概率密度", "@density")),
        ("柱形", alpha(P+"itemStyle.opacity", .86), color("填充", P+"itemStyle.color", "primary"),
         width(P+"itemStyle.borderWidth", 1, "边框", 0.)),
        ("轮廓", color("边框", P+"itemStyle.borderColor", "bg.base"), gradient()),
    )


def waterfall():
    return form(
        ("余额", number("期初", "@balance", 108, 20, 160),
         flag("承接上期", "@carry", hint="从 opening 开始累计变化额，隐藏期初柱。"),
         flag("运营小计", "@subtotal", hint="插入 subtotal，核对后续的累计值。")),
        ("归因", flag("柱上数值", P+"label.show"), flag("连接线", P+"connector", True),
         number("柱宽比例", P+"barRatio", .64, .15, 1., .04)),
        ("柱形", size(P+"maxBarWidth", 100, "宽度上限", 8., 144.),
         size(P+"itemStyle.radius", 2, "圆角", 0., 18.), width(P+"itemStyle.borderWidth", 0, "描边", 0.)),
        ("配色", color("增加", P+"increaseStyle.color", "success"), color("减少", P+"decreaseStyle.color", "danger"),
         color("合计", P+"totalStyle.color", "primary")),
        ("填充", gradient(), color("边框", P+"itemStyle.borderColor", "text.secondary"), alpha(P+"itemStyle.opacity")),
        ("连接线", width(P+"connectorStyle.width", 1), stroke(P+"connectorStyle.type", first="dashed"),
         color("颜色", P+"connectorStyle.color", "text.secondary")),
    )


def errorBar():
    return form(
        ("区间", size(P+"capWidth", 24, "端帽", 0., 48.),
         choice("中心", P+"symbol", ("圆形", "circle"), ("方形", "square"), ("菱形", "diamond"), ("关闭", "none")),
         size(P+"symbolSize", 12, "点径", 1., 30., when=((P+"symbol", 0, 1, 2),))),
        ("线条", width(P+"lineStyle.width", 1.5), stroke(P+"lineStyle.type"),
         color("测点", P+"itemStyle.color", "primary")),
        ("说明", text("区间定义", P+"definition", "95% 置信区间", 24),
         number("样本量", P+"sampleCount", 36, 1, 999, hint="悬停读取由示例传入的区间说明和样本量。")),
    )


def _density(kind):
    ridge = kind == "ridgeline"
    settings = (number("重叠", P+"overlap", 1.24, .2, 2.8, .04) if ridge
                else size(P+"maxWidth", 124., "最大宽", 20., 200.))
    scale = (number("密度上限", P+"densityMax", .235, .15, .8, .01, when=((P+"equalWidth", False),))
             if ridge else choice("密度上限", P+"densityMax", ("自适应", None),
                                  ("0.85", .85), ("1.0", 1.), ("1.5", 1.5), when=((P+"equalWidth", False),)))
    side = () if ridge else (choice("轮廓", P+"side", ("两侧", "both"), ("左侧", "left"), ("右侧", "right")),)
    return form(
        ("密度", settings, flag("等宽", P+"equalWidth"), *side, scale),
        ("填充", alpha(P+"areaStyle.opacity", .48), color("填充", P+"areaStyle.color", "primary"),
         color("边线", P+"lineStyle.color", "primary")),
        ("线宽", width(P+"lineStyle.width", 1.5, "轮廓"), width(P+"medianStyle.width", 2, "分位线"),
         stroke(P+"medianStyle.type")),
        ("统计", flag("中位数", "@median", True), color("分位线", P+"medianStyle.color", "text.primary"),
         *(() if ridge else (flag("四分位数", "@quartiles", True),))),
    )


def violin():
    return _density("violin")


def ridgeline():
    return _density("ridgeline")


def spectrogram():
    return form(
        ("能量", number("下限 dB", P+"colorScale.min", -85, -110, -60, 5),
         number("上限 dB", P+"colorScale.max", -12, -42, 0, 2)),
        ("频率", number("上限 Hz", "@upper", 120, 60, 240, 20), number("频点数", "@points", 96, 16, 256, 8),
         flag("显示 kHz", "@kilo", hint="同时换算频率轴的数值和单位 frequencyUnit，能量仍以 dB 表示。")),
        ("时间", flag("显示毫秒", "@millis", hint="同时换算 timeUnit、时间轴和原始时间值，频率不变。")),
        scale(-85, -12),
        ("越界", color("低值", P+"colorScale.under", "primary"), color("高值", P+"colorScale.over", "danger")),
    )


def statusTimeline():
    return form(
        ("状态", choice("纹理", P+"hatchedStates", ("缺测", ["缺测"]), ("告警", ["告警"]),
                      ("告警和维护", ["告警", "维护"]), ("关闭", [])),
         size(P+"rowHeight", 33, "行高", 4., 58.), flag("分段上报", "@split", hint="将每段拆成两条上报记录。关闭相邻合并可查看各自边界。")),
        ("当前时刻", choice("截至", "@as_of", ("全天", None), ("上午 8 时", 8), ("中午 12 时", 12),
                        ("傍晚 18 时", 18), ("夜间 22 时", 22),
                        hint="仅展示截至该时刻已上报的记录。未结束的区间用 now 指定右端。")),
        ("相邻记录", flag("相邻合并", P+"merge", True, when=(("@split", True),)),
         color("边框", P+"itemStyle.borderColor", "bg.elevated")),
        ("样式", alpha(P+"itemStyle.opacity", .84), width(P+"itemStyle.borderWidth", 1., "边框", 0.),
         size(P+"itemStyle.radius", 2., "圆角", 0., 12.)),
        ("配色", *(color(k, P+"stateColors."+k, token) for k,token in
                 zip(("运行", "告警", "缺测", "维护"), ("primary", "success", "warning", "danger")))),
    )


def _sides():
    return ("方向", color("买入", P+"buyColor", "success"), color("卖出", P+"sellColor", "danger"))


def volumeProfile():
    return form(
        ("价位", number("间距", P+"gap", .1, 0., .8, .05), color("峰值", P+"peakColor", "text.primary"),
         choice("档距", "@step", ("0.5 元", .5), ("0.25 元", .25), ("1.5 元", 1.5))),
        _sides(),
    )


def bullet():
    return form(
        ("子弹图", number("范围条", P+"rangeRatio", .68, .2, 1., .04),
         number("实绩条", P+"barRatio", .42, .1, 1., .04), number("目标 %", "@target", 80, 50, 92)),
        ("目标线", width(P+"targetStyle.width", 3), stroke(P+"targetStyle.type"),
         color("颜色", P+"targetStyle.color", "text.primary")),
        ("背景色", choice("区间颜色", "@bands", ("灰阶", None),
                        ("冷暖", ("primary", "primary.hover", "success", "warning", "danger")),
                        ("达标", ("danger", "danger.hover", "warning", "success.hover", "success")),
                        hint="按区间顺序提供 rangeColors，切换分档后只使用对应数量的颜色。")),
        ("背景", choice("分档", "@ranges", ("三档", None), ("两档", [65,100]), ("五档", [25,50,70,85,100])),
         color("实绩", P+"color", "primary"), number("基线", P+"base", 0, 0, 45)),
    )


def hexbin():
    return form(
        ("蜂窝", size(P+"radius", 13, "边长", 3., 40.), width(P+"itemStyle.borderWidth", .8, "线宽", 0.),
         color("边框色", P+"itemStyle.borderColor", "bg.elevated")),
        ("色阶", choice("映射", "$scale", ("线性", {}), ("分段", {P+"colorScale.type":"piecewise",
                      P+"colorScale.levels":[2., 8., 16., 30.]})),
         flag("显示色标", P+"colorScale.show", True), alpha(P+"opacity")),
        ("数据", flag("按样本加权", "@weighted"), choice("上限", P+"colorScale.max", ("自动", None),
                                                ("20", 20.), ("100", 100.), ("300", 300.))),
    )


def eventRaster():
    return form(
        ("脉冲", size(P+"rowHeight", 29., "行高", 4., 64.), width(P+"lineWidth", 2, "线宽", .25, 5.),
         color("颜色", P+"color", "primary")),
        ("拾取", size(P+"hitRadius", 3, "命中半径", 1., 18., hint="调整鼠标可命中脉冲的屏幕距离。"),
         number("通道数", "@channels", 8, 2, 12)),
    )


def footprint():
    return form(
        ("价量", number("失衡比", P+"imbalance", 3., 1., 8., .25), number("时间宽", P+"timeStep", 1., .4, 1., .05),
         number("价位宽", P+"priceStep", 1., .4, 1., .05)),
        ("标签下限", number("宽度", P+"labelWidth", 56, 12, 128, 2),
         number("高度", P+"labelHeight", 18, 10, 60, 2)),
        _sides(),
    )


def chord():
    return form(
        ("弦图", size(P+"gap", 5., "间隔角", 0., 24.), size(P+"ringWidth", 20., "环宽", 3., 44.),
         angle(initial=90)),
        ("流向", flag("标出方向", P+"directed", True), alpha(P+"ribbonOpacity", .48, "弦"),
         flag("名称", P+"showLabels", True)),
        ("聚焦", choice("节点", P+"focusNode", ("无", None), *((k, k) for k in ("北区", "西区", "东区", "中区", "南区")))),
    )


def icicle():
    return form(
        ("层级", choice("方向", P+"orient", ("横向", "horizontal"), ("纵向", "vertical")),
         choice("层高", P+"levelHeight", ("自适应", None), ("紧凑", 32.), ("常规", 60.)),
         number("文字下限", P+"minLabelWidth", 24, 8, 220, 4)),
        ("下钻", choice("根目录", P+"rootPath", ("全部", []),
                      *((v, ["共享空间", v]) for v in ("工程", "文档", "存档"))),
         flag("点击下钻", P+"drillDown", True), text("起点", P+"breadcrumb.rootLabel", "⌂", 8)),
    )


def horizon():
    return form(
        ("分带", number("基线", P+"baseline", 22., 19., 25., .1),
         number("带宽", P+"bandWidth", 1.2, .2, 3., .1), number("层数", P+"bands", 3, 1, 10)),
        ("偏差", color("正值", P+"positiveColor", "primary"), color("负值", P+"negativeColor", "danger")),
    )
