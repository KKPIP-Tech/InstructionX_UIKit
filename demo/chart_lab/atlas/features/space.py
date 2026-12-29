# -*- coding: utf-8 -*-
"""三维表面、点、轨迹与组合曲面。导航器与相机控制独立于系列样式。"""

from .cartesian import ALL, P, alpha, size, width
from .fields import choice, color, flag, form, number, text
from .lines import stroke


def navigation(key):
    from ..space import axis_names
    return form(
        ("导航器", choice("位置", "viewNavigator.position", ("右上", "topRight"), ("左上", "topLeft"),
                       ("右下", "bottomRight"), ("左下", "bottomLeft")),
         number("大小", "viewNavigator.size", 128, 88, 168, 8),
         flag("投影按钮", "viewNavigator.showProjection", True)),
        ("轴名称", *(text(axis+" 轴", f"grid3D.labels.{i}", label, 16,
                       hint="修改坐标轴文字，清空则隐藏该轴名称。回车后生效。")
                    for i, (axis, label) in enumerate(zip("XYZ", axis_names(key))))),
        ("视角文字", choice("方向", "$faces", ("坐标轴", {}),
                         ("方位", {"viewNavigator.labels."+k: v for k, v in
                                 {"+X":"右", "-X":"左", "+Y":"后", "-Y":"前", "+Z":"上", "-Z":"下"}.items()}),
                         hint="以从负 Y 轴观察原点为前视，正 Z 轴为上。"),
         text("正交", "viewNavigator.labels.orthographic", "正交投影", 6, when=(("viewNavigator.showProjection", True),)),
         text("透视", "viewNavigator.labels.perspective", "透视投影", 6, when=(("viewNavigator.showProjection", True),))),
        ("坐标比例", number("横轴倍率", "~grid3D.scale.0", 1., .25, 3., .05),
         number("纵轴倍率", "~grid3D.scale.1", 1., .25, 3., .05),
         number("Z 倍率", "~grid3D.scale.2", 1., .25, 3., .05)),
    )


def palette(low, high, *, path=P, when=()):
    c = path+"colorScale."
    mid = (low+high)*.5
    return ("色阶", choice("映射", "$scale", ("线性", {}), ("发散", {c+"type":"diverging", c+"center":mid}),
                        ("分段", {c+"type":"piecewise", c+"levels":[(mid+low)*.5, mid, (mid+high)*.5]}),
                        when=when),
            flag("显示色标", "colorScale.show", True, when=when), alpha(path+"opacity"))


def light(*, double=True, path=P):
    shade = ((path+"shading", True),)
    return ("光照", flag("着色", path+"shading", True), flag("平面法线", path+"flatShading", when=shade),
            flag("双面", path+"doubleSided", double, when=shade),
            choice("光源", path+"light", ("左前", None), ("正上", [0.,0.,1.]), ("右侧", [1.,.3,.2]),
                   ("背面", [0.,.6,-1.]), when=shade))


def edges(initial=.46, *, enabled=True, path=P):
    on = ((path+"showEdges", enabled),)
    return ("边线", stroke(path+"lineStyle.type", when=on), width(path+"lineStyle.width", 1., when=on),
            alpha(path+"lineStyle.opacity", initial, when=on),
            color("颜色", path+"lineStyle.color", "text.primary", when=on))


def grid(interval, *, visible=True, path=P+"interval"):
    return ("网格", flag("边线", P+"showEdges", visible),
            number("间隔", path, interval, 1, 16, when=((P+"showEdges", True),)))


def surface3D():
    return form(
        grid(4), edges(.18), light(), palette(-.3, 1.1),
        ("形态", number("高程倍率", "@factor", 1., .5, 2., .1),
         choice("显示", "$wire", ("曲面", {}), ("线框", {P+"wireframe": True}),
                ("消隐线框", {P+"wireframe": True, P+"hiddenLine": True}))),
    )


def points(path):
    return choice("图符", path+"symbol", ("球体", "sphere"), ("圆点", "circle"),
                  ("菱形", "diamond"), ("方形", "square"))


def labels(path):
    return ("点编号", flag("显示编号", path+"label.show"),
            number("数量上限", path+"label.maxCount", 32, 1, 100, when=((path+"label.show", True),)))


def brush():
    return ("框选", flag("允许框选", "brush3D.enabled", True),
            flag("穿透选择", "brush3D.through", when=(("brush3D.enabled", True),),
                 hint="同时选取被前景遮住的点。"))


def scatter3D():
    return form(
        ("散点", points(ALL), size(ALL+"symbolSize", 9, "点径"), alpha(ALL+"opacity")),
        ("分组", *(flag(f"组 {i+1}", f"series.{i}.visible", True) for i in range(3))),
        ("配色", *(color(f"组 {i+1}", f"series.{i}.color", token)
                 for i,token in enumerate(("primary","success","warning")))),
        ("坐标域", choice("范围", "grid3D.bounds", ("示例", None),
                       ("宽松", [[-3.,-3.,-3.], [3.,3.,3.]]), ("对称", [[-2.5]*3, [2.5]*3]))),
        labels(ALL), brush(),
    )


def bubble3D():
    return form(
        ("气泡", points(P), size(P+"minSize", 4, "最小直径", 1., 14.), size(P+"maxSize", 38, "最大直径", 16., 68.)),
        ("权重", choice("面积映射", P+"sizeRange", ("0–100", None), ("0–50", [0,50]),
                      ("20–80", [20,80]), ("0–150", [0,150]))),
        palette(0, 100), labels(P), brush(),
    )


