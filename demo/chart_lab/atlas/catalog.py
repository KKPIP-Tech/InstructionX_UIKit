# -*- coding: utf-8 -*-
"""独立图鉴与代码面板共用的有序目录。查找时不导入三维视口或创建任何图。"""

from dataclasses import dataclass
from importlib import import_module


@dataclass(frozen=True, slots=True)
class Entry:
    number: int
    group: str
    module: str
    key: str
    title: str
    shape: str
    styles: str

    @property
    def label(self):
        return f"{self.number:03d}   {self.title}"

    @property
    def source(self):
        return getattr(import_module("."+self.module, __package__),self.key)

    @property
    def spatial(self):
        return self.module in ("space","volume")

    @property
    def mode(self):
        if self.key == "fieldSlice":
            return "section"
        if self.key in ("bode","priceVolume"):
            return "linked"
        return "3d" if self.spatial else "2d"

    def matches(self, parts):
        text = " ".join((self.label,self.key,self.group,self.shape,self.styles)).casefold()
        return all(term in text for term in parts)


_SECTIONS = (
    (12,"三维视图","space"),
    (24,"三维视图","volume"),
    (37,"二维场图","fields"),
    (54,"二维扩展","analysis"),
    (61,"专题图表","special"),
    (82,"基础系列","classic"),
    (94,"组合模板","combos"),
    (104,"组合模板","engineering"),
    (120,"坐标与组件","accessories"),
)


def _entries(rows):
    for i,row in enumerate(rows,1):
        _,group,module = next(s for s in _SECTIONS if i<=s[0])
        yield Entry(i,group,module,*row)


