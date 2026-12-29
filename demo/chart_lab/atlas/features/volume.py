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
         flag("等长", "@equal", True, hint="关闭 equalLength 后，箭长可随矢量大小变化。"), width(P+"width", 2.),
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
         flag("跳过空块", P+"skipEmpty", True, hint="保留像素精度，跳过不贡献颜色的空间。", when=absorb)),
        ("资源", choice("块边长", P+"brickSize", ("32", 32), ("16", 16), ("8", 8), ("4", 4),
                       when=absorb+((P+"skipEmpty", True),),
                       hint="体素分块边长。比较此帧的空块数与总块数。"),
         choice("步数上限", P+"maxSteps", ("4096", 4096), ("1024", 1024), ("512", 512),
                hint="每条射线的采样预算，所有档位均覆盖当前完整采样范围。"),
         choice("纹理上限", P+"textureBudget", ("256 MiB", 256 << 20), ("8 MiB", 8 << 20),
                ("1 MiB", 1 << 20), ("512 KiB", 512 << 10),
                hint="改变允许的容量，保持 48³ 个原始体素与采样精度。")),
        palette(0, 1),
    )


def voxel3D():
    scalar = (("@classes", 0),)
    classified = (("@classes", 1),)
    return form(
        ("分类", choice("类型", "@classes", ("连续密度", False), ("密度等级", True)),
         choice("显示", P+"showCategories", ("全部", None), ("低密度", [0]), ("中密度", [1]),
                ("高密度", [2]), ("中高密度", [1, 2]), when=classified)),
        ("等级配色", color("低", "@outer", "primary", when=classified),
         color("中", "@middle", "success", when=classified), color("高", "@inner", "warning", when=classified)),
        ("体素", number("间隙", P+"gap", 0., 0., .65, .05), flag("着色", P+"shading", True),
         choice("密度", P+"threshold", ("全部", None), ("外壳", [.16,.4]), ("核心", [.52,1.]),
                ("中间层", [.37,.72]), when=scalar)),
        ("剖切", choice("切口", P+"excludeBoxes", ("前上方", None), ("无", []),
                      ("右下方", [[[0,-6,-5],[6,6,0]]]), ("中心通孔", [[[-2,-2,-5],[2,2,5]]])),
         choice("范围", P+"clipBox", ("完整", None), ("纵切", [[-6,-1,-5],[6,1,5]]),
                ("横切", [[-6,-6,-1],[6,6,1]]), ("局部", [[-4,-4,-4],[4,4,4]]))),
        ("网格", flag("边线", P+"showEdges", True),
         stroke(P+"lineStyle.type", when=((P+"showEdges", True),)),
         width(P+"lineStyle.width", .85, when=((P+"showEdges", True),))),
        ("描边", alpha(P+"lineStyle.opacity", .35, when=((P+"showEdges", True),)),
         color("颜色", P+"lineStyle.color", "text.primary", when=((P+"showEdges", True),))),
        palette(0, 1, when=scalar),
    )


def deformation3D():
    original = ((P+"showOriginal", True),)
    return form(
        ("单元", choice("着色", "@cells", ("按节点", False), ("按单元", True)),
         flag("粗网格", "@coarse", hint="用 4 × 2 个单元替代 24 × 8 个单元。切换平面法线可比较折面与平滑着色。"),
         flag("隐藏背线", P+"hiddenLine", when=((P+"wireframe", True),))),
        ("位移", number("放大系数", P+"factor", 28., 1., 32., 1.),
         flag("变形网格", P+"showEdges", True), flag("仅线框", P+"wireframe")),
        ("原始网格", flag("显示", P+"showOriginal", True),
         stroke(P+"originalStyle.type", first="dashed", when=original),
         width(P+"originalStyle.width", 1., when=original)),
        ("原始描边", alpha(P+"originalStyle.opacity", .35, when=original),
         color("颜色", P+"originalStyle.color", "text.primary", when=original)),
        edges(.4), light(), palette(0, 3.25),
    )


