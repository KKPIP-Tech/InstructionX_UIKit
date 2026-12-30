# -*- coding: utf-8 -*-
"""温度、流体、张量、粒子和多层场联合演示。"""

from .cartesian import P, Q, alpha, size, width
from .fields import choice, color, flag, form, number
from .lines import marker, stroke


def scale(lower, upper, path=P, shown=True):
    key = path+"colorScale."
    mid = (lower+upper)/2
    modes = [("线性", {}), ("发散", {key+"type": "diverging", key+"center": mid}),
             ("分段", {key+"type": "piecewise", key+"levels": [(lower+mid)*.5, mid, (mid+upper)*.5]})]
    if lower > 0:
        modes.append(("对数", {key+"type": "log"}))
    return ("色阶", choice("映射", "$"+path+"scale", *modes), flag("显示色标", key+"show", shown),
            alpha(path+"opacity"))


def temperature(path=P):
    return ("温度场", choice("插值", path+"interpolation", ("双线性", "bilinear"), ("最近邻", "nearest")),
            number("下限", path+"colorScale.min", 10., 4., 17.), number("上限", path+"colorScale.max", 40., 33., 50.))


def _thermal():
    return ("温区配色", color("低温", "@cold", "primary"), color("中温", "@warm", "warning"),
            color("高温", "@hot", "danger"))


def _extremes(*, when=()):
    return ("越界", flag("模拟超限", "@excursions", hint="左上角出现低温区，中心偏右出现高温区。", when=when),
            color("低于下限", P+"colorScale.under", "primary", when=(("@excursions", True),)),
            color("高于上限", P+"colorScale.over", "danger", when=(("@excursions", True),)))


def scalarField():
    return form(
        temperature(), scale(10, 40),
        ("边界", flag("缺测区重算", P+"renormalize", hint="仅参考周围的有效样本。"),
         color("缺测", P+"colorScale.missingColor", "bg.muted")),
        _extremes(), _thermal(),
    )


def _levels(path, filled):
    choices = [("示例级别", None), ("稀疏", [12, 18, 24, 30, 36]), ("密集", list(range(10, 41)))]
    if filled:
        choices = [(title, {path+"levels": values, path+"colorScale.levels": values} if values else {})
                   for title, values in choices]
    return choice("级别", "$bands" if filled else path+"levels", *choices)


def _contours(filled):
    # 各组只提供所有可选级别都包含的焦点值。
    lines = (("$mode", 0, 1),)
    shaded = (("$mode", 0 if filled else 1, 2),)
    return form(
        ("等值线", _levels(P, filled), number("主线间隔", P+"majorEvery", 2, 1, 8, when=lines),
         flag("显示标签", P+"label.show", True, when=lines)),
        ("图层", choice("显示", "$mode", ("填色和线" if filled else "仅线", {}),
                      ("仅线" if filled else "填色和线", {P+"filled": not filled}),
                      ("仅填色", {P+"filled": True, P+"showLines": False})),
         choice("聚焦", P+"focusLevel", ("关闭", None), ("18 °C", 18), ("30 °C", 30), when=lines),
         flag("色标", P+"colorScale.show", True)),
        ("主线", width(P+"majorLineStyle.width", 1.8 if filled else 2.4, when=lines),
         stroke(P+"majorLineStyle.type", when=lines), alpha(P+"majorLineStyle.opacity", when=lines),
         color("颜色", P+"majorLineStyle.color", "text.primary", when=lines)),
        ("基础线", width(P+"lineStyle.width", 1., when=lines), stroke(P+"lineStyle.type", when=lines),
         alpha(P+"lineStyle.opacity", when=lines), color("颜色", P+"lineStyle.color", "primary", when=lines)),
        ("填色", choice("插值", P+"interpolation", ("双线性", "bilinear"), ("最近邻", "nearest"), when=shaded),
         alpha(P+"opacity", when=shaded)),
        ("标签", color("文字", P+"label.color", "text.primary", when=((P+"label.show", True),))),
        ("缺测", flag("模拟缺测", "@missing"),
         flag("边界重算", P+"renormalize", when=shaded+(("@missing", True), (P+"interpolation", 0))),
         color("缺测颜色", P+"colorScale.missingColor", "bg.muted", when=shaded+(("@missing", True),))),
        _thermal(), _extremes(when=shaded),
    )


def contour():
    return _contours(False)


def filledContour():
    return _contours(True)


def meshField():
    visible = ((P+"showEdges", True),)
    return form(
        ("网格", flag("显示边线", P+"showEdges", True), width(P+"lineStyle.width", 1., when=visible),
         alpha(P+"lineStyle.opacity", .54, "边线", when=visible)),
        scale(40, 180),
        ("配色", color("无效单元", P+"invalidColor", "bg.muted"),
         color("边线", P+"lineStyle.color", "bg.elevated", when=visible)),
    )