ENTRIES = tuple(_entries((
    ("surface3D", "三维曲面图", "x、y 与 values[行, 列]", "interval、lineStyle、colorScale"),
    ("scatter3D", "三维散点图", "ids 与 vertices[N, 3]", "symbolSize、brush3D、grid3D.bounds"),
    ("line3D", "三维轨迹图", "[时间, x, y, z]", "timeCursor、maxTimeGap、symbolInterval"),
    ("bar3D", "三维柱状图", "[x, y, 起点, 终点]", "barWidth、zeroPlane"),
    ("bubble3D", "三维气泡图", "[id, x, y, z, 权重]", "sizeRange、minSize、maxSize、brush3D"),
    ("mesh3D", "非规则三角曲面", "vertices、faces 与顶点值", "showEdges、lineStyle"),
    ("wireframe3D", "三维线框图", "x、y 与高度矩阵", "interval、hiddenLine"),
    ("parametric3D", "参数曲面图", "参数曲面 P[v, u, 3]", "interval、showEdges"),
    ("contour3D", "三维等值线", "高度矩阵与等值级", "baseline、projectBase、contourStyle"),
    ("terrain3D", "地形高程图", "水平坐标与高程矩阵", "exaggeration、levels、baseline"),
    ("waterfall3D", "三维瀑布频谱", "时间、频率与幅值矩阵", "spacing、showPeaks"),
    ("ribbon3D", "三维带状图", "左右边界各为 [N, 3]", "colorScale、grid3D.scale"),
    ("vectorField3D", "三维矢量场", "位置 P 与矢量 U 各为 [N, 3]", "length、equalLength、anchor"),
    ("streamline3D", "三维流线图", "路径顶点、分段偏移与速度", "showSeed、arrowInterval、width"),
    ("streamtube3D", "三维流管图", "折线、分段偏移与半径", "sides、caps"),
    ("slice3D", "正交切片图", "values[z, y, x]、原点与间距", "cursor、crosshair、crosshairStyle"),
    ("isosurface3D", "三维等值面", "体数据、阈值与第二属性", "threshold、inside、colorScale"),
    ("volume3D", "体绘制", "体数据与颜色、透明度映射", "step、transfer"),
    ("voxel3D", "体素图", "稀疏 [i, j, k, 值] 与间距", "excludeBoxes、showEdges"),
    ("deformation3D", "有限元变形图", "节点、单元、位移与节点值", "factor、showOriginal、showEdges"),
    ("tensor3D", "三维张量椭球", "位置与六个对称张量分量", "axisWidth、detail"),
    ("uncertainty3D", "不确定性椭球", "均值、协方差与观测点", "factor、pointSize、opacity"),
    ("network3D", "三维关系网络", "带标识的节点与有向边", "bundle、edgeWidth、edgeOpacity"),
    ("radiation3D", "三维方向图", "方位、仰角与增益矩阵", "mapping、azimuthCut、referenceSphere"),
    ("scalarField", "连续标量场", "x、y、数值矩阵与掩码", "interpolation、colorScale"),
    ("contour", "二维等值线", "标量网格与等值级", "majorEvery、majorLineStyle、label"),
    ("filledContour", "填色等值区", "标量网格与分级阈值", "levels、colorScale"),
    ("meshField", "非结构网格场", "节点 P、三角形 F 与节点值", "showEdges、lineStyle"),
    ("vectorField", "二维矢量场", "规则网格与 values[行, 列, 2]", "density、length、colorScale"),
    ("streamline", "二维流线图", "带标识的种子与积分点列", "arrowInterval、lineStyle"),
    ("lic", "线积分卷积图", "规则矢量网格与噪声种子", "lic.radius、lic.contrast、density"),
    ("tensorField", "二维张量场", "[x, y, Txx, Txy, Tyy]", "size、unit"),
    ("windBarb", "风羽图", "[x, y, 东向量, 北向量]", "length、width"),
    ("particleTrace", "粒子迹线图", "[粒子标识, 时间, x, y]", "lifetime、tailLength、headSize"),
    ("fieldSlice", "场剖面联动", "标量网格与剖线端点", "step、line_style、color_scale"),
    ("slopeField", "微分方程方向场", "[x, y, 斜率]、初值与解曲线", "length、density、lineStyle"),
    ("fieldOverlay", "标量与矢量叠加", "同域标量、矢量与等值级", "colorScale、levels、density"),
    ("rangeArea", "区间带", "[x, 下界, 上界] 与 [x, 测量值]", "areaStyle、lineStyle"),
    ("rangeBar", "区间柱", "[类目, 起点, 终点]", "itemStyle、groupGap"),
    ("histogram", "直方图", "[箱左界, 箱右界, 频数]", "binMode、itemStyle"),
    ("waterfall", "瀑布图", "起始值、增量与合计标识", "itemStyle、label"),
    ("errorBar", "误差棒", "[x, 中心, 下界, 上界]", "capWidth、symbolSize"),
    ("violin", "小提琴图", "分组名称、密度点列与分位数", "maxWidth、areaStyle"),
    ("spectrogram", "时频谱图", "时间、频率与时频矩阵", "colorScale、frequencyUnit"),
    ("statusTimeline", "状态时间图", "[行, 开始, 结束, 状态]", "hatchedStates、rowHeight、merge"),
    ("volumeProfile", "价格成交量分布", "[价格下界, 价格上界, 买量, 卖量]", "gap、peakColor、buyColor、sellColor"),
    ("bullet", "子弹图", "当前值、目标值与参考区间", "rangeRatio、barRatio、targetStyle"),
    ("hexbin", "六边形密度图", "[x, y] 或 [x, y, 权重]", "radius、colorScale"),
    ("eventRaster", "事件栅格图", "[通道, 时间, 事件标识]", "rowHeight、lineWidth"),
    ("ridgeline", "山脊图", "分组名称与密度点列", "overlap、areaStyle"),
    ("footprint", "价量足迹图", "[时间, 价位, 买量, 卖量]", "imbalance、timeStep、priceStep"),
    ("chord", "弦图", "节点与带权重的连接", "gap、ringWidth"),
    ("icicle", "冰柱图", "带名称和权重的嵌套子项", "orient、levelHeight、drillDown"),
    ("horizon", "分带趋势图", "[时间, 信号]", "baseline、bandWidth、bands"),
    ("beeswarm", "蜂群图", "带标识的分组测量值", "symbolSize、groupWidth"),
    ("upset", "集合交集图", "互斥集合列表与计数", "sort、sets"),
    ("marimekko", "变宽堆叠图", "[地区, 版本, 数量]", "gap、colors、minLabelWidth"),
    ("renko", "砖形图", "[交易日, 收盘价]", "brickSize、reversal、includePartial"),
    ("gantt", "甘特图", "任务标识、起止、进度与依赖", "rowHeight、dependencyWidth、milestoneSize"),
    ("flame", "火焰图", "[函数路径, 采样数]", "sort、orient、drillDown、levelHeight"),
    ("dendrogram", "聚类树", "[左子树, 右子树, 距离]", "threshold、lineWidth、labels"),
    ("line", "折线图", "[x, y] 实测与计划", "lineStyle、showSymbol、markPoint、smooth、step"),
    ("bar", "柱状图", "类目与多列数值", "barWidth、stack、itemStyle.radius"),
    ("pictorialBar", "象形柱图", "各区用量和容量", "capacity · symbol、symbolUnit、symbolMargin、emptyColor"),
    ("scatter", "散点图", "[x, y, 点径]", "symbol、symbolSize"),
    ("effectScatter", "涟漪散点图", "测点位置、标识和涟漪相位", "rippleEffect、symbolSize、colorScale"),
    ("candlestick", "K 线图", "[开盘, 收盘, 最低, 最高]", "hollow、upperWickWidth、lowerWickWidth"),
    ("boxplot", "箱线图", "五数概括、样本量和异常点", "barWidth、medianLineStyle、outlierStyle"),
    ("heatmap", "热力图", "[列, 行, 值]，缺报使用 None", "gap、colorScale、label"),
    ("parallel", "平行坐标图", "维度配置与多列测量值", "parallelAxis、axisOrder、axisFilters"),
    ("themeRiver", "主题河流图", "[周期, 数量, 主题]", "seriesOrder、smooth、gap、categoryColors"),
    ("pie", "环形图（饼图）", "扇区名称和数值", "sectors · radius、padAngle、totalLabel、minPercent"),
    ("radar", "雷达图", "维度上限与各组向量", "compare · indicator.reference、shape、symbol、areaStyle"),
    ("gauge", "仪表盘", "名称、测量值及上下限", "thresholds · axisLine、pointer、target、peak"),
    ("funnel", "漏斗图", "按步骤排列的名称和数量", "conversion · denominator、gap、label.position"),
    ("sunburst", "旭日图", "带权重的多层树", "branches · innerRadius、minAngle、ringWidth"),
    ("treemap", "矩形树图", "目录树与叶节点数值", "branches · gap、minLabelArea、breadcrumb"),
    ("tree", "树图", "根节点与递归子节点", "branches · orient、edge、collapsedPaths"),
    ("sankey", "桑基图", "节点与带流量的连接", "network · nodeWidth、nodeGap、curveness、lineStyle"),
    ("graph", "关系图", "节点和连接的完整快照", "network · layout、force、draggable、fixedPositions"),
    ("lines", "路径线图", "站点、路线坐标和亮点相位", "lineStyle、symbol、trailEffect.clock"),
    ("map", "分区地图", "分区轮廓与按名称匹配的数值", "geo.regions、colorScale、itemStyle"),
    ("sparkline", "迷你趋势图", "各服务的时间序列", "limits、endpoint、color"),
    ("percentBar", "百分比堆叠图", "各渠道在每个地区的原值", "order、label_min"),
    ("pareto", "帕累托图", "类别与缺陷数量", "target、dual_axis、line_style"),
    ("population", "人口塔", "[年龄层, 第一组人数, 第二组人数]", "gap、width"),
    ("progressRing", "多重目标环", "名称、实绩与目标", "width、gap、start_angle、target_scale"),
    ("controlChart", "控制图", "测量序列、中心线和上下限", "line_style、symbol_size"),
    ("qqPlot", "Q–Q 分位数图", "[理论分位数, 样本分位数]", "reference、tails、tail_symbol"),
    ("correlation", "相关矩阵", "变量名与 [列, 行, 相关系数]", "precision、colors"),
    ("depthBook", "订单簿深度图", "买卖两侧的 [价位, 该档数量]", "opacity、spread、colors"),
    ("ohlcBar", "OHLC 短划线图", "各交易日的开收低高价", "tick_length、wick_width"),
    ("windRose", "风玫瑰图", "方位与各风速档频率", "gap、maximum、colors"),
    ("filledArea", "填充面积图", "类目与各月蓄水量", "baseline、area_style、line_style"),
    ("ternary", "三元相图", "[组分甲, 组分乙, 组分丙]", "vertices、divisions、highlight"),
    ("smith", "史密斯圆图", "[频率, 电阻, 电抗]", "reference、highlight、frequency_unit"),
    ("bode", "波特图", "[频率, 幅值, 相位]", "unwrap、cutoff、limits"),
    ("nyquist", "奈奎斯特曲线", "[频率, 实部, 虚部]", "critical、conjugate、arrow_interval"),
    ("phasePortrait", "相平面轨迹", "[时间, 位移, 速度]", "tail、until、origin"),
    ("stem", "离散信号图", "[序号, 测量值]", "symbol、width、baseline"),
    ("ecdf", "经验累积分布图", "一维时延样本", "guides、resolution、lineStyle、areaStyle"),
    ("blandAltman", "均差图", "成对的读数与一致性界限", "labels、outlier_symbol"),
    ("raincloud", "雨云图", "分组样本、密度与五数概括", "jitter、max_width、box_width"),
    ("priceVolume", "量价联动图", "日期、开收低高价、成交量", "hollow、body_width、ratio"),
    ("grid", "直角坐标系", "类目、交付数与计划数", "grid.left、grid.right、grid.top"),
    ("polar", "极坐标系", "[方向, 频率]", "polar.shape、radiusAxis"),
    ("singleAxis", "单轴坐标系", "两组成绩序列", "singleAxis、symbolSize"),
    ("calendar", "日历坐标系", "[自然日, 提交数]", "calendar.range、cellSize、wrap"),
    ("markArea", "区间标注", "折线与两个区间端点", "markArea.data"),
    ("markPoint", "极值标注", "时序值与极值类型", "markPoint.data"),
    ("markLine", "参考线", "产量与目标值", "markLine.data、barWidth、label.show"),
    ("graphic", "图形叠加", "任务计数与装饰图元", "graphic.shape、graphic.style"),
    ("dataZoom", "数据缩放", "时刻与用电功率", "dataZoom.start、dataZoom.end、mode"),
    ("brush", "矩形刷选", "[语文, 数学]", "brush.outOfBrush.opacity"),
    ("visualMap", "数值颜色映射", "[时段, 星期, 客流量]", "visualMap.min、max、orient"),
    ("timeline", "时间轴", "季度与每季完整系列", "timeline.playInterval、autoPlay"),
    ("toolbox", "工具栏", "交易日与收盘价", "toolbox.feature"),
    ("title", "标题与副标题", "车间名称与产量", "title.text、subtext、left"),
    ("legend", "图例", "月份与各团队工时", "legend.show、legend.overflow、series.stack"),
    ("tooltip", "悬浮提示框", "月份与两区订单量", "tooltip.trigger、series.smooth"),
)))
GROUPS = tuple(dict.fromkeys(e.group for e in ENTRIES))
BY_KEY = {e.key:e for e in ENTRIES}


def find(query="", group=""):
    parts = query.casefold().split()
    return [e for e in ENTRIES if (not group or e.group==group) and e.matches(parts)]


def resolve(value):
    if isinstance(value,Entry):
        return value
    key = str(value).strip()
    if key.isdecimal() and 1<=int(key)<=len(ENTRIES):
        return ENTRIES[int(key)-1]
    return BY_KEY[key]
