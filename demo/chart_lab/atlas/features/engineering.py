# -*- coding: utf-8 -*-
"""工程投影、信号、统计与双视口图表的参数。"""

from .cartesian import P, Q, alpha, hollow, size, width
from .fields import choice, color, flag, form, number
from .lines import marker, stroke


def ternary():
    return form(
        ("组成", choice("顶点", "@rotation", ("树脂居上", 0), ("溶剂居上", 1), ("填料居上", 2),
                      hint="vertices 和原始样本列同步轮换，配方比例保持不变。"),
         choice("总量", "@total", ("100", 100.), ("1", 1.), ("1000", 1000.)),
         number("等分数", P+"divisions", 10, 2, 20)),
        ("样本", marker(P+"symbol"), size(P+"symbolSize", 8, "点径"), number("高亮行", P+"highlight", 9, 0, 99)),
        ("合并", flag("合并近邻", P+"bin"), size(P+"binSize", 4, "格宽", 2., 26., when=((P+"bin", True),)),
         flag("侧栏", P+"readout", True, hint="画布宽度达到 500 时显示读数。")),
        ("配色", color("网格", P+"gridColor", "border"), color("高亮", P+"accentColor", "danger")),
    )


def smith():
    ticks = (("标准", [.2, .5, 1., 2., 5.]), ("精简", [.5, 1., 2.]),
             ("加密", [.1, .2, .3, .5, .7, 1., 1.5, 2., 3., 5., 10.]), ("关闭", []))
    return form(
        ("刻度", choice("等电阻圆", P+"resistance", *ticks), choice("等电抗弧", P+"reactance", *ticks)),
        ("颜色", color("网格", P+"gridColor", "border"), color("轨迹", P+"lineStyle.color", "primary")),
        ("负载", number("阻抗 Ω", "@reference", 50., 5., 200., 5.),
         choice("频率", "@unit", ("Hz", "Hz"), ("kHz", "kHz"), ("MHz", "MHz"),
                      hint="frequency_unit 指定频率单位，点位由复阻抗决定。"),
         number("高亮行", P+"highlight", 128, 0, 239)),
        ("扫频", flag("方向箭头", P+"direction", True), flag("显示测点", P+"showSymbol"),
         flag("侧栏", P+"readout", True)),
        ("连线", width(P+"lineStyle.width", 2), stroke(P+"lineStyle.type"),
         color("高亮", P+"accentColor", "danger")),
    )


def ratio(initial):
    values = [initial]+[v for v in ((1, 1), (2, 1), (3, 1), (1, 2)) if v != initial]
    return choice("上下比例", "ratio", *((f"{a} ∶ {b}", (a,b)) for a,b in values))


def bode():
    top, bottom = "0.series.0.", "1.series.0."
    return form(
        ("低通", number("转折 Hz", "@cutoff", 1000., 100., 10000., 100.),
         choice("级联", "@order", ("一阶", 1), ("三阶", 3), ("四阶", 4)),
         flag("参考线", "@show_cutoff", True)),
        ("相位", choice("单位", "@phase_unit", ("角度", "°"), ("弧度", "rad")),
         flag("相位展开", "@unwrap", True, when=(("@order", 1, 2),),
              hint="三阶或四阶低通的相位会跨过 ±180°。展开后可观察连续变化。")),
        ("读图", flag("线性幅值", "@linear", hint="用响应模长替代分贝，同时切换 magnitude_unit。"),
         flag("幅值端点", top+"endpoints"), flag("相位端点", bottom+"endpoints")),
        ("视窗", ratio((1, 1)),
         choice("频率范围", "@limits", ("全频", None), ("低频", (10., 1000.)),
                ("中段", (100., 10000.)), ("高频", (1000., 100000.)))),
        ("幅值", width(top+"lineStyle.width", 2), stroke(top+"lineStyle.type"),
         color("颜色", top+"lineStyle.color", "primary")),
        ("相位线", width(bottom+"lineStyle.width", 2), stroke(bottom+"lineStyle.type"),
         color("颜色", bottom+"lineStyle.color", "primary")),
    )


def nyquist():
    critical = (("@critical", 0, 2),)
    return form(
        ("频响", flag("共轭分支", "@conjugate", True),
         choice("临界点", "@critical", ("−1", (-1., 0.)), ("无", None), ("−0.5", (-.5, 0.))),
         choice("比例", "@aspect", ("等比例", 1.), ("2 ∶ 1", 2.), ("1 ∶ 2", .5))),
        ("轨迹", flag("方向箭头", "@show_direction", True),
         number("间距", "@interval", 88., 18., 180., 5., when=(("@show_direction", True),),
                hint="arrow_interval 控制沿曲线绘制方向箭头的间距。"), width("@line_width", 2)),
        ("正频率", stroke(P+"lineStyle.type"), color("颜色", P+"lineStyle.color", "primary")),
        ("负频率", color("颜色", Q+"lineStyle.color", "success", when=(("@conjugate", True),)),
         stroke(Q+"lineStyle.type", first="dashed", when=(("@conjugate", True),))),
        ("端点", flag("标出端点", "@endpoints")),
        ("临界点", marker("@symbol", "cross", when=critical), size("@size", 13., "点径", when=critical),
         color("填充", "@tint", "danger", when=critical)),
        ("描边", width("@outline", 1., low=0., when=critical), color("边框", "@border", "danger", when=critical)),
    )


