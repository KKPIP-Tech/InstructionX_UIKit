# -*- coding: utf-8 -*-
"""占比、转化、能力对照和表盘。数据行内的选项由宿主在每次读数时生成。"""

from .cartesian import P, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .lines import marker


def angle(path=P+"startAngle", initial=0, title="起始角"):
    return number(title, path, initial, -180, 355, 5)


def pie():
    outside = ((P+"label.position", 2), (P+"label.show", True))
    guide = outside+((P+"labelLine.show", True),)
    return form(
        ("扇区", choice("形状", P+"radius", ("圆环", ["54%", "90%"]), ("实心", [0, "90%"]),
                      ("宽环", ["30%", "90%"]), ("细环", ["78%", "90%"])),
         number("间隔角", P+"padAngle", 1.35, 0., 12., .25), angle()),
        ("半径", choice("外半径", P+"radius.1", ("90%", "90%"), ("82%", "82%"), ("96%", "96%")),
         choice("内半径", P+"radius.0", ("随形状", None), ("20%", "20%"), ("40%", "40%"),
                ("60%", "60%"), ("70%", "70%"), when=((P+"radius", 0, 2, 3),))),
        ("汇总", choice("小扇区", "$small", ("保留", {}),
                      *((f"低于 {n}%", {P+"minPercent": n, P+"otherLabel": "其他"}) for n in (15, 18, 20)),
                      hint="合并后悬停可读合计，原始数据仍可在数据表中查看。"),
         flag("显示合计", P+"totalLabel.show", True, when=((P+"radius", 0, 2, 3),)),
         alpha(P+"itemStyle.opacity")),
        ("中心", text("合计标题", P+"totalLabel.text", "总用电量", 16, when=((P+"totalLabel.show", True),))),
        ("标签", flag("显示标签", P+"label.show", True),
         choice("位置", P+"label.position", ("侧栏", "side"), ("内部", "inside"),
                ("外部", "outside"), ("居中", "center"), when=((P+"label.show", True),)),
         flag("引导线", P+"labelLine.show", True, when=outside)),
        ("引导线", size(P+"labelLine.length", 12, "长度", 0., 40., when=guide),
         width(P+"labelLine.width", 1, when=guide), color("颜色", P+"labelLine.color", "text.secondary", when=guide)),
        ("空态", flag("零用电", "@empty", hint="保留全部车间并把每项读数归零，观察没有占比时的状态。"),
         text("提示", P+"emptyText", "—", 14, when=(("@empty", True),))),
        ("车间配色", *(color(title, f"@color_{i}", token)
                       for i, (title, token) in enumerate(zip(
                           ("一车间", "二车间", "三车间", "仓储", "办公"),
                           ("primary", "success", "warning", "danger", "text.secondary"))))),
    )


def radar():
    return form(
        ("网格", choice("轮廓", P+"shape", ("多边形", "polygon"), ("圆形", "circle")),
         number("等分数", P+"splitNumber", 5, 1, 12), flag("组别", P+"showGroups", True)),
        ("测点", marker("@previous", title="上季度"), marker("@current", "diamond", title="本季度"),
         size(P+"symbolSize", 7, "点径", 0., 20.)),
        ("外观", width(P+"lineStyle.width", 2), alpha(P+"lineStyle.opacity", 1., "轮廓"),
         alpha(P+"areaStyle.opacity", .12, "填充")),
        ("参考区", choice("范围", "@reference", ("60–80", [60, 80]),
                       ("70–90", [70, 90]), ("40–60", [40, 60]), ("关闭", None),
                       hint="indicator.reference 为每项指标设置参考区间。"),
         alpha(P+"referenceStyle.opacity", .13), color("色带", P+"referenceStyle.color", "text.secondary")),
    )


