# -*- coding: utf-8 -*-
"""坐标系、标注、缩放和图表配套组件的选项。"""

from .cartesian import P, Q, ALL, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .lines import curve, marker, stroke


def _symbols(path):
    return choice("测点", path+"showSymbol", ("随预设", None), ("关闭", False), ("开启", True))


def _line(path=P, initial=2.):
    return ("线条", curve(path), width(path+"lineStyle.width", initial), _symbols(path))


def _orient(section):
    return choice("方向", section+".orient", ("纵向", "vertical"), ("横向", "horizontal"))


def _colors():
    return ("色带", color("低值", "@low", "primary.subtle"), color("高值", "@high", "primary"),
            _orient("visualMap"))


def grid():
    return form(
        ("水平边距", number("左侧", "grid.left", 62, 28, 130, 2), number("右侧", "grid.right", 46, 20, 130, 2)),
        ("垂直边距", number("顶部", "grid.top", 34, 12, 78, 2), number("底部", "grid.bottom", 54, 32, 78, 2)),
        ("交付", number("柱宽", P+"barWidth", .75, .1, 1., .05),
         color("颜色", P+"color", "primary"), flag("柱内数值", P+"label.show")),
        _line(Q, 2.6),
    )


def polar():
    return form(
        ("方位", choice("正上方", "@start", ("北", 0), ("东", 2), ("南", 4), ("西", 6)),
         flag("顺时针", "@clockwise", True)),
        ("极坐标", choice("网格", "polar.shape", ("圆形", "circle"), ("多边形", "polygon")),
         number("径向上限", "radiusAxis.max", 30, 30, 60, 5), alpha(ALL+"areaStyle.opacity", .16, "填充")),
        ("轮廓", width(ALL+"lineStyle.width", 2), _symbols(ALL),
         size(ALL+"symbolSize", 6, "点径", when=((ALL+"showSymbol", 2),))),
        ("颜色", color("夏季", P+"color", "primary"), color("冬季", Q+"color", "success")),
    )


def singleAxis():
    return form(
        ("成绩轴", number("下限", "singleAxis.min", 40, 0, 70, 5),
         number("上限", "singleAxis.max", 100, 80, 120, 5), text("轴名", "singleAxis.name", "分数", 8)),
        ("边距", number("左侧", "singleAxis.left", 42, 24, 128, 2),
         number("右侧", "singleAxis.right", 42, 24, 128, 2)),
        ("一班", size(P+"symbolSize", 12, "点径"), number("偏移", P+"offset", -18, -64, 0, 2),
         color("颜色", P+"color", "primary")),
        ("二班", size(Q+"symbolSize", 12, "点径"), number("偏移", Q+"offset", 18, 0, 64, 2),
         color("颜色", Q+"color", "success")),
    )


def calendar():
    return form(
        ("日历", choice("范围", "calendar.range", ("四个月", None), ("五月", ["2026-05-01", "2026-05-31"]),
                      ("暑期", ["2026-07-01", "2026-08-31"]), ("全年", ["2026-01-01","2026-12-31"])),
         flag("整周换行", "calendar.wrap", True), choice("格宽", "calendar.cellSize", ("36", 36),
                                                    ("紧凑", 14), ("宽松", 48), ("自适应", "auto"))),
        _colors(),
        ("映射", number("下限", "visualMap.min", 0, 0, 7), number("上限", "visualMap.max", 16, 8, 32)),
    )


def markArea():
    return form(
        ("范围", choice("区间", P+"markArea.data", ("活动期", None),
                      ("一季度", [[dict(xAxis="1月", name="一季度"), dict(xAxis="3月")]]),
                      ("双区间", [[dict(xAxis="3月", name="春季"), dict(xAxis="5月")],
                               [dict(xAxis="9月", name="秋季"), dict(xAxis="11月")]]),
                      ("数值带", [[dict(yAxis=200, name="常规区间"), dict(yAxis=340)]]), ("关闭", [])),
         color("系列", P+"color", "primary")), _line(initial=2.4),
    )


def markPoint():
    return form(
        ("标记", choice("位置", P+"markPoint.data", ("峰谷", None), ("最高", [dict(type="max")]),
                      ("最低", [dict(type="min")]), ("首尾", [dict(dataIndex=0), dict(dataIndex=6)]),
                      ("首次达标", [dict(type="firstAtLeast", value=65, name="达标")]),
                      ("坐标", [dict(coord=["周四", 72], name="目标")]), ("关闭", [])),
         color("系列", P+"color", "primary")), _line(),
    )


def markLine():
    marks = P+"markLine.data"
    return form(
        ("参考", choice("方式", marks, ("目标值", None), ("均值", [dict(type="average")]),
                      ("最高", [dict(type="max")]), ("最低", [dict(type="min")]),
                      ("指定产线", [dict(xAxis="C 线", name="抽检")]), ("关闭", [])),
         number("目标", marks+".0.yAxis", 75, 5, 105, when=((marks, 0),)),
         text("名称", marks+".0.name", "目标", 8, when=((marks, 0),))),
        ("柱形", flag("显示数值", P+"label.show"), number("柱宽", P+"barWidth", .75, .1, 1., .05),
         color("颜色", P+"color", "primary")),
    )


