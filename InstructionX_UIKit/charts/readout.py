# -*- coding: utf-8 -*-
"""值的展示与原始数据解耦。轴提示、键盘读数和表格复用同一格式。"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

import numpy as np

from .axes import GridCoord, format_value
from .styles import preset


def validate(spec, path):
    if not isinstance(spec, Mapping) or "valueFormat" not in spec:
        return
    fmt = spec["valueFormat"]
    if not isinstance(fmt, Mapping):
        raise ValueError(f"{path}.valueFormat 需要字段映射")
    for key, value in fmt.items():
        if key=="precision":
            valid = type(value) is int and 0 <= value <= 15
        elif key=="percent":
            valid = type(value) is bool
        elif key in ("unit", "missingText", "separator"):
            valid = isinstance(value, str)
        else:
            valid = False
        if not valid:
            raise ValueError(f"{path}.valueFormat.{key} 无效")


def enabled(chart, renderer):
    from .extensions import direct, native
    return (direct(renderer) or native(renderer.opt.get("type","line")) and
            (preset(chart._option) is not None or "valueFormat" in chart.tooltip.opt
             or "valueFormat" in renderer.opt))


def settings(chart, renderer, info):
    opt = renderer.opt
    config = dict(chart.tooltip.opt.get("valueFormat") or {})
    config.update(opt.get("valueFormat") or {})
    if "unit" not in config:
        unit = info.get("unit") or opt.get("unit")
        coord = chart.coord_for(opt)
        if unit is None and isinstance(coord, GridCoord):
            axis = coord.x_axis if coord._horizontal_bars else coord.y_axis
            unit = axis.opt.get("unit")
            # 监控预设允许单独的单位作为轴名，描述性标题不能自动拼在读数后。
            if (unit is None and not config.get("percent") and preset(chart._option) == "monitor"
                    and axis.name and axis.name != renderer.name and not any(c.isspace() for c in axis.name)):
                unit = axis.name
        if unit:
            config["unit"] = str(unit)
    return config


def render(value, config, interval=False):
    missing = config.get("missingText","—")
    percent = config.get("percent",False)
    digits = config.get("precision")
    unit = config.get("unit","")
    if percent:
        unit = "%" if not unit else unit

    def atom(v):
        if v is None or isinstance(v,Real) and not isfinite(v):
            return missing
        if not isinstance(v, Real) or isinstance(v,bool):
            return str(v)
        number = float(v)*100 if percent else v
        if digits is not None:
            # 明确指定精度时仍按约定舍入，避免舍入结果显示为负零。
            return f"{number:z.{digits}f}"
        if config.get("_source") and isinstance(number,(float,np.floating)):
            return f"{number:.12g}" if number else "0"
        text = format_value(number)
        if text in ("-0","0") and number:
            return f"{number:.6g}"
        return text

    if value is None or isinstance(value,Real) and not isfinite(value):
        return missing
    if isinstance(value, (list,tuple,np.ndarray)) and getattr(value,"ndim",1)==1:
        text = config.get("separator", "–" if interval else " / ").join(atom(x) for x in value)
    else:
        text = atom(value)
    if not unit or not text:
        return text
    return text + ("" if unit in ("%","‰","°") else " ") + unit


def value_text(chart, renderer, info):
    from .extensions import direct
    value = info.get("value")
    custom = getattr(renderer, "tooltip_value", None) if direct(renderer) else None
    if not enabled(chart,renderer):
        return format_value(value)
    fmt = settings(chart, renderer, info)
    if callable(custom) and not ("valueFormat" in chart.tooltip.opt or "valueFormat" in renderer.opt):
        return custom(info)
    if info.get("missing") or info.get("valid") is False:
        return fmt.get("missingText","—")
    kind = renderer.opt.get("type")
    text = render(value, fmt, kind in ("rangeArea","rangeBar") or "low" in info and "high" in info)
    if kind == "histogram" and direct(renderer) and "bounds" in info:
        left, right = info["bounds"]
        lo, hi = (render(x, {"_source": True}) for x in (left, right))
        if lo == hi:
            lo, hi = repr(left), repr(right)
        end = "]" if info.get("rightClosed") else ")"
        return f"[{lo}, {hi}{end}  {text}"
    if kind=="boxplot":
        if info.get("approximate"):
            text = renderer.opt.get("approximationLabel","≈ ")+text
        if info.get("count") is not None:
            text += "  "+renderer.opt.get("countLabel","n=")+str(info["count"])
    return text


def missing_at(chart, renderer, coord, anchor, local):
    """只在配置缺测文案后读取显式空行。没有该横坐标的其他采样率系列不补空行。"""
    if not enabled(chart,renderer) or "missingText" not in settings(chart,renderer,{}):
        return None
    from .core import parse_data_point
    kind = renderer.opt.get("type","line")
    if kind not in ("line","scatter","effectScatter","bar","rangeArea") or not isinstance(coord,GridCoord):
        return None
    rows = renderer.data_view()
    if not len(rows):
        return None
    axis = coord.x_axis
    index = local + axis.window_offset()
    if kind == "rangeArea":
        values = renderer._rows
        if axis.type != "category":
            from bisect import bisect_left
            k = bisect_left(renderer._x_keys, anchor)
            if k >= len(renderer._x_keys) or not _near(renderer._x_keys[k], anchor):
                if not k or not _near(renderer._x_keys[k-1], anchor):
                    return None
                k -= 1
            index = renderer._lookups[k]
        if not 0 <= index < len(values):
            return None
        _, x, y, _ = values[index]
    elif getattr(rows,"ndim",0)==2 and rows.dtype.kind in "iuf" and axis.type != "category":
        if hasattr(renderer, "_nearest_row"):
            low, high = sorted((axis.vmin, axis.vmax))
            index = renderer._nearest_row(rows, low, high, anchor)
        if index is None or not 0 <= index < len(rows):
            return None
        x,y = parse_data_point(rows[index],index)
    elif axis.type != "category" and isinstance(rows,list):
        for index, row in enumerate(rows):
            x, y = parse_data_point(row,index)
            if isinstance(x, Real) and _near(x,anchor):
                break
        else:
            return None
    else:
        if not 0 <= index < len(rows):
            return None
        x,y = parse_data_point(rows[index],index)
    if y is not None:
        return None
    if axis.type=="category":
        if axis.local_index(x)!=local:
            return None
    elif not isinstance(x,Real) or not _near(x,anchor):
        return None
    return dict(x=x,value=None,dataIndex=index,series=renderer.name,missing=True)


def _near(value, anchor):
    from math import ulp
    return abs(value-anchor)<=max(1.e-12,ulp(float(anchor))*2)