def gauge():
    pointer = ((P+"pointer.show", True),)
    progress = ((P+"progress.show", True),)
    return form(
        ("表盘", choice("弧度", "$arc", ("270°", {}), ("180°", {P+"startAngle": 180, P+"endAngle": 0}),
                      ("240°", {P+"startAngle": 210, P+"endAngle": -30}),
                      ("300°", {P+"startAngle": 240, P+"endAngle": -60})),
         number("主刻度", P+"splitNumber", 5, 1, 20),
         choice("半径", P+"radius", ("96%", "96%"), ("85%", "85%"), ("70%", "70%"))),
        ("指针", flag("显示指针", P+"pointer.show", True),
         choice("长度", P+"pointer.length", ("64%", "64%"), ("40%", "40%"), ("85%", "85%"), when=pointer),
         size(P+"pointer.width", 9, "宽度", when=pointer)),
        ("轴心", flag("显示轴心", P+"anchor.show", True),
         size(P+"anchor.size", 14, "直径", when=((P+"anchor.show", True),)),
         color("指针", P+"pointer.color", "primary", when=pointer)),
        ("量程", number("下限", "@lower", 0, 0, 10), number("上限", "@upper", 100, 95, 150, 5),
         number("目标", P+"target", 75, 10, 95)),
        ("阈值", choice("分区", "@bands", ("三档", 3), ("两档", 2), ("单色", 1),
                       hint="thresholds 模式按分界值绘制弧段，分区名称与颜色一起更新。"),
         number("分界一", "@first", 60, 15, 75, 5, when=(("@bands", 0, 1),)),
         number("分界二", "@second", 85, 80, 90, when=(("@bands", 0),))),
        ("色带", color("正常", "@normal", "success"), color("关注", "@caution", "warning", when=(("@bands", 0),)),
         color("高负载", "@high", "danger", when=(("@bands", 0, 1),))),
        ("外观", size(P+"axisLine.lineStyle.width", 16, "带宽", 1., 36.),
         color("轴心", P+"anchor.color", "primary", when=((P+"anchor.show", True),)),
         color("名称", P+"title.color", "text.secondary", when=((P+"title.show", True),))),
        ("目标线", width(P+"targetStyle.width", 2.5), color("颜色", P+"targetStyle.color", "text.primary"),
         flag("悬停读峰值", "@peak", True, hint="打开后会在默认提示中附加滚动峰值。")),
        ("更新时间", flag("数据过期", "@stale", hint="暂停传入新读数，展示上次更新的时刻。"),
         text("时刻前缀", P+"staleLabel", "上次更新", 8, when=(("@stale", True),))),
        ("悬停读数", text("峰值名称", P+"peakLabel", "峰值", 8, when=(("@peak", True),)),
         text("目标名称", P+"targetLabel", "目标", 8)),
        ("字号", choice("数值", P+"detail.fontSize", ("自适应", None), ("小", 14), ("中", 18), ("大", 26),
                      when=((P+"detail.show", True),)),
         number("名称", P+"title.fontSize", 12, 10, 18, when=((P+"title.show", True),))),
        ("进度", flag("显示进度", P+"progress.show"),
         width(P+"progress.width", 4, high=12., when=progress), color("颜色", P+"progress.color", "primary", when=progress)),
        ("读数", flag("显示名称", P+"title.show", True), flag("显示数值", P+"detail.show", True),
         color("数值", P+"detail.color", "text.primary", when=((P+"detail.show", True),))),
    )


def funnel():
    return form(
        ("转化", choice("基数", P+"denominator", ("上一步", "previous"), ("首步", "first")),
         size(P+"gap", 5, "间距", 0., 18.), number("最小宽度", P+"minSize", 0., 0., 1., .05)),
        ("标签", flag("显示标签", P+"label.show", True),
         choice("位置", P+"label.position", ("外部", "outside"), ("内部", "inside"), when=((P+"label.show", True),)),
         flag("转化率", P+"label.showRate", True, when=((P+"label.show", True),))),
        ("填充", alpha(P+"itemStyle.opacity"), color("统一颜色", P+"itemStyle.color", "primary")),
        ("步骤配色", *(color(name, f"@color_{i}", token)
                       for i, (name, token) in enumerate(zip(
                           ("访问", "浏览", "加购物车", "下单", "完成"),
                           ("primary", "success", "warning", "danger", "text.secondary"))))),
    )
