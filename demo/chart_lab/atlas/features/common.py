# -*- coding: utf-8 -*-
"""复用已验证的色板、读数格式、图例与矩形刷选。仅在适用的图上提供。"""

from .fields import choice, flag, form, number, text

# 单色图与已指定整套颜色的示例不提供没有视觉差异的色板。
_SEMANTIC = frozenset("""
    particleTrace slopeField eventRaster ridgeline chord pie funnel sankey graph sparkline controlChart
""".split())
_DISTINCT = _SEMANTIC | frozenset("""
    tensorField fieldOverlay rangeArea rangeBar violin statusTimeline beeswarm marimekko renko dendrogram
    line bar scatter themeRiver radar sunburst treemap tree percentBar pareto population progressRing qqPlot
    depthBook windRose nyquist stem raincloud grid polar singleAxis graphic legend tooltip
""".split())
_SERIES = {
    "line": ("计划", "实测"), "bar": ("一季度", "二季度"), "scatter": ("模具 A", "模具 B"),
    "grid": ("交付", "计划"), "polar": ("夏季", "冬季"),
    "singleAxis": ("一班", "二班"), "tooltip": ("东区", "西区"),
}
_LEGENDS = {"rangeArea", "rangeBar", *_SERIES}
# 这些示例已有系列级精度，或读数是原始位置、名称或比例。
_OWN_FORMAT = frozenset("scatter3D candlestick boxplot lines progressRing tooltip statusTimeline".split())
_BRUSHES = frozenset("""
    scalarField meshField rangeArea rangeBar histogram violin spectrogram eventRaster beeswarm line
    bar effectScatter candlestick boxplot qqPlot raincloud hexbin
""".split())


def _interaction(key):
    """用各系列实际支持的样式比较悬停、选中和弱化。"""
    if key == "rangeArea":
        layers = {"series.0.": ("areaStyle.opacity", .5, .8),
                  "series.1.": ("lineStyle.width", 4., 6.)}
    elif key == "boxplot":
        layers = {"series.0.": ("medianLineStyle.width", 5., 7.)}
    elif key in {"bar", "rangeBar", "scatter", "effectScatter", "candlestick", "histogram", "heatmap", "map"}:
        layers = {"series.*.": ("itemStyle.borderWidth", 3., 5.)}
    elif key == "lines":
        layers = {"series.0.": ("lineStyle.width", 4., 6.)}
    else:
        return ()

    def toggle(title, state, n, hint):
        patch = {path+state+"."+spec[0]: spec[n] for path, spec in layers.items()}
        return choice(title, "$"+state, ("关闭", {}), ("开启", patch), hint=hint)

    hover = toggle("悬停强调", "emphasis", 1, "移入时突出整组数据，移出后恢复。")
    pick = toggle("点击选中", "select", 2, "单击选中系列，再次单击取消。选中优先于悬停。")
    if key in {"rangeArea", "rangeBar", "bar", "scatter"}:
        shade = ({"series.0.blur.areaStyle.opacity": .07, "series.1.blur.lineStyle.opacity": .2}
                 if key == "rangeArea" else {"series.*.blur.itemStyle.opacity": .15})
        return ("交互状态", hover, pick,
                choice("其余系列", "$blur", ("保持", {}), ("弱化", shade), hint="指向或选中一组数据，比较其他系列。"))
    return ("交互状态", hover, pick)


def common(entry):
    key = entry.key
    groups = []
    if key in _DISTINCT:
        modes = [("原色板", None), ("分类色", "distinct")]
        if key in _SEMANTIC:
            modes.append(("语义色", "semantic"))
        groups.append(("主题", choice("色板", "chartStyle.palette", *modes,
                                     hint="手动指定的系列颜色优先于主题色板。")))
    if key in _LEGENDS:
        groups.append(("图例", choice("排列", "legend.orient", ("横向", "horizontal"), ("纵向", "vertical"))))
    if key in _SERIES:
        groups.append(("系列显隐", *(flag(name, "!visible."+name, True, hint="与图例点击同步，关闭后仍可在这里重新显示。")
                                    for name in _SERIES[key])))
    if key in _BRUSHES or key == "scatter":
        if key == "scatter":
            groups.append(("刷选", choice("预选", "!brush", ("无", None), ("低温", ((45, 70), None)),
                                       ("高温", ((78, 105), None)), ("短周期", (None, (12, 22)))),
                           choice("遮罩", "brush.outOfBrush", ("无", None), ("弱", {"opacity": .65}),
                                  ("强", {"opacity": .16}))))
        else:
            groups.append(("刷选", choice("拖动", "brush", ("关闭", None), ("矩形刷选", {"show": True}),
                                       ("淡化框外", {"outOfBrush": {"opacity": .25}}),
                                       hint="在图内按下并拖动框选，单击清除。"),
                           number("框外透明度", "brush.outOfBrush.opacity", .25, 0., 1., .05, when=(("brush", 2),))))
    readout = []
    if key not in _OWN_FORMAT and entry.mode != "section":
        if key == "graphic":
            readout.append(number("小数位", "series.0.valueFormat.precision", 2, 0, 6))
        else:
            targets = (("0.", "上图精度"), ("1.", "下图精度")) if entry.mode == "linked" else (("", "小数位"),)
            for prefix, title in targets:
                readout.append(choice(title, prefix+"tooltip.valueFormat.precision", ("自动", None),
                                      *((f"{n} 位", n) for n in (0, 1, 2, 3, 4, 5, 6)),
                                      hint="选择小数位后只格式化数值。选自动可恢复该图的原始提示和附加信息。"))
        if key in {"heatmap", "map", "visualMap"}:
            hint = "点击 11 时列内有数据的格子，查看周一缺报。12 时的零值仍按数值显示。" if key != "map" else "悬停到缺报区域查看文字。"
            readout.append(text("缺测文字", "series.0.valueFormat.missingText", "未上报", 12, hint=hint))
    if key in {"rangeBar", "rangeArea", "boxplot", "candlestick"}:
        readout.append(choice("分隔符", "tooltip.valueFormat.separator",
                              ("自动", None), ("逗号", "，"), ("竖线", " | "), ("至", " 至 ")))
    if readout:
        groups.append(("悬停读数", *readout))
    if states := _interaction(key):
        groups.append(states)
    return form(*groups)
