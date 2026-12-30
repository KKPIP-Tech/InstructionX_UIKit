# -*- coding: utf-8 -*-
"""图表各系列的数据形状、操作提示和可复制的完整 option。"""

from pprint import pformat

from ..pages import charts


_DATA = {
    "bar": ("柱状图", "比较同一类目下多组数值，或叠加后观察总量。",
            "每组 series.data 的顺序与类目轴一致。堆叠时为各系列指定相同的 stack 名称。切换为横向时对调类目轴和数值轴。"),
    "pictorialBar": ("象形柱图", "用一个图形或重复图案表示各城市降雨量。",
                     "为每个类目传入一个数值。用 symbol 选择标记外形，symbolSize 控制尺寸。切换重复堆叠查看同一数值的两种表达。"),
    "line": ("折线图", "比较多组数据随时间变化的趋势。",
             "每个系列的数据按月份排列。用 showSymbol 控制全部测点，markPoint 单独标注上海的首尾气温。用 lineStyle 设置线型和宽度。启用阶梯时由 step 决定转折位置，关闭阶梯后可单独控制 smooth。"),
    "scatter": ("散点图", "用位置和点径同时展示两个或三个维度。",
                "每个点为 [x, y] 或 [x, y, z]。开启第三维后，symbolSize 的两个值指定点径范围。关闭后只用一个固定点径。"),
    "effectScatter": ("涟漪散点", "用循环扩散的波纹突出旧金山湾六个统计区的示意点位。",
                      "每个点为 [x, y]。rippleEffect.period 按秒设置周期，scale 控制相对于点径的扩散倍数。"),
    "candlestick": ("K 线图", "用实体和上下影线表示一个时间段内的价格。",
                    "每个交易日依次传入 [开盘价, 收盘价, 最低价, 最高价]。类目轴上的日期数应与数据条数一致。实体宽为 0 时使用自动宽度。"),
    "boxplot": ("箱线图", "比较不同分组的分布和中位数。",
                "每组给出按升序排列的五项统计量 [最小值, 下四分位数, 中位数, 上四分位数, 最大值]，分组名称来自类目轴。"),
    "heatmap": ("热力图", "用颜色比较星期和时段交叉处的客流量。",
                "单元格为 [横轴索引, 纵轴索引, 数值]，两个索引均从 0 开始。visualMap.min 和 max 控制色带范围。"),
    "calendarHeatmap": ("日历热力图", "在日历上标记有数据的日期，空缺日期保留空白。",
                        "每条记录为 ['年-月-日', 数值]。将 coordinateSystem 设为 calendar。单元格尺寸是上限，wrap 允许按可用宽度换行。"),
    "parallel": ("平行坐标", "用多根数轴比较多组样本的不同维度。",
                 "parallelAxis 按顺序定义每一条轴。data 每行代表一个样本，行内各维数值和轴的顺序需一致。"),
    "themeRiver": ("主题河", "看多个话题的热度如何一起变化。",
                   "每行数据为 [时间, 数值, 话题名]。多个话题可共享同一时间。调整月份和话题数，观察各条色带的厚度。"),
    "pie": ("饼图", "展示各部门预算在总额中的份额。",
            "每项包含 name 和 value。radius 的两个值分别是内、外半径。非零内半径用于环形图，roseType 控制玫瑰图的映射方式。"),
    "radar": ("雷达图", "在一组共同的指标上比较多个对象。",
              "indicator 定义轴名和各轴上限。每个对象的 value 是与指标顺序一致的数值列表。切换形状后仍使用同一套指标。"),
    "gauge": ("仪表盘", "以刻度和指针表示一个指标在区间内的位置。",
              "指定 min、max 和 data 中的 value。用 progress 显示进度弧，axisLine 可以设置分段色带。"),
    "funnel": ("漏斗图", "比较连续环节的数量和转化。",
               "每一步提供名称和数值。sort 决定步骤的排序，gap 改变相邻区块的间隔。保留业务原顺序时请检查排序设置。"),
    "sunburst": ("旭日图", "从中心向外查看多层分类的份额。",
                 "父项使用 children 指向下一层，叶项使用 value 指定数值。沿同一扇区向外阅读其子分类。"),
    "treemap": ("矩形树图", "在有限面积里比较多级目录的占用量。",
                "用 children 组织目录，叶项给出 name 和 value。面积表示占用量。可开启面包屑查看层次路径。"),
    "tree": ("树图", "按层次展示组织结构。",
             "把根节点放进 data，使用 children 递归传入分支。切换 orient 比较水平和垂直排列，edge 决定连接方式。"),
    "sankey": ("桑基图", "用带宽展示多个来源到多个去向的流量。",
               "节点以 name 命名，links 中的 source 和 target 引用这些名称。value 表示流量，调整布局迭代次数可改变节点位置。"),
    "graph": ("关系图", "查看节点之间的多对多连接。",
              "节点以 name 标识，links 使用 source 和 target 指定端点。force 允许调整斥力，circular 则按圆周排列。"),
    "lines": ("航线图", "用旧金山湾的局部地理样本演示流向。连线为模拟数据。",
              "每条记录中的 coords 由起点和终点的坐标对组成。curveness 决定弯曲程度，开启移动亮点可观察方向。"),
    "grid": ("直角坐标系", "在同一对坐标轴上叠加柱、线、点。",
             "多个系列共享 xAxis 和 yAxis。各系列的 data 与横轴类目顺序一致，切换散点层可观察同一位置的不同度量。"),
    "polar": ("极坐标系", "用角度标示方向，用半径表示频率。",
              "每个点为 [方向, 频率]。在 angleAxis 提供方向名称，radiusAxis 配置径向范围。折线系列使用 coordinateSystem='polar'。"),
    "singleAxis": ("单轴坐标系", "通过一条数轴查看样本的位置和密度。",
                   "每个散点只提供一个数值。series 的 coordinateSystem 使用 singleAxis。改变点径或样本数可比较重叠情况。"),
    "calendar": ("日历坐标系", "把日期映射到周和星期组成的网格。",
                 "calendar.year 决定年份，series.data 的每项包含日期字符串和数值。切换年份时应同时更换数据。"),
    "map": ("地图", "使用宿主提供的示意多边形展示各区域的数值。",
            "geo.regions 把区域名映射到边界点列表，series.data 中的 name 必须与之对应。图中边界为旧金山湾局部统计区轮廓，仅供示意。"),
    "timeline": ("综合交互", "组合标注、缩放、刷选与时间轴。",
                 "拖动下方滑块改变窗口，点击时间轴切换年份。options 中每一帧都传完整的 series 列表，包含类型、名称、标注和数据。"),
}


