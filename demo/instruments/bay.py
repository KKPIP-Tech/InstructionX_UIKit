# -*- coding: utf-8 -*-
"""旧金山湾离线示意数据。仅供手册演示，来源和裁剪说明见 THIRD-PARTY.md。"""

from functools import lru_cache
from json import loads
from pathlib import Path
from types import MappingProxyType


@lru_cache(maxsize=1)
def bay_regions():
    """只读取 Demo 附带的局部统计区外轮廓，按纬经度排列。"""
    source = Path(__file__).resolve().parents[1] / "assets" / "sf_bay.json"
    data = loads(source.read_text(encoding="utf-8"))
    return MappingProxyType({name: tuple(tuple(map(tuple, ring)) for ring in rings) for name, rings in data.items()})


def chart_regions():
    """将东湾和半岛的部分样本按逻辑坐标绘制，北向上。"""
    names = ("Oakland", "Hayward", "Fremont", "Alameda", "Berkeley", "San Mateo", "South San Francisco")
    labels = ("奥克兰", "海沃德", "弗里蒙特", "阿拉米达", "伯克利", "圣马特奥", "南旧金山")
    return {label: [(round((lon+123)*.79,5), round(38-lat,5))
                    for lat, lon in bay_regions()[name][0]] for name,label in zip(names,labels)}


def route_nodes():
    """用各区域样本点的平均位置构造流向图端点。仅演示连线。"""
    return {name: (round(sum(x[1] for x in rings[0])/len(rings[0]),5),
                   round(sum(x[0] for x in rings[0])/len(rings[0]),5))
            for name,rings in bay_regions().items() if name in
            ("Oakland","Hayward","San Mateo","San Rafael","Berkeley","Half Moon Bay","Novato","Fremont")}
