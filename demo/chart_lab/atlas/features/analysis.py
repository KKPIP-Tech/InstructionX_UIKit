# -*- coding: utf-8 -*-
"""区间、分布、质量、事件、交易与层级关系的交互配置。"""

from .cartesian import P, Q, ALL, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .fields2d import scale
from .lines import curve, stroke
from .shares import angle


def rangeArea():
    return form(
        ("区间", alpha(P+"areaStyle.opacity", .22, "填充"), color("底色", P+"areaStyle.color", "primary"),
         flag("边线", P+"lineStyle.show", True)),
        ("上下界", width(P+"lineStyle.width", 1.5), stroke(P+"lineStyle.type"),
         color("颜色", P+"lineStyle.color", "primary")),
        ("实测", curve(Q), width(Q+"lineStyle.width", 2.4), flag("标出测点", Q+"showSymbol")),
        ("对照", flag("预期区间", "!visible.预期区间", True), flag("实测", "!visible.实测", True),
         color("实测", Q+"color", "success")),
    )


def rangeBar():
    return form(
        ("分组", number("组间距", ALL+"groupGap", .2, 0., .85, .05),
         size(ALL+"itemStyle.radius", 3, "圆角", 0., 14.),
         width(ALL+"itemStyle.borderWidth", 0, "描边", 0.)),
        ("计划", flag("显示计划", "!visible.计划", True), alpha(P+"itemStyle.opacity", .58),
         color("颜色", P+"color", "primary")),
        ("实际", flag("显示实际", "!visible.实际", True), alpha(Q+"itemStyle.opacity"),
         color("颜色", Q+"color", "success")),
    )


def histogram():
    return form(
        ("分箱", choice("输入", "@mode", ("频数表", "explicit"), ("原始样本", "samples"),
                      hint="相同边界的两种输入得到同一频数，切到配置或数据对照原始行。"),
         choice("箱宽 ms", "@step", ("10", 10), ("5", 5), ("20", 20), ("25", 25)),
         flag("概率密度", "@density")),
        ("柱形", alpha(P+"itemStyle.opacity", .86), color("填充", P+"itemStyle.color", "primary"),
         width(P+"itemStyle.borderWidth", 1, "边框", 0.)),
        ("轮廓", color("边框", P+"itemStyle.borderColor", "bg.base")),
    )


def waterfall():
    return form(
        ("归因", flag("柱上数值", P+"label.show"), flag("连接线", P+"connector", True),
         number("柱宽比例", P+"barRatio", .64, .15, 1., .04)),
        ("柱形", size(P+"maxBarWidth", 100, "宽度上限", 8., 144.),
         size(P+"itemStyle.radius", 2, "圆角", 0., 18.), width(P+"itemStyle.borderWidth", 0, "描边", 0.)),
        ("配色", color("增加", P+"increaseStyle.color", "success"), color("减少", P+"decreaseStyle.color", "danger"),
         color("合计", P+"totalStyle.color", "primary")),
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
    first = (number("密度上限", P+"densityMax", .235, .15, .8, .01, when=((P+"equalWidth", False),))
             if ridge else choice("轮廓", P+"side", ("两侧", "both"), ("左侧", "left"), ("右侧", "right")))
    return form(
        ("密度", settings, flag("等宽", P+"equalWidth"), first),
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
        scale(-85, -12),
        ("越界", color("低值", P+"colorScale.under", "primary"), color("高值", P+"colorScale.over", "danger")),
    )


def statusTimeline():
    return form(
        ("状态", choice("纹理", P+"hatchedStates", ("缺测", ["缺测"]), ("告警", ["告警"]),
                      ("告警和维护", ["告警", "维护"]), ("关闭", [])),
         size(P+"rowHeight", 33, "行高", 4., 58.), flag("分段上报", "@split", hint="将每段拆成两条上报记录。关闭相邻合并可查看各自边界。")),
        ("相邻记录", flag("相邻合并", P+"merge", True, when=(("@split", True),)),
         color("边框", P+"itemStyle.borderColor", "bg.elevated")),
        ("样式", alpha(P+"itemStyle.opacity", .84), width(P+"itemStyle.borderWidth", 1., "边框", 0.),
         size(P+"itemStyle.radius", 2., "圆角", 0., 12.)),
        ("配色", *(color(k, P+"stateColors."+k, token) for k,token in
                 zip(("运行", "告警", "缺测", "维护"), ("primary", "success", "warning", "danger")))),
    )
