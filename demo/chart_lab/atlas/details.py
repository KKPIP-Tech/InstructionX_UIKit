# -*- coding: utf-8 -*-
"""图鉴的按需联动。只在点选时创建第二张图，共用主图的播放时钟。"""

import numpy as np

from .analysis import _one
from .combos import _signals


def _matrix(chart, number, cell):
    names, values = _signals(number)
    i, j = cell
    data = np.column_stack((values[i], values[j]))
    cells = chart.option()["series"][0]["data"]
    missing = cells[j * len(names) + i][2] is None
    if missing:
        data = data[:0]
    axis = dict(type="value", min=-2, max=2)
    title = f"{names[i]} × {names[j]}" + (" · 无配对样本" if missing else "")
    return title, _one(
        "scatter", "同窗样本", data, x=dict(axis, name=names[i]), y=dict(axis, name=names[j]),
        symbolSize=5, itemStyle=dict(opacity=.68))


def _section(chart, number, location):
    # 只读当前已提交的网格。局部修订后，未修改的列仍保留上一帧的值。
    field = chart.option()["series"][0]["data"]
    i = int(np.argmin(np.abs(field["y"]-location)))
    points = np.column_stack((field["x"], field["values"][i]))
    return f"剖面  Y = {field['y'][i]:.3g}", _one(
        "line", "原始响应", points, x=dict(type="value", name="X", min=-1.4, max=1.4),
        y=dict(type="value", min=-.4, max=1.2), showSymbol=False)


def _spectrum(chart, number, index):
    series = chart.option()["series"][0]
    row = series["data"][index]
    points = np.column_stack((series["frequency"], row[1:]))
    return f"频谱  {row[0]:.2f} s", _one(
        "line", "幅值", points, x=dict(type="value", name="Hz", min=0, max=120),
        y=dict(type="value", min=-.1, max=1.2), showSymbol=False)


def _overhead(chart, number, index):
    series = chart.option()["series"][0]
    rows = series["data"]
    cells = [[int(x), int(y), float(z)] for x, y, _, z in rows]
    return "俯视 · 柱顶高度", _one(
        "heatmap", "柱顶", cells, x=map(str, range(8)), y=map(str, range(6)),
        gap=2., colorScale=dict(series["colorScale"], show=False))


def _hours(chart, number, hour):
    config = chart.option()
    series = config["series"][0]
    counts = [value for x, y, value in series["data"] if x == hour]
    return config["xAxis"]["data"][hour]+" 时 · 客流", _one(
        "bar", "客流量", counts, x=config["yAxis"]["data"], y=dict(type="value", min=0, max=160),
        unit="人", valueFormat=dict(missingText="未上报"))


def _comparison(chart, view, build, number, selected, *, reset=False):
    """选中另一个位置时切换标题和坐标，播放期间只更新系列数据。"""
    title, option = build(chart, number, selected)
    if not reset:
        return view.set_stream_data(option["series"][0]["data"])
    option.update(title=dict(text=title, left="center"), grid=dict(left=48, right=26, top=10, bottom=38),
                  keyboardNavigation=True, accessibleName=title)
    view.set_option(option)
    return True


DETAILS = {
    "correlation": ("变量散点", _matrix, (0, 1)),
    "surface3D": ("横向剖面", _section, 0.),
    "bar3D": ("俯视热图", _overhead, None),
    "waterfall3D": ("单条频谱", _spectrum, -1),
    "heatmap": ("同期对比", _hours, 7),
}


def location(key, hit):
    if key == "correlation":
        return tuple(map(int, hit["cell"]))
    if key == "surface3D":
        return float(hit["world"][1])
    if key == "waterfall3D":
        return int(hit["dataIndex"])
    if key == "heatmap":
        return int(hit["x"])
    return None