def phasePortrait():
    return form(
        ("时间窗", choice("尾迹", "@tail", ("全部", None), ("50 点", 50), ("160 点", 160), ("300 点", 300)),
         choice("截止", "@until", ("25 s", None), ("5 s", 5.), ("10 s", 10.), ("15 s", 15.)),
         flag("原点轴线", "@origin", True)),
        ("方向", flag("标出端点", P+"endpoints", True), flag("方向箭头", P+"direction", True),
         number("间距", P+"arrowInterval", 88., 18., 180., 5., when=((P+"direction", True),))),
        ("轨迹", width(P+"lineStyle.width", 2), stroke(P+"lineStyle.type"),
         color("颜色", P+"lineStyle.color", "primary")),
    )


def stem():
    return form(
        ("离散", number("基线", "@baseline", 0., -.9, .9, .05), flag("漏采标记", "@show_gaps", True),
         width(P+"lineStyle.width", 2)),
        ("时序", choice("间隔", "@interval", ("样本序号", 1.), ("0.5 ms", .5), ("2 ms", 2.), ("5 ms", 5.)),
         stroke(P+"lineStyle.type"), alpha(P+"lineStyle.opacity")),
        ("边框", width(Q+"itemStyle.borderWidth", 1., low=0.), color("颜色", Q+"itemStyle.borderColor", "success")),
        ("样本", marker(Q+"symbol"), size(Q+"symbolSize", 8, "点径"), alpha(Q+"itemStyle.opacity", .85)),
        ("配色", color("竖线", P+"lineStyle.color", "primary"), color("样本", Q+"color", "success")),
    )


def ecdf():
    return form(
        ("参考", choice("阈值", "@guides", ("原三档", (40.,80.,120.)), ("60 ms", (60.,)),
                      ("100 ms", (100.,)), ("无", ())), flag("标出端点", P+"endpoints"),
         choice("分辨率", "@resolution", ("5 ms", 5.), ("10 ms", 10.), ("15 ms", 15.), ("20 ms", 20.),
                hint="按采样精度合并相同的时延。点击阶梯，比较该时延和小于等于该值的请求数。")),
        ("分布", width(P+"lineStyle.width", 2), stroke(P+"lineStyle.type"),
         color("颜色", P+"lineStyle.color", "primary")),
        ("面积", choice("填充", "$area", ("关闭", {}), ("开启", {P+"areaStyle.opacity": .24})),
         alpha(P+"areaStyle.opacity", .24, when=(("$area", 1),)),
         color("颜色", P+"areaStyle.color", "primary", when=(("$area", 1),))),
    )


def blandAltman():
    return form(
        ("界限", choice("范围", "@limits", ("原区间", (-6., 8.8)), ("收窄", (-2., 4.8)), ("放宽", (-9., 11.8))),
         choice("标注", "@labels", ("名称", ("下界", "均差", "上界")), ("简写", ("L", "M", "U")),
                ("关闭", ("", "", ""))), marker("@marker", "diamond", title="离群点")),
        ("读数", size(P+"symbolSize", 8, "点径"), alpha(P+"itemStyle.opacity", .85),
         width(P+"itemStyle.borderWidth", 1, "边框", 0.)),
        ("组内点", marker("@inside")),
        ("配色", color("测点", P+"itemStyle.color", "primary"), color("离群", P+"accentColor", "danger"),
         color("边框", P+"itemStyle.borderColor", "primary")),
    )


def raincloud():
    dots = "series.2."
    return form(
        ("分布", number("带宽", "@bandwidth", 6., 1., 30.), size(P+"maxWidth", 120., "密度宽", 16., 200.),
         alpha(P+"areaStyle.opacity", .25, "填充")),
        ("轮廓", choice("侧别", P+"side", ("左侧", "left"), ("两侧", "both"), ("右侧", "right")),
         flag("等宽", P+"equalWidth"), choice("密度上限", P+"densityMax", ("自适应", None), ("0.08", .08), ("0.12", .12),
                                         when=((P+"equalWidth", False),))),
        ("密度样式", color("填充", P+"areaStyle.color", "primary"), color("轮廓", P+"lineStyle.color", "primary"),
         width(P+"lineStyle.width", 1.5)),
        ("箱体", size(Q+"barWidth", 14., "箱宽", 4., 42., hint="对应雨云图模板中的 box_width。"), number("偏移", Q+"bandOffset", 0., -.3, .3, .025),
         color("箱体", Q+"itemStyle.color", "success")),
        ("样本", number("抖动", "@jitter", .16, 0., .3, .02), number("种子", "@seed", 0, 0, 9999),
         size(dots+"symbolSize", 5, "点径")),
        ("点边框", width(dots+"itemStyle.borderWidth", 1., low=0.), color("颜色", dots+"itemStyle.borderColor", "warning")),
        ("散点", marker(dots+"symbol"), alpha(dots+"itemStyle.opacity", .85), color("颜色", dots+"color", "warning")),
    )


def priceVolume():
    top = "0.series.0."
    return form(
        ("量价", ratio((3, 1)), hollow(top+"hollow", False),
         choice("样式", top+"ticks", ("蜡烛", False), ("短划线", True))),
        ("尺寸", size(top+"bodyWidth", 20, "实体宽", 2., 28., hint="这是宽度上限。放大交易日区间可看到更宽的实体。", when=((top+"ticks", 0),)),
         width(top+"wickWidth", 1.5, "影线"), size(top+"tickLength", 9., "短划线", hint="长度受交易日间距影响，滚轮放大可看清。", when=((top+"ticks", 1),))),
        ("聚合", size("@minimum", 3, "最小带宽", 1., 88., hint="调大最小带宽或缩小窗口，价格和成交量采用同一聚合区间。"),
         color("上涨", "@up", "danger"), color("下跌", "@down", "success")),
    )