def arrows(path, density, length, *, when=()):
    return ("箭头", size(path+"density", density, "间距", 8., 112., when=when),
            size(path+"length", length, "长度", 4., 66., when=when), width(path+"width", 1.5, when=when))


def _probe(path=P, *, when=()):
    return choice("拾取插值", path+"interpolation", ("双线性", "bilinear"), ("最近邻", "nearest"),
                  hint="在两个网格点之间移动指针，对比数值随位置的变化。", when=when)


def vectorField():
    return form(
        arrows(P, 24., 26.),
        ("测站", flag("离散站点", "@stations", hint="使用 [x, y, u, v] 行代替规则网格。"),
         size(P+"hitRadius", 26., "拾取半径", 1., 45., when=(("@stations", True),)),
         _probe(when=(("@stations", False),))),
        ("缺测", flag("模拟缺测", "@missing"), flag("边界重算", P+"renormalize",
               when=(("@missing", True), ("@stations", False), (P+"interpolation", 0)))),
        ("方向", flag("显示箭头", P+"showHead", True), flag("等长", P+"equalLength"),
         flag("静止区域", "@calm")),
        ("静止区", flag("零值点", P+"showZero", True, when=(("@calm", True),))),
        ("颜色", choice("着色", P+"colorBy", ("模长", "magnitude"), ("系列", "series")),
         color("系列", P+"color", "primary", when=((P+"colorBy", 1),))),
        scale(0., 2.2),
    )


def streamline():
    enabled = ((P+"showDirection", True),)
    field = (("@seeds", 1, 2, 3),)
    return form(
        ("路径", flag("种子点", P+"showSeed", True), flag("方向箭头", P+"showDirection", True),
         width(P+"lineStyle.width", 2.)),
        ("箭头", size(P+"arrowInterval", 108., "间距", 18., 256., when=enabled),
         size(P+"arrowSize", 5., "长度", when=enabled), alpha(P+"lineStyle.opacity")),
        scale(0., 2.),
        ("积分", choice("路径来源", "@seeds", ("给定路径", 0), ("4 个种子", 4), ("8 个种子", 8), ("16 个种子", 16),
                       hint="从 fieldRef 引用的速度场出发，按 seeds、step 和 maxSteps 计算。"),
         number("步长", P+"step", .055, .015, .16, .005, when=field),
         number("最多步数", P+"maxSteps", 72, 8, 144, 4, when=field)),
        ("底图", size(Q+"density", 48., "间距", 18., 90., when=field),
         size(Q+"length", 16., "箭长", 4., 32., when=field), color("箭头色", Q+"color", "success", when=field)),
    )


def lic():
    p = P+"lic."
    show = ((p+"arrows", True),)
    return form(
        ("卷积", number("半径", p+"radius", 7, 1, 32), number("对比度", p+"contrast", 2.85, .1, 6., .05),
         choice("核", p+"kernel", ("汉宁", "hann"), ("均匀", "box"))),
        ("采样", number("步长", p+"step", .8, .1, 1., .05), number("种子", p+"seed", 45, 0, 9999),
         flag("箭头", p+"arrows", True)),
        arrows(P, 64., 22., when=show),
        ("读数", _probe()),
        ("叠加", flag("等长", P+"equalLength", True, when=show), color("箭头", P+"color", "primary", when=show)),
    )


def tensorField():
    return form(
        ("主轴", choice("图符", P+"glyph", ("椭圆", "ellipse"), ("轴线", "axes")),
         size(P+"size", 33., "大小", 6., 64.), width(P+"lineWidth", 1.5)),
        ("量程", choice("单位", "@unit", ("MPa", "MPa"), ("kPa", "kPa"), ("Pa", "Pa")),
         choice("上限", "@limit", ("自适应", None), ("1.5 MPa", 1.5), ("4 MPa", 4.)),
         flag("接近各向同性", "@mixed")),
        ("数据", flag("规则网格", "@grid", hint="在网格上提供对称张量分量 Txx、Txy 和 Tyy。"),
         _probe(when=(("@grid", True),))),
        ("主轴判定", number("容差", P+"anisotropy", .025, 0., 1., .025, when=(("@mixed", True),))),
        ("颜色", color("正值", P+"positiveColor", "primary"), color("负值", P+"negativeColor", "success")),
    )


