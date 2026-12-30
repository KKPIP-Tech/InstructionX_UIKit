# -*- coding: utf-8 -*-
"""树与关系网络、路线和分区地图的交互特性。"""

from .cartesian import P, alpha, cell_scale, size, width
from .fields import choice, color, flag, form, number, text
from .lines import stroke
from .shares import angle


def labels():
    return flag("显示标签", P+"label.show", True)


def hierarchy(roots):
    return ("层级", choice("根节点", P+"rootPath", ("全部", []), *((name, [name]) for name in roots)),
            flag("允许下钻", P+"drillDown", True), alpha(P+"depthFade", .22, "层级淡化"))


def sunburst():
    return form(
        ("圆环", choice("内径", P+"innerRadius", ("32%", "32%"), ("10%", "10%"), ("48%", "48%"), ("50%", "50%")),
         choice("环宽", P+"ringWidth", ("自适应", None), ("紧凑", 16.), ("常规", 32.)),
         size(P+"gap", 2, "间距", 0., 10.)),
        ("文字", labels(), number("最小角", P+"minAngle", 10, 0, 90, 5), angle()),
        hierarchy(("研发", "设计", "运营")),
        ("突出", choice("节点", P+"selectedPath", ("关闭", []), ("设计", ["设计"]),
                      ("算法", ["研发", "算法"]), ("服务", ["运营", "服务"])),
         text("中心标题", P+"centerText", "总人数", 8, when=((P+"rootPath", 0),))),
    )


def treemap():
    return form(
        ("分区", size(P+"gap", 4, "间距", 0., 16.), labels(),
         number("标签面积", P+"minLabelArea", 920, 0, 30000, 100, hint="面积小于此值时省略叶节点文字。")),
        hierarchy(("构建", "文档", "源文件")),
        ("导航", flag("路径导航", P+"breadcrumb.show", True, hint="进入任意目录后可查看及返回上层。"),
         text("起点", P+"breadcrumb.rootLabel", "全部目录", 10, when=((P+"breadcrumb.show", True), (P+"rootPath", 1, 2, 3))),
         choice("突出", P+"selectedPath", ("关闭", []), ("构建", ["构建"]), ("手册", ["文档", "手册"]))),
    )


def tree():
    return form(
        ("结构", choice("方向", P+"orient", ("向右", "LR"), ("向左", "RL"), ("向下", "TB"), ("向上", "BT")),
         choice("连线", P+"edge", ("曲线", "curve"), ("直角", "orthogonal")),
         choice("折叠", P+"collapsedPaths", ("展开", []), ("计算", [["root", "计算"]]),
                ("三组", [["root", name] for name in ("接入", "计算", "存储")]), ("根节点", [["root"]]))),
        ("节点", size(P+"symbolSize", 24, "直径", 4., 38.), labels(), flag("点按折叠", P+"collapsible", True)),
        ("焦点", choice("起始分支", P+"rootPath", ("全部", []),
                      *((name, ["root", name]) for name in ("接入", "计算", "存储"))),
         choice("突出", P+"selectedPath", ("关闭", []), ("接入", ["root", "接入"]),
                ("队列", ["root", "计算", "队列"]), ("存储", ["root", "存储"])),
         alpha(P+"depthFade", .22, "层级淡化")),
        ("返回", flag("路径导航", P+"breadcrumb.show", True, when=((P+"rootPath", 1, 2, 3),)),
         text("起点", P+"breadcrumb.rootLabel", "‹", 10, when=((P+"breadcrumb.show", True),))),
        ("连线", width(P+"lineStyle.width", 1.5), alpha(P+"lineStyle.opacity", .67),
         color("颜色", P+"lineStyle.color", "text.secondary")),
    )


def network(opacity):
    return ("关系", alpha(P+"lineStyle.opacity", opacity, "连线"),
            alpha(P+"itemStyle.opacity", 1., "节点"),
            alpha(P+"inactiveOpacity", .13, "弱化", hint="悬停或点选节点，观察非关联项的透明度。"))


def sankey():
    return form(
        ("流向", size(P+"nodeWidth", 18, "节点宽", 3., 56.), size(P+"nodeGap", 24, "间距", 0., 48.),
         number("曲率", P+"curveness", .45, 0., 1., .05)),
        network(.42),
        ("标签", labels(), flag("节点数值", P+"label.showValue", True, when=((P+"label.show", True),)),
         color("流带", P+"lineStyle.color", "primary")),
    )


def graph():
    force = (("@layout", 1),)
    return form(
        ("布局", choice("排列", "@layout", ("环形", "circular"), ("力导向", "force"), ("固定坐标", "fixed")),
         flag("允许拖动", P+"draggable", True),
         choice("锚定", P+"fixedPositions", ("无", {}), ("接入", {0: [.5, .5]}),
                ("首尾", {0: [0., .5], 11: [1., .5]}))),
        ("节点", labels(), number("点径系数", "@scale", 1., .4, 2., .1), color("填充", P+"itemStyle.color", "primary")),
        ("连线", width(P+"lineStyle.width", 1.6), number("曲率", P+"curveness", 0., -.8, .8, .05),
         color("颜色", P+"lineStyle.color", "text.secondary")),
        network(.58),
        ("力导向", number("迭代数", P+"force.iterations", 72, 1, 256, when=force),
         number("每帧步数", P+"force.iterationsPerFrame", 3, 1, 16, when=force),
         number("种子", P+"force.seed", 2026, 0, 9999, when=force)),
    )


def lines():
    trail = P+"trailEffect."
    enabled = ((trail+"show", True),)
    return form(
        ("路线", width(P+"lineStyle.width", 2.6), stroke(P+"lineStyle.type"),
         number("曲率", P+"lineStyle.curveness", .27, -.8, .8, .05)),
        ("端点", choice("起止", P+"symbol", ("圆点箭头", ["circle", "arrow"]), ("双圆点", ["circle", "circle"]),
                      ("双向", ["arrow", "arrow"]), ("方菱", ["rect", "diamond"]), ("关闭", ["none", "none"])),
         flag("站名", P+"endLabel.show", True), color("线条", P+"lineStyle.color", "primary")),
        ("大小", size(P+"symbolSize.0", 8, "起点"), size(P+"symbolSize.1", 13, "终点"),
         alpha(P+"lineStyle.opacity")),
        ("亮点", flag("显示亮点", trail+"show", True), size(trail+"symbolSize", 8, "点径", when=enabled),
         color("颜色", trail+"color", "primary", when=enabled)),
        ("节奏", choice("时钟", trail+"clock", ("随数据", "data"), ("计时器", "timer"), when=enabled),
         number("周期秒", trail+"period", 4., .5, 10., .25, when=enabled+((trail+"clock", 1),))),
    )


def map():
    return form(
        ("分区", width(P+"itemStyle.borderWidth", 2, "边界宽", 0.),
         color("边界", P+"itemStyle.borderColor", "border.strong"), labels()),
        cell_scale(100, 450),
        ("筛选", choice("范围", P+"colorScale.filter", ("全部", None), ("不足 200", [0, 199]),
                      ("200 起", [200, 450]), ("350 起", [350, 450])),
         flag("显示缺报", P+"colorScale.showMissing", True),
         color("缺报", P+"colorScale.missingColor", "bg.muted", when=((P+"colorScale.showMissing", True),))),
    )