def definitions():
    """目录、代码和参数表单共用相同的图名与配置。"""
    groups = (
        ("直角坐标与多维数据", charts._CARTESIAN_CARDS),
        ("层级与占比", charts._HIERARCHY_CARDS),
        ("关系与流向", charts._RELATION_CARDS),
        ("坐标系与地图", charts._COORD_CARDS),
        ("组合与交互", (("timeline 年度销售总览", charts._build_comprehensive, charts._COMP_SPECS, charts._COMP_KEYS),)),
    )
    for group, records in groups:
        for label, build, specs, hint in records:
            name = label.split()[0]
            if build is charts._build_heatmap_calendar:
                name = "calendarHeatmap"
            yield group, name, (label, build, specs, hint)


def entries():
    for group, name, (_, _, specs, _) in definitions():
        title, summary, detail = _DATA[name]
        controls = " · ".join(spec[2] for spec in specs)
        yield group, name, title, summary, "ChartWidget.set_option(option)", (
            detail + "\n\n可调参数  " + controls)


def source(card, *, runnable=False):
    """展示与图表一致的完整数据，日期、坐标和嵌套配置均保留其 Python 类型。"""
    opts = card._build(dict(card.opts))
    config = pformat(opts, width=76, compact=True, sort_dicts=False)
    prefix = "from InstructionX_UIKit.charts import ChartWidget\n"
    if runnable:
        prefix = ("from PySide6.QtWidgets import QApplication\n"
                  "from InstructionX_UIKit.theme import ThemeManager\n" + prefix
                  + "\napp = QApplication([])\nThemeManager.instance().apply(app)\n")
    result = prefix + "\nchart = ChartWidget()\n"
    result += f"option = {config}\nchart.set_option(option)"
    if runnable:
        result += "\nchart.resize(820, 480)\nchart.show()\napp.exec()"
    return result