def line3D():
    on = ((P+"showSymbol", True),)
    cursor = ((P+"timeCursor", 0),)
    return form(
        ("轨迹", width(P+"width", 3), stroke(P+"lineStyle.type"),
         choice("尾迹", P+"tail", ("全部", None), ("40 段", 40), ("120 段", 120), ("200 段", 200))),
        ("测点", flag("测点", P+"showSymbol", True), number("间隔", P+"symbolInterval", 20, 1, 60, when=on),
         size(P+"symbolSize", 6., "点径", when=on)),
        ("时间标记", choice("位置", P+"timeCursor", ("最新值", "last"), ("关闭", None)),
         size(P+"cursorSize", 14., "直径", when=cursor), color("颜色", P+"cursorColor", "primary", when=cursor)),
        ("采样", flag("模拟间断", "@pause"),
         number("间隔上限", P+"maxTimeGap", .1, .04, 1., .02, when=(("@pause", True),))),
        ("着色", flag("显示色标", "colorScale.show", True), alpha(P+"opacity")),
    )


def bar3D():
    plane = ((P+"zeroPlane", True),)
    return form(
        ("柱体", number("宽度", P+"barWidth", .82, .1, 1., .02), number("间隙", P+"gap", 0., 0., .8, .05),
         flag("着色", P+"shading", True)),
        ("基准面", flag("显示平面", P+"zeroPlane", True), number("高度", P+"baseline", 0., -2., 5., .25, when=plane),
         color("颜色", P+"planeColor", "text.secondary", when=plane)),
        ("负值", color("颜色", P+"negativeColor", "danger")),
        palette(-2, 6),
    )


def mesh3D():
    return form(
        ("单元", choice("着色", "@cells", ("按顶点", False), ("按面", True)),
         flag("面编号", "@named", hint="给每个三角面分配稳定的 F 编号，点选查看。")),
        ("网格", flag("边线", P+"showEdges", True), flag("线框", P+"wireframe"),
         flag("隐藏背线", P+"hiddenLine", when=((P+"wireframe", True),))),
        edges(.54), light(), palette(-.3, 1.05),
    )


def wireframe3D():
    return form(
        ("线框", flag("隐藏背线", P+"hiddenLine", True), number("间隔", P+"interval", 1, 1, 12),
         stroke(P+"lineStyle.type")),
        ("网线", width(P+"lineStyle.width", 1.35), alpha(P+"lineStyle.opacity", .92),
         color("颜色", P+"lineStyle.color", "text.primary")),
    )


def parametric3D():
    return form(
        grid(3, path="@interval"), edges(.25), light(), palette(-1, 1),
        ("拓扑", flag("闭合 U", "@closed_u", True), flag("闭合 V", "@closed_v", True),
         flag("端部封口", "@cap", when=(("@closed_u", True),("@closed_v", False))),
         flag("翻转法线", "@reverse", when=((P+"doubleSided", False),))),
    )


def contour_lines(terrain=False):
    focus = (20, 60, 100) if terrain else (.05, .45, .85)
    levels = [20,40,60,80,100] if terrain else [-.15,.05,.25,.45,.65,.85]
    fine = list(range(10,111,10)) if terrain else [n/100 for n in range(-15,96,10)]
    return ("等高线", choice("级别", P+"levels", ("示例", levels), ("稀疏", list(focus)), ("密集", fine)),
            choice("聚焦", P+"focusLevel", ("无", None), *((str(x), x) for x in focus)),
            flag("数值", P+"showLabels", not terrain))


def contour_paint():
    return ("轮廓", width(P+"contourStyle.width", 2.), flag("按级着色", P+"colorByLevel"),
            color("固定颜色", P+"contourStyle.color", "text.primary", when=((P+"colorByLevel", False),)))


def contour3D():
    return form(
        contour_lines(),
        ("投影", flag("投影到底面", P+"projectBase", True),
         number("底面", P+"baseline", -.7, -.7, -.2, .05, when=((P+"projectBase", True),))),
        contour_paint(), grid(1, visible=False), edges(), light(), palette(-.3, 1.1),
    )


def terrain3D():
    return form(
        ("地形", number("垂向倍率", "@factor", 2.4, .5, 4., .1,
                      hint="exaggeration 放大垂直起伏，悬停时仍显示原始高程。"),
         number("基准面", "@base", 0., -30., 20., 5., hint="baseline 指定投影平面与放大的起算高度。"),
         flag("投影", P+"projectBase")),
        contour_lines(True), contour_paint(), grid(1, visible=False), edges(), light(), palette(-10, 125),
    )


def waterfall3D():
    return form(
        ("频谱", number("间距倍率", "@spacing", 1., .4, 1.5, .1), width(P+"lineStyle.width", 1.6),
         choice("加粗", "@selected", ("关闭", None), ("最新", -1), ("中间", 8), ("首条", 0))),
        ("峰值", flag("标出峰值", P+"showPeaks", True),
         size(P+"symbolSize", 5., "点径", when=((P+"showPeaks", True),))),
        palette(-.03, 1.05),
    )


def ribbon3D():
    return form(
        ("带面", flag("边线", P+"showEdges", True),
         number("带宽倍率", "@span", 1., .3, 1.4, .1)),
        edges(), light(double=False), palette(.19, .45),
    )
