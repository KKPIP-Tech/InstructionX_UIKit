# -*- coding: utf-8 -*-
"""专题统计、项目计划和聚类树的特性。"""

from .cartesian import P, size, width
from .fields import choice, color, flag, form, number, text


def beeswarm():
    return form(
        ("样本", size(P+"symbolSize", 11., "点径", 3., 24.),
         size(P+"groupWidth", 144., "分组宽", 30., 260.), number("每组", "@count", 54, 12, 180, 6)),
        ("配色", color("统一颜色", P+"color", "primary")),
    )


def upset():
    labels = ["桌面端", "移动端", "网页端", "平板端"]
    return form(
        ("交集", choice("排序", P+"sort", ("输入顺序", "input"), ("数量", "value"), ("集合数", "degree")),
         choice("计数", P+"mode", ("互斥", "exclusive"), ("含超集", "inclusive")),
         size(P+"symbolSize", 10, "点径", 2., 24.)),
        ("集合", choice("顺序", P+"sets", ("桌面优先", labels), ("移动优先", labels[1:]+labels[:1]),
                      ("逆序", labels[::-1])),
         choice("组合", P+"combinations", ("全部", None), ("单端", [[s] for s in labels]),
                ("两两交集", [[a,b] for i,a in enumerate(labels) for b in labels[i+1:]]))),
    )


def marimekko():
    return form(
        ("分区", size(P+"gap", 4, "间距", 0., 20.), number("文字下限", P+"minLabelWidth", 42, 12, 200, 2),
         flag("转置", "@transpose")),
        ("版本", *(color(title, P+"colors."+title, token, when=(("@transpose", False),)) for title,token in
                 zip(("个人版", "专业版", "企业版"), ("primary", "success", "warning")))),
        ("区域", *(color(title, P+"colors."+title, token, when=(("@transpose", True),)) for title,token in
                 zip(("北区", "东区", "中区", "西区", "南区"), ("primary","success","warning","danger","text.secondary")))),
    )


def renko():
    return form(
        ("砖形", number("砖高", P+"brickSize", 1., .25, 2., .25), number("反转砖数", P+"reversal", 2, 1, 4),
         flag("未完成砖", P+"includePartial", True)),
        ("颜色", color("上涨", P+"upColor", "primary"), color("下跌", P+"downColor", "success")),
        ("网格", number("砖宽占比", P+"brickWidth", .86, .2, 1., .02),
         choice("锚点", P+"reference", ("首价", None), ("99.5 元", 99.5), ("100 元", 100.))),
    )


def gantt():
    return form(
        ("排程", size(P+"rowHeight", 24., "行高", 6., 48.),
         choice("聚焦", P+"activeId", ("全部", None), *((t, t) for t in ("评审","原型","数据","开发","联调","发布"))),
         flag("计划基线", "@baseline", True)),
        ("依赖", flag("显示依赖", "@links", True),
         width(P+"dependencyWidth", 1.2, when=(("@links", True),)),
         color("连线", P+"dependencyColor", "text.secondary", when=(("@links", True),))),
        ("节点", size(P+"milestoneSize", 24., "里程碑", 6., 48.), color("进度", P+"progressColor", "primary"),
         color("基线", P+"baselineColor", "text.secondary", when=(("@baseline", True),))),
        ("逾期", choice("检查日", P+"now", ("不检查", None), ("第 15 天", 15.), ("第 27 天", 27.)),
         color("逾期", P+"overdueColor", "danger", when=((P+"now", 1, 2),))),
    )


def flame():
    return form(
        ("栈帧", choice("排序", P+"sort", ("调用顺序", None), ("样本数", "value")),
         choice("方向", P+"orient", ("横向", "horizontal"), ("纵向", "vertical")),
         choice("层高", P+"levelHeight", ("自适应", None), ("紧凑", 22.), ("常规", 46.))),
        ("下钻", choice("根调用", P+"rootPath", ("全部", []),
                      *((k, ["主循环", k]) for k in ("输入", "绘图", "布局"))),
         flag("点击下钻", P+"drillDown", True), number("文字下限", P+"minLabelWidth", 24, 8, 200, 4)),
        ("路径导航", text("起点", P+"breadcrumb.rootLabel", "⌂", 8, when=((P+"rootPath", 1, 2, 3),))),
        ("缺失记录", flag("含缺失栈", "@missing"), text("缺失标注", P+"missingLabel", "∅", 8, when=(("@missing", True),))),
    )


def dendrogram():
    return form(
        ("聚类", number("阈值", P+"threshold", .6, 0., .96, .02), width(P+"lineWidth", 2.5),
         flag("拖动阈值", P+"draggable", True)),
        ("叶节点", choice("顺序", P+"leafOrder", ("原序", None), ("逆序", list(reversed(range(8)))),
                       ("交换分支", [4,5,6,7,0,1,2,3])),
         choice("标签", P+"labels", ("字母", list("ABCDEFGH")), ("序号", list("01234567")),
                ("样本名", [f"样本 {n}" for n in range(1,9)]))),
        ("颜色", color("主干", P+"trunkColor", "text.secondary"), color("阈值", P+"cutColor", "warning")),
        ("分支配色", color("第一组", "@branch_a", "primary"), color("第二组", "@branch_b", "success"),
         color("第三组", "@branch_c", "warning"), color("第四组", "@branch_d", "danger")),
    )
