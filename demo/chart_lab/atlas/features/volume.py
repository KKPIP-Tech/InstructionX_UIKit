# -*- coding: utf-8 -*-
"""空间矢量、流线、体场与工程示例。数据只在宿主的示例函数中产生。"""

from .cartesian import P, alpha, size, width
from .fields import choice, color, flag, form, number
from .lines import stroke
from .space import edges, light, palette


def vectorField3D():
    heads = ((P+"showHead", True),)
    return form(
        ("矢量", number("长度", P+"length", .285, .05, .7, .025),
         flag("等长", "@equal", True), width(P+"width", 2.),
         choice("锚点", P+"anchor", ("中心", "center"), ("起点", "base"), ("终点", "tip"))),
        ("采样层", choice("层面", P+"layers", ("全部", None), ("下层", [-.7]), ("中层", [0.]),
                       ("上层", [.7]), ("上下两层", [-.7,.7])),
         choice("参考幅度", P+"reference", ("自动", None), ("1.0", 1.), ("1.5", 1.5), ("2.0", 2.),
                when=(("@equal", False),))),
        ("箭头", flag("显示", P+"showHead", True),
         number("长度占比", P+"headRatio", .28, .05, 1., .05, when=heads),
         number("斜率", P+"headSlope", .44, .1, 1.2, .05, when=heads)),
        ("零矢量", flag("注入零矢量", "@zero"), flag("零值标记", P+"showZero", True, when=(("@zero", True),)),
         size(P+"zeroSize", 4., "直径", when=(("@zero", True),(P+"showZero", True)))),
        palette(0, 1.8),
    )


def flow(tube=False):
    direction = ((P+"direction", True),)
    return (
        ("流向", flag("方向箭头", P+"direction", not tube),
         number("箭头间隔", P+"arrowInterval", 16 if tube else 18, 3, 60, when=direction),
         (choice("箭头长度", P+"arrowLength", ("自动", None), ("短", .14), ("中", .24), ("长", .35),
                 when=direction) if tube else number("箭头长度", P+"arrowLength", .145, .04, .6, .02, when=direction)),
         number("箭头斜率", P+"headSlope", .44, .1, 1.2, .05, when=direction)),
        ("种子", flag("标记起点", P+"showSeed", not tube),
         size(P+"seedSize", 6., "直径", when=((P+"showSeed", True),))),
        palette(.36, 1.16),
    )


def streamline3D():
    return form(
        ("流线", number("条数", "@count", 11, 1, 26), width(P+"width", 2.4)),
        *flow(),
    )


def streamtube3D():
    return form(
        ("流管", number("条数", "@count", 4, 1, 12),
         number("半径倍率", "@radius", 1., .25, 2., .05), number("截面边数", P+"sides", 12, 3, 30)),
        ("表面", flag("端部封口", P+"caps", True), flag("着色", P+"shading", True)),
        *flow(True),
    )


def sampler():
    return choice("插值", P+"interpolation", ("三线性", "linear"), ("最近邻", "nearest"))


def slice3D():
    cross = ((P+"crosshair", True),)
    return form(
        ("切片", choice("平面", P+"planes", ("正交三面", None), ("YZ", ["i"]), ("XZ", ["j"]), ("XY", ["k"]),
                      ("双面", ["i","k"]), ("斜切", [dict(normal=[1.,-.65,.4])]),
                      ("斜切与 XY", [dict(normal=[1.,1.,0.]),"k"])), sampler()),
        ("交点", *(number(name, P+f"cursor.{i}", val, 0., 48., .5)
                  for i,(name,val) in enumerate(zip(("I","J","K"), (27.,22.,23.))))),
        ("准线", flag("十字准线", P+"crosshair", True), width(P+"crosshairStyle.width", 1.5, when=cross),
         alpha(P+"crosshairStyle.opacity", .46, when=cross),
         color("颜色", P+"crosshairStyle.color", "text.primary", when=cross)),
        palette(0, 1),
    )


def isosurface3D():
    return form(
        ("等值面", number("阈值", P+"threshold", .68, .28, .95, .02, when=((P+"levels", 0),)),
         choice("级别", P+"levels", ("单层", None), ("双层", [.42,.71]), ("三层", [.31,.57,.81])),
         choice("内侧", P+"inside", ("低于阈值", "below"), ("高于阈值", "above"))),
        ("剖切", choice("切面", P+"clipPlane", ("无", None),
                      ("沿 X", dict(normal=[1,0,0], point=[0.]*3)),
                      ("沿 Z", dict(normal=[0,0,-1], point=[0.]*3)),
                      ("斜切", dict(normal=[1,1,.5], point=[0.]*3))),
         flag("封口", P+"cap", when=((P+"clipPlane", 1,2,3),))),
        ("线框", flag("边线", P+"showEdges"), flag("仅线框", P+"wireframe"),
         flag("隐藏背线", P+"hiddenLine", when=((P+"wireframe", True),))),
        edges(), light(), palette(-1, 1),
    )


def volume3D():
    absorb = (("@mip", False),)
    return form(
        ("体绘制", flag("最大值投影", "@mip"), sampler(), number("步长", "@step", .026, .01, .12, .005)),
        ("吸收", choice("传递函数", P+"transfer", ("示例", None), ("线性", [[0.,0.],[1.,5.]]),
                      ("仅高值", [[0.,0.],[.45,0.],[1.,14.]]),
                      ("突出低值", [[0.,0.],[.2,3.],[.4,.4],[1.,0.]]), when=absorb),
         number("终止阈值", P+"termination", .995, .35, 1., .005, when=absorb)),
        ("取样域", choice("裁切", P+"clipBox", ("完整", None), ("左半", [[0]*3,[23,47,47]]),
                       ("右半", [[24,0,0],[47]*3]), ("中心", [[12]*3,[35]*3])),
         flag("跳过空块", P+"skipEmpty", True, hint="保留像素精度，跳过不贡献颜色的空间。")),
        palette(0, 1),
    )