def graphic():
    return form(
        ("图元", text("文案", "graphic.2.style.text", "任务进度", 5),
         number("字号", "graphic.2.style.fontSize", 16, 10, 20),
         number("圆角", "graphic.0.shape.r", 8, 0, 20)),
        ("位置", number("圆点", "graphic.1.shape.r", 5, 1, 12),
         number("水平", "graphic.1.shape.cx", -44, -55, -34), number("垂直", "graphic.1.shape.cy", 0, -10, 10)),
        ("配色", color("底色", "graphic.0.style.fill", "primary.subtle"), color("圆点", "graphic.1.style.fill", "primary"),
         color("文字", "graphic.2.style.fill", "text.primary")),
        ("描边", choice("边框", "$outline", ("关闭", {}), ("开启", {"@border": True})),
         width("graphic.0.style.lineWidth", 1, when=(("$outline", 1),)),
         color("边框色", "graphic.0.style.stroke", "border", when=(("$outline", 1),))),
    )


def dataZoom():
    return form(
        ("缩放", choice("操作", "@mode", ("滑块和图内", "both"), ("仅滑块", "slider"), ("仅图内", "inside"),
                      hint="dataZoom 同时支持滑块 slider 和图内缩放 inside。"),
         number("起点 %", "@start", 25, 0, 45, 5), number("终点 %", "@end", 75, 55, 100, 5)),
        ("样式", alpha(P+"areaStyle.opacity", .22, "填充"), width(P+"lineStyle.width", 2),
         color("曲线", P+"color", "primary")),
        ("形态", curve(P), flag("标出测点", P+"showSymbol")),
    )


def brush():
    return form(
        ("选区", choice("预选", "!brush", ("无", None), ("双科高分", ((75, 100), (75, 100))),
                      ("语文", ((60, 80), None)), ("数学", (None, (60, 80))))),
        ("框选", alpha("brush.outOfBrush.opacity", .2, "遮罩", hint="在散点区域拖动时查看框外遮罩。"),
         marker(P+"symbol"), size(P+"symbolSize", 10, "点径")),
        ("测点", alpha(P+"itemStyle.opacity", .76), color("颜色", P+"color", "primary"),
         width(P+"itemStyle.borderWidth", 1, "边框", 0.)),
    )


def visualMap():
    return form(
        ("映射", number("下限", "visualMap.min", 0, 0, 60, 5), number("上限", "visualMap.max", 140, 70, 210, 5)),
        _colors(),
    )


def timeline():
    bar = (("@kind", 0),)
    return form(
        ("时间轴", flag("自动轮播", "timeline.autoPlay"),
         number("间隔 ms", "timeline.playInterval", 1200, 400, 6000, 100, hint="切换季度的间隔，和演示帧率分别设置。"),
         choice("系列", "@kind", ("柱形", "bar"), ("折线", "line"))),
        ("各季度", number("柱宽", "@width", .75, .1, 1., .05, when=bar),
         flag("柱内数值", "@labels", when=bar), flag("平滑折线", "@curve", when=(("@kind", 1),)),
         color("颜色", "@tint", "primary")),
    )


def toolbox():
    return form(
        ("工具", choice("组合", "toolbox.feature", ("全部", None), ("缩放恢复", ["dataZoom", "restore"]),
                      ("导出", ["saveAsImage"]), ("仅恢复", ["restore"]),
                      ("换序", ["restore", "dataZoom", "saveAsImage"])),
         choice("初始区间", "$zoom", ("全部", {}), ("前半段", {"dataZoom.0.end": 50}),
                ("后半段", {"dataZoom.0.start": 50}))),
        _line(),
    )


def title():
    return form(
        ("标题", text("主标题", "title.text", "各车间产量", 24),
         text("副标题", "title.subtext", "2026 年 7 月  ·  件", 42),
         choice("对齐", "title.left", ("居中", "center"), ("左对齐", "left"), ("右对齐", "right"))),
        ("产量", flag("显示数值", P+"label.show"), color("颜色", P+"color", "primary"),
         number("柱宽", P+"barWidth", .75, .1, 1., .05)),
    )


def legend():
    return form(
        ("图例", choice("方向", "legend.orient", ("横向", "horizontal"), ("纵向", "vertical")),
         choice("布局", "$layout", ("堆叠", {}), ("分组", {ALL+"stack": "", "yAxis.max": 260})),
         number("柱宽", ALL+"barWidth", .75, .1, 1., .05)),
        ("图例排版", choice("团队", "$teams", ("四组", {}),
                         ("十组换行", {"@extra": True, "legend.overflow": "wrap"}),
                         hint="切到十组，缩窄窗口。横排图例按可用宽度换行，每个团队都可单独点击。")),
        ("系列显隐", *(flag(name, "!visible."+name, True) for name in ("设计", "开发", "验证", "交付"))),
        ("更多团队", *(flag(name, "!visible."+name, True, when=(("$teams", 1),))
                   for name in ("用户研究与访谈", "图形与交互设计", "前端工程与集成",
                                "基础设施与运维", "质量保证与评审", "客户服务与支持"))),
        ("配色", *(color(name, f"series.{i}.color", token) for i,(name,token) in
                 enumerate(zip(("设计", "开发", "验证", "交付"), ("primary", "success", "warning", "danger"))))),
    )


def tooltip():
    return form(
        ("读数", number("小数位", ALL+"valueFormat.precision", 0, 0, 5),
         text("单位", ALL+"unit", "单", 8), flag("平滑", ALL+"smooth", True)),
        ("测点", _symbols(ALL), size(ALL+"symbolSize", 6., "点径", when=((ALL+"showSymbol", 2),)),
         marker(ALL+"symbol", when=((ALL+"showSymbol", 2),))),
        ("颜色", color("东区", P+"color", "primary"), color("西区", Q+"color", "success")),
    )
