# -*- coding: utf-8 -*-
"""图鉴预览与复制脚本共用的逐图选项。只列当前渲染器实际支持的选项。"""

from copy import deepcopy


def _line(*, points=False, ends=False, smooth=False, step=None, label=False):
    """快捷样式按列更新。清空上一种标记和连接方式，保留数据及其它自定义样式。"""
    marks = [{"dataIndex": 0, "name": "起点"}, {"dataIndex": 96, "name": "终点"}] if ends else []
    return dict(showSymbol=points, symbol="circle", symbolSize=7 if points else 6,
                markPoint=dict(data=marks), endLabel=dict(show=label), smooth=smooth, step=step)


VARIANTS = {
    "line": (("折线", _line()), ("标出测点", _line(points=True)),
             ("首尾标记", _line(ends=True)), ("平滑曲线", _line(smooth=True)),
             ("中阶梯", _line(step="middle")), ("标出末值", _line(label=True))),
    "bar": (("平直端部",{"itemStyle":{"radius":0}}),("圆角端部",{"itemStyle":{"radius":8}})),
    "pictorialBar": (("方格",{"symbol":"rect"}),("圆形",{"symbol":"circle"}),("菱形",{"symbol":"diamond"})),
    "scatter": (("菱形",{"symbol":"diamond"}),("三角形",{"symbol":"triangle"}),("矩形",{"symbol":"rect"})),
    "effectScatter": (("动态涟漪",{"rippleEffect":{"static":False}}),
                      ("静态告警",{"rippleEffect":{"static":True}})),
    "candlestick": (("上涨空心",{"hollow":"up"}),("实体",{"hollow":False}),("全部空心",{"hollow":"both"}),
                    ("下跌空心",{"hollow":"down"})),
    "boxplot": (("菱形异常点",{"outlierStyle":{"symbol":"diamond"}}),
                ("圆形异常点",{"outlierStyle":{"symbol":"circle"}})),
    "heatmap": (("显示数值",{"label":{"show":True}}),("仅看色块",{"label":{"show":False}})),
    "parallel": (("正序",{"axisOrder":[0,1,2,3,4]}),("逆序",{"axisOrder":[4,3,2,1,0]})),
    "themeRiver": (("平滑边界",{"smooth":.7}),("线性边界",{"smooth":0.})),
    "pie": (("侧边图例",{"label":{"position":"side"}}),("外部引线",{"label":{"position":"outside"}}),
            ("环内占比",{"label":{"position":"inside"}})),
    "radar": (("多边网格",{"shape":"polygon"}),("圆形网格",{"shape":"circle"})),
    "gauge": (("阈值弧",{"progress":{"show":False}}),("叠加进度",{"progress":{"show":True}})),
    "funnel": (("相邻转化",{"denominator":"previous"}),("全程转化",{"denominator":"first"})),
    "sunburst": (("紧凑环",{"innerRadius":"32%"}),("宽圆心",{"innerRadius":"48%"})),
    "treemap": (("紧密排列",{"gap":4}),("宽间隔",{"gap":12})),
    "tree": (("横向曲线",{"orient":"LR","edge":"curve"}),("横向直角",{"orient":"LR","edge":"orthogonal"}),
             ("纵向曲线",{"orient":"TB","edge":"curve"}),("纵向直角",{"orient":"TB","edge":"orthogonal"})),
    "sankey": (("弧形流带",{"curveness":.45}),("直线流带",{"curveness":0.})),
    "graph": (("环形布局",{"layout":"circular"}),("力导布局",{"layout":"force"})),
    "lines": (("弧形连线",{"lineStyle":{"curveness":.27}}),("直线连接",{"lineStyle":{"curveness":0.}})),
    "map": (("区域描边",{"itemStyle":{"borderWidth":2.}}),("加粗描边",{"itemStyle":{"borderWidth":5.}})),
}


def variant(key,index):
    """将单个预览选项转为目标系列下标和样式补丁，复用同一数据源和播放序号。"""
    if not isinstance(index,int) or not 0<=index<len(VARIANTS.get(key,())):
        raise ValueError("不适用于当前示例的预览选项")
    target = 1 if key in ("scatter","line","bar") else 0
    return target,deepcopy(VARIANTS[key][index][1])


def feature_values(key, index, fields):
    """把快捷样式翻译成图下表单值，避免再调一个选项时恢复旧值。"""
    target, patch = variant(key, index)
    if key == "line":
        marks = 0
        if patch["showSymbol"]:
            marks = 2
        elif patch["markPoint"]["data"]:
            marks = 1
        elif patch["endLabel"]["show"]:
            marks = 4
        return {"$points": marks, "series.1.symbolSize": float(patch["symbolSize"]), "series.1.symbol": 0,
                "$series.1.curve": 1 if patch["smooth"] else 3 if patch["step"] else 0,
                "series.1.smooth": fields["series.1.smooth"].initial()}
    if key == "graph":
        return {"@layout": index}

    def flatten(prefix, values):
        for name, value in values.items():
            path = prefix+name
            if isinstance(value, dict):
                yield from flatten(path+".", value)
            else:
                yield path, value

    result = {}
    for path, value in flatten(f"series.{target}.", patch):
        if path not in fields:
            path = path.replace(f".{target}.", ".*.", 1)
        field = fields[path]
        if field.choices:
            value = next(i for i, (_, item) in enumerate(field.choices) if item == value)
        result[path] = value
    return result