def ellipsoid(cov=False):
    axis = ((P+"showAxes", True),)
    return (
        ("形状", number("标准差倍数" if cov else "缩放系数", "@factor", 2. if cov else 1.,
                      .25, 3. if cov else 1.75, .05, when=(("@normalize", False),)),
         flag("归一化", "@normalize", hint="统一最长半轴，比较各个椭球的形状。"),
         number("采样数", P+"detail", 24 if cov else 14, 6, 32, 2)),
        ("椭球", flag("表面", P+"showSurface", True), flag("着色", P+"shading", True, when=((P+"showSurface", True),)),
         alpha(P+"opacity", .56 if cov else 1., when=((P+"showSurface", True),))),
        ("主轴", flag("显示", P+"showAxes", True), width(P+"axisWidth", 2. if cov else 1.6, when=axis),
         color("正值", P+"positiveColor", "success", when=axis),
         number("判别阈值", P+"anisotropy", .025, .001, .45, .01, when=axis)),
        ("截面", choice("朝向", P+"section", ("无", None),
                      *((f"主轴 {i+1}", dict(id=0 if cov else 8,axis=i)) for i in range(3))),
         choice("观测组" if cov else "张量", P+"section.id",
                *((str(i+1), i) for i in ([0, 1, 2] if cov else [8, *range(8), *range(9, 24)])),
                when=((P+"section", 1, 2, 3),)),
         flag("显示色标", "colorScale.show", True)),
    )


def tensor3D():
    return form(
        *ellipsoid(),
        ("退化", flag("零张量", "@nulls", hint="令 6 个测点的张量分量全部为零，以点代替椭球。"),
         size(P+"zeroSize", 5., "点径", 1., 22., when=(("@nulls", True),))),
        ("特征值", flag("引入负值", "@signed"),
         color("负值轴", P+"negativeColor", "danger", when=(("@signed",True),(P+"showAxes",True)))),
    )


def uncertainty3D():
    return form(
        ("观测点", flag("显示点集", "@samples", True),
         size(P+"pointSize", 5., "直径", when=(("@samples", True),))),
        ("退化", flag("首组重合", "@identical", hint="令首组所有观测位置相同，其协方差矩阵为零。"),
         size(P+"zeroSize", 5., "点径", 1., 22., when=(("@identical", True),))),
        *ellipsoid(True),
    )


def network3D():
    return form(
        ("布局", choice("播放时", "@motion", ("位置不变", "static"), ("固定中心", "hubs"),
                      ("全部移动", "moving"), hint="位置和固定状态由 Demo 提供。播放或单步查看下一帧。")),
        ("节点", size("@hub", 18., "中心直径", 5., 40.), size("@leaf", 10., "外围直径", 3., 26.),
         flag("编号", P+"showLabel")),
        ("关系", number("捆绑程度", P+"bundle", .36, 0., 1., .02), width(P+"edgeWidth", 1.65),
         alpha(P+"edgeOpacity", .82), color("颜色", P+"edgeColor", "text.tertiary")),
        ("自环", flag("中心自环", "@loops", hint="给三个中心节点添加自环。折叠某组时同时隐藏该组内部的连线。"),
         number("半径", P+"loopRadius", .22, .06, .58, .02, when=(("@loops", True),))),
        ("分组", choice("折叠", P+"collapsedGroups", ("全部展开", None), ("第 1 组", [0]),
                      ("第 2 组", [1]), ("第 3 组", [2]), ("全部折叠", [0,1,2])),
         choice("聚焦节点", P+"focusId", ("无", None), ("0", 0), ("12", 12), ("24", 24)),
         flag("高亮相邻", P+"highlightAdjacent", True, hint="点击节点，观察它的相邻节点和边。")),
        ("节点配色", *(color(f"组 {i+1}", f"@group{i}", t)
                     for i,t in enumerate(("primary","success","warning")))),
    )


def radiation3D():
    db = (("@linear", False),)
    return form(
        ("增益", flag("线性幅度", "@linear", hint="用 mapping 切换线性幅度和分贝刻度。"),
         number("下限 dB", "@floor", -32., -58., -10., 1., when=db),
         number("上限 dB", "@ceiling", 0., -6., 6., 1., when=db)),
        ("参考", flag("显示峰值", P+"showPeak", True), flag("参考球", P+"referenceSphere", True),
         flag("方位截线", "@cut", True, hint="打开 azimuthCut，查看指定角度的截线。"),
         number("角度", "@angle", 90., 0., 355., 5., when=(("@cut", True),))),
        ("网格", flag("边线", P+"showEdges")),
        edges(), light(),
        ("色阶", flag("显示色标", "colorScale.show", True), alpha(P+"opacity")),
    )