def windBarb():
    return form(
        ("风羽", size(P+"length", 36., "长度", 12., 56.), width(P+"width", 2.),
         choice("风速单位", "@unit", ("节", "kt"), ("m/s", "m/s"), ("km/h", "km/h"))),
        ("报文", flag("观测时刻", "@reports", hint="按时间标灰过期的观测，并在站点原点添加斜线。"),
         number("有效分钟", P+"maxAge", 8, 1, 15, when=(("@reports", True),))),
        ("测站", choice("最小间距", P+"density", ("全部", None), ("适中", 80.), ("稀疏", 140.)),
         color("颜色", P+"color", "primary"), number("风速系数", "@factor", 1., .1, 1.8, .1)),
    )


def particleTrace():
    return form(
        ("尾迹", number("采样数", P+"tailLength", 21, 2, 21), number("寿命", P+"lifetime", 1., .08, 1., .04),
         size(P+"headSize", 6., "头部", 1., 20.)),
        ("方向", flag("显示方向", P+"showDirection", True),
         size(P+"arrowSize", 7., "箭头", when=((P+"showDirection", True),)),
         number("断点间隔", P+"maxGap", .1, .02, .16, .01, hint="样本间隔 0.046 秒，低于它时不再连接相邻帧。")),
        ("颜色", color("头部", P+"lineStyle.color", "primary"), color("尾部", P+"ageColor", "text.secondary"),
         alpha(P+"lineStyle.opacity")),
        ("时序", flag("乱序", "@delayed", hint="让 5 条采样迟到，最早的一条迟到 0.23 秒。"),
         number("容忍秒数", P+"lateness", 0., 0., .3, .01, when=(("@delayed", True),),
                hint="超过容忍时长的旧点丢弃。调至 0.24 秒可恢复全部采样。"),
         flag("主动分段", "@split", hint="每个粒子在第 10 个采样前设置 breakBefore。")),
        ("线条", width(P+"lineStyle.width", 2), number("跳变上限", P+"maxJump", 1., .02, 1., .01)),
    )


def fieldSlice():
    return form(
        ("剖线", choice("路径", "path", ("斜线", None), ("水平", [[-1.9, 0.], [1.9, 0.]]),
                      ("垂直", [[.7, -1.2], [.7, 1.2]]),
                      ("折线", [[-1.9, -.9], [-.8, .2], [.5, .2], [1.8, -.8]])),
         number("步长", "step", .02, .005, .25, .005), flag("显示色标", "color_scale.show", True)),
        ("色阶", number("下限", "color_scale.min", 10., 4., 17.), number("上限", "color_scale.max", 40., 33., 50.)),
        ("剖面", width("line_style.width", 2.), stroke("line_style.type"), alpha("line_style.opacity")),
    )


def slopeField():
    return form(
        arrows(P, 24., 16.),
        ("拾取", size(P+"hitRadius", 16., "拾取半径", 1., 45.)),
        ("方向场", flag("显示箭头", P+"showHead"), flag("等长", P+"equalLength", True),
         color("颜色", P+"color", "primary")),
        ("解曲线", width("@line_width", 2., hint="解曲线共用 lineStyle.width，方向箭头可单独调节。"),
         choice("线型", "@dash", ("实线", None),
                ("虚线", "dashed"), ("点线", "dotted"), hint="用 lineStyle.type 切换解曲线线型。"),
         flag("标出测点", "@samples", hint="用 showSymbol 显示每一条解曲线的采样点。")),
        ("起点", marker("series.5.symbol"), size("series.5.symbolSize", 8, "点径")),
    )


def fieldOverlay():
    v = "series.2."
    return form(
        ("叠加", flag("温度场", "!visible.温度", True), flag("等温线", "!visible.等温线", True),
         flag("流向", "!visible.流向", True)),
        temperature(), scale(10., 40.),
        ("等温线", choice("级别", Q+"levels", ("示例级别", None), ("稀疏", [14, 20, 26, 38]),
                      ("密集", list(range(10, 41)))),
         width(Q+"lineStyle.width", 1.), flag("标签", Q+"label.show", True)),
        ("主线", number("间隔", Q+"majorEvery", 2, 1, 6), width(Q+"majorLineStyle.width", 1.),
         stroke(Q+"majorLineStyle.type"), color("线色", Q+"majorLineStyle.color", "text.primary")),
        ("标注", choice("聚焦", Q+"focusLevel", ("关闭", None), ("26 °C", 26), ("20 °C", 20),
                      hint="突出单条等温线，其余级别淡化。"),
         color("标签色", Q+"label.color", "text.primary", when=((Q+"label.show", True),))),
        ("填色", flag("等温区", Q+"filled"), alpha(Q+"opacity", .8, when=((Q+"filled", True),)),
         _probe(Q)),
        ("数据", _probe(v)),
        arrows(v, 43., 24.),
        ("流向", flag("等长", v+"equalLength", True), flag("箭头", v+"showHead", True),
         color("颜色", v+"color", "warning")),
    )
