# -*- coding: utf-8 -*-
"""折线的连线方式、标记、面积、阈值和独立系列样式。"""

from .fields import choice, color, flag, number, form


def stroke(path, title="线型", first="solid", *, when=()):
    names = {"solid": "实线", "dashed": "虚线", "dotted": "点线"}
    keys = [first, *(k for k in names if k != first)]
    return choice(title, path, *((names[k], k) for k in keys), when=when)


def marker(path, first="circle", *, title="形状", when=()):
    names = {"circle": "圆形", "diamond": "菱形", "rect": "方形", "triangle": "三角形", "cross": "叉形"}
    keys = [first, *(k for k in names if k != first)]
    return choice(title, path, *((names[k], k) for k in keys), when=when)


def curve(prefix, title="连接"):
    return choice(title, "$"+prefix+"curve",
                  ("折线", {}), ("平滑", {prefix+"smooth": True}),
                  ("前阶梯", {prefix+"step": "start"}), ("中阶梯", {prefix+"step": "middle"}),
                  ("后阶梯", {prefix+"step": "end"}), hint="平滑与阶梯分别演示，避免相互覆盖。")


def gradient(*, when=()):
    return choice("渐变", "@gradient", ("关闭", None), ("浅色过渡", "fade"),
                  ("双色", "blend"), ("三色", "diverging"), when=when,
                  hint="各停靠点引用当前主题令牌，代码中的位置和颜色均可独立调整。")


def line():
    p = "series.1."
    s = p+"lineStyle."
    points = (("$points", 2, 3),)
    return form(
        ("实测线", curve(p),
         choice("标记", "$points", ("关闭", {}),
                ("仅首尾", {p+"markPoint.data": [{"dataIndex": 0, "name": "起点"},
                                                {"dataIndex": 96, "name": "终点"}]}),
                ("全部测点", {p+"showSymbol": True}),
                ("自动", {p+"showSymbol": "auto"}),
                ("仅末值", {p+"endLabel.show": True}),
                hint="端点标注绑定首尾原始行。自动模式在可见点超过 512 时省略点符号。"),
         choice("线型", s+"type", ("随预设", None), ("实线", "solid"), ("虚线", "dashed"), ("点线", "dotted"))),
        ("线条", number("线宽", s+"width", 2.6, 0., 9., .2),
         number("不透明度", s+"opacity", 1., .1, 1., .05),
         choice("线帽", s+"cap", ("圆头", "round"), ("平头", "butt"), ("方头", "square")),
         choice("转角", s+"join", ("圆角", "round"), ("斜角", "bevel"), ("尖角", "miter"))),
        ("测点", marker(p+"symbol", when=points),
         number("点径", p+"symbolSize", 6., 1., 22., .5, when=points),
         number("描边", p+"itemStyle.borderWidth", 1.5, 0., 6., .5, when=points),
         number("不透明度", p+"itemStyle.opacity", 1., .1, 1., .1, when=points)),
        ("填充", choice("面积", "$area", ("关闭", {}), ("填充", {p+"areaStyle.opacity": .22})),
         number("不透明度", p+"areaStyle.opacity", .22, .04, .9, .02, when=(("$area", 1),)),
         gradient(when=(("$area", 1),))),
        ("颜色", color("实测", p+"color", "success"),
         color("计划", "series.0.color", "primary"),
         color("测点填充", p+"itemStyle.color", "bg.elevated", when=points)),
        ("交互", choice("悬停", p+"emphasis", ("默认", {}), ("加粗", {"lineStyle": {"width": 6.}}),
                      ("标点", {"showSymbol": True, "symbolSize": 8.})),
         number("平滑度", p+"smooth", .5, .1, 1., .1, when=(("$"+p+"curve", 1),))),
        ("分段色", flag("阈值分色", "@levels"),
         number("第一档", "@low", 25, 12, 32, when=(("@levels", True),)),
         number("第二档", "@high", 45, 33, 50, when=(("@levels", True),))),
        ("阈值颜色", color("第一档", "@low_color", "warning", when=(("@levels", True),)),
         color("第二档", "@high_color", "danger", when=(("@levels", True),)),
         color("测点边框", p+"itemStyle.borderColor", "success", when=points)),
        ("末值", flag("带名称", p+"endLabel.showName", when=(("$points", 4),)),
         color("文字", p+"endLabel.color", "success", when=(("$points", 4),)),
         color("背景", p+"endLabel.background", "bg.elevated", when=(("$points", 4),))),
        ("选中", choice("点击选中", "$select", ("关闭", {}),
                         ("加粗", {"series.*.select.lineStyle.width": 5.5}),
                         ("高亮测点", {"series.*.select.showSymbol":True,"series.*.select.symbolSize":10.}),
                         hint="点击实测或计划，再次点击取消。"),
         choice("其余曲线", "$blur", ("保持", {}), ("弱化", {"series.*.blur.lineStyle.opacity":.18}),
                hint="悬停或选中一条曲线时，弱化其他曲线。"),
         flag("缺测断线", "@missing", hint="模拟两次短暂断报，画线和悬停都遵循缺口。")),
        ("计划线", stroke("series.0.lineStyle.type", first="dashed"),
         number("线宽", "series.0.lineStyle.width", 2., 0., 8., .5),
         flag("平滑", "series.0.smooth", hint="将计划间隔调至 2 或 4 小时，可以更清楚地对比转折处。")),
        ("计划测点", choice("计划间隔", "@plan_step", ("15 分钟", 1), ("1 小时", 4),
                         ("2 小时", 8), ("4 小时", 16), hint="只改变计划线。实测仍按 15 分钟记录。"),
         flag("标出测点", "series.0.showSymbol")),
        ("参考线", choice("参考", p+"markLine.data", ("关闭", []),
                       ("平均值", [{"type":"average"}]), ("最高值", [{"type":"max"}]),
                       ("最低值", [{"type":"min"}]), ("定值", [{"yAxis": 48., "name": "上限"}])),
         choice("高峰区间", p+"markArea.data", ("关闭", []),
                ("上午", [[{"xAxis": 8, "name": "早高峰"}, {"xAxis": 11}]]),
                ("下午", [[{"xAxis": 14, "name": "午高峰"}, {"xAxis": 17}]]))),
    )
