# -*- coding: utf-8 -*-
"""按读图目的整理目录。编号、英文标识、输入配置仍由图鉴维护。"""

from dataclasses import dataclass
from functools import lru_cache

from .catalog import ENTRIES, resolve


@dataclass(frozen=True)
class Topic:
    key: str
    title: str
    description: str
    numbers: tuple[int, ...]

    @property
    def entries(self):
        return tuple(resolve(n) for n in self.numbers)


TOPICS = (
    Topic("trend", "趋势与对比", "比较多组数据，查看变化趋势和波动区间。",
          (62, 63, 38, 94, 39, 64, 54, 83, 86, 73, 70, 71)),
    Topic("part", "占比与目标", "查看构成、转化、累计贡献与目标完成度。",
          (72, 75, 84, 41, 85, 47, 87, 74, 57)),
    Topic("stats", "分布与关联", "观察样本分布、误差范围、相关性和异常点。",
          (65, 40, 68, 43, 69, 42, 48, 55, 50, 103, 101, 89, 90, 102, 66, 56)),
    Topic("hierarchy", "层级与流向", "探索分层结构、节点关系和地区间的流动。",
          (77, 76, 78, 53, 61, 79, 80, 52, 81, 82)),
    Topic("time", "监控与排程", "查看事件发生时间、状态变化、调用耗时和任务依赖。",
          (45, 59, 49, 60, 88)),
    Topic("finance", "金融行情", "对照开收盘价、成交量与市场深度。",
          (67, 104, 92, 91, 46, 51, 58)),
    Topic("signal", "信号与工程", "分析时域与频域响应、系统稳定性、材料组成和方向分布。",
          (44, 100, 97, 98, 96, 99, 95, 93)),
    Topic("field", "二维场", "显示连续场、网格、向量或粒子轨迹，沿剖线读取原始量。",
          (25, 26, 27, 29, 30, 35, 28, 31, 32, 33, 34, 36, 37)),
    Topic("space", "三维几何", "查看空间点线、曲面、地形、频谱和关系网络。",
          (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 23)),
    Topic("volume", "三维场与体数据", "查看流场、体素、切片、等值面和有限元结果。",
          (13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24)),
    Topic("axes", "坐标与标注", "选择坐标系，附加标线、标记、区域与图形。",
          (105, 106, 107, 108, 109, 110, 111, 112)),
    Topic("tools", "交互与配套", "设置缩放、刷选、颜色映射、时间轴和图表附件。",
          (113, 114, 115, 116, 117, 118, 119, 120)),
)
BY_TOPIC = {topic.key: topic for topic in TOPICS}
OWNER = {entry.key:topic for topic in TOPICS for entry in topic.entries}

# 首屏让常用图、区间、场和空间图都可直接发现。分类内部保留自然阅读顺序。
_FEATURED = (62, 38, 1, 25, 63, 72, 43, 59, 67, 79, 44, 114)
ORDER = tuple(resolve(n) for n in _FEATURED) + tuple(
    entry for topic in TOPICS for entry in topic.entries if entry.number not in _FEATURED)

_ALIASES = {
    "surface3D": "三维曲面 3D surface", "scatter3D": "三维点云 3D scatter", "line3D": "空间曲线",
    "slice3D": "体切片", "isosurface3D": "等值曲面", "volume3D": "体渲染 光线投射",
    "voxel3D": "体素网格", "deformation3D": "有限元 FEA", "fieldSlice": "切线 截面",
    "scalarField": "标量场 云图", "vectorField": "矢量 向量场 箭头", "particleTrace": "粒子轨迹",
    "contour": "等高线", "filledContour": "等高线 填色 等值面", "windBarb": "风向 风速",
    "rangeArea": "误差带 置信区间 上下限", "rangeBar": "范围柱 浮动柱", "errorBar": "误差线",
    "histogram": "分箱 频数分布", "spectrogram": "频谱 频谱图 FFT 声谱", "gantt": "项目 进度",
    "flame": "性能 调用栈", "statusTimeline": "状态时序 泳道", "eventRaster": "事件时间线",
    "hexbin": "蜂窝 六边形分箱", "upset": "交集", "marimekko": "马赛克",
    "line": "曲线 趋势 时序 阶梯线", "bar": "条形图 堆叠柱 横向柱", "pie": "圆环 扇形 donut",
    "treemap": "树状矩形", "candlestick": "蜡烛 股票 k线 k-line", "priceVolume": "蜡烛 成交量 k线",
    "boxplot": "箱须图 箱型图", "sankey": "流量图", "graph": "网络拓扑", "lines": "航线图",
    "parallel": "多维", "correlation": "相关系数", "stem": "采样 脉冲", "smith": "阻抗",
    "dataZoom": "放大 平移 局部 滑块", "brush": "框选 多选", "tooltip": "指示器 悬停 读数",
    "legend": "显隐", "toolbox": "保存 导出 PNG", "timeline": "播放 回放",
}


def _normalize(value):
    return "".join(ch for ch in value.casefold() if ch.isalnum())


def aliases(entry):
    return _ALIASES.get(entry.key, "").split()


@lru_cache(maxsize=len(ENTRIES))
def _tokens(entry):
    names = tuple(map(_normalize,(entry.key, entry.title, *aliases(entry))))
    fields = tuple(map(_normalize, (entry.group, OWNER[entry.key].title, entry.shape, entry.styles,
                                    "3D 三维" if entry.spatial else "2D 二维")))
    return names, fields


@lru_cache(maxsize=len(ENTRIES))
def _features(entry):
    """只缓存检索词。搜索时不实例化其它图表、示例数据和控件。"""
    from .features.registry import options
    from .features.fields import paths
    result = []
    for key, (group, field) in options(entry).items():
        terms = (group, field.title, field.hint, *paths(field), *(name for name, _ in field.choices))
        result.append((key, tuple(_normalize(v) for v in terms)))
    return tuple(result)


def matching_field(entry, query):
    """用户搜的是配置名时，在图下同步显示对应分组。"""
    terms = tuple(word for word in map(_normalize, query.split()) if word and not word.isdecimal())
    if not terms:
        return None
    names, _ = _tokens(entry)
    terms = tuple(w for w in terms if all(w not in name for name in names))
    if not terms:
        return None
    def score(values):
        return sum(2 if word in values else int(any(word in v for v in values)) for word in terms)
    best, path = max(((score(values), key) for key, values in _features(entry)), key=lambda pair: pair[0])
    return path if best else None


def search(query="", topic=""):
    """支持分类内多关键词匹配。英文大小写、标点和编号前导零不影响定位。"""
    entries = BY_TOPIC[topic].entries if topic else ORDER
    parts = tuple(part for part in map(_normalize,query.split()) if part)
    if not parts:
        return entries
    found = []
    for entry in entries:
        names, fields = _tokens(entry)
        score = 0
        for token in parts:
            if token.isdecimal() and token.lstrip('0')==str(entry.number):
                continue
            if token.isdecimal():
                break
            if token in names:
                continue
            if any(token in name for name in names):
                score += 1
            elif any(token in field for field in fields):
                score += 2
            elif any(token in value for _, fields in _features(entry) for value in fields):
                score += 3
            else:
                break
        else:
            found.append((score,entry))
    return tuple(e for _,e in sorted(found,key=lambda pair:pair[0]))
