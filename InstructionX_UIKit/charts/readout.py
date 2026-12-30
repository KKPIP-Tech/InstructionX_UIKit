# -*- coding: utf-8 -*-
"""值的展示与原始数据解耦。轴提示、键盘读数和表格复用同一格式。"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real

import numpy as np
from PySide6.QtGui import QColor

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
            significant = config.get("_significant",12)
            return f"{number:.{significant}g}" if number else "0"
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


def swatch(renderer, info):
    """优先采用命中图元实际使用的颜色。留给调用方的颜色副本不共享画刷状态。"""
    color = info.get("color")
    kind = renderer.opt.get("type","line")
    scale = getattr(renderer, "_readout_scale", None)
    if scale is not None and color is None and info.get("value") is not None:
        value = info["value"]
        if kind == "vectorField":
            value = (float(np.linalg.norm(value)) if renderer.opt.get("colorBy","magnitude")=="magnitude"
                     else None)
        if kind == "contour" and not renderer.opt.get("filled"):
            value = info.get("level",value)
            color = (renderer.opt.get("lineStyle") or {}).get("color")
        if isinstance(value, Real) and isfinite(value) and color is None:
            color = scale.color(value)
    if color is None and kind in ("line","lines"):
        style = renderer.opt.get("lineStyle") or {}
        color = style.get("color")
        if style.get("thresholds") and renderer.chart._option.get("chartStyle") and isinstance(info.get("value"),Real):
            c = renderer.chart.coord_for(renderer.opt)
            y = c.y_axis.map(info["value"], c.plot.bottom(), c.plot.top())
            for limit, shade in style["thresholds"]:
                if y <= c.y_axis.map(limit, c.plot.bottom(), c.plot.top()):
                    color = shade
    if color is None and kind in ("candlestick","bar") and "up" in info:
        from ..theme import T
        up = info["up"]
        color = renderer.opt.get("colorUp" if up else "colorDown") or T("color.danger" if up else "color.success")
    if color is None and kind in ("bar","pictorialBar") and isinstance(info.get("value"), Real):
        if renderer.chart._option.get("chartStyle"):
            style = renderer.opt.get("itemStyle") or {}
            color = style.get("positiveColor" if info["value"]>0 else "negativeColor")
    if color is None and kind == "statusTimeline" and hasattr(renderer, "_state_colors"):
        color = renderer._state_colors.get(info.get("state"))
    if color is None and kind in ("scatter","effectScatter") and getattr(renderer, "_scatter_scale", None):
        v = info.get("value")
        if renderer.opt["colorScale"].get("dimension",1)!=1:
            i = info.get("dataIndex")
            v = renderer._third_dim(renderer.data_view()[i]) if i is not None else None
        if isinstance(v, Real):
            color = renderer._scatter_scale.color(v)
    from .primitives import Ramp
    if isinstance(color, Ramp) and color.stops:
        color = color.stops[0][1]
    if isinstance(color, (QColor, str)):
        resolved = QColor(color)
        if resolved.isValid():
            return resolved
    return QColor(renderer.color())


def _source_name(renderer, info):
    if renderer.opt.get("type", "line") in ("line","scatter","effectScatter","bar","pictorialBar"):
        i = info.get("dataIndex")
        if isinstance(i, (int, np.integer)):
            data = renderer.data_view()
            if 0 <= i < len(data) and isinstance(data[i], Mapping):
                return str(data[i].get("name") or "")
    return ""


def item_name(chart, renderer, info, value):
    """单项读数显示实际分类。多组共用分类或横轴时保留系列身份。"""
    series = str(info.get("series") or renderer.name or "")
    name = str(info.get("name") or "")
    kind = renderer.opt.get("type", "line")
    source = _source_name(renderer, info)
    if source and name in ("", series):
        name = source
    elif source and source != name and kind in ("bar","pictorialBar"):
        name = " · ".join((name, source))
    if renderer.opt.get("chartMode") in ("profile","samples","smith","ternary") and (
            callable(getattr(renderer, "tooltip_value", None))
            and "valueFormat" not in renderer.opt and "valueFormat" not in chart.tooltip.opt):
        return " · ".join(dict.fromkeys(filter(None,(series, name))))
    if kind in ("line", "scatter", "effectScatter", "bar", "pictorialBar", "rangeBar", "waterfall",
                "boxplot", "candlestick", "rangeArea", "errorBar", "bullet", "eventRaster"):
        c = chart.coord_for(renderer.opt)
        if isinstance(c, GridCoord):
            x = info.get("lane") if kind=="eventRaster" else info.get("category", info.get("x"))
            axis = c.y_axis if c._horizontal_bars else c.x_axis
            if x is not None and (axis.type == "category" or kind in ("scatter","effectScatter","line")):
                from .series_cartesian import _axis_label
                if name in ("", series, str(x)):
                    name = str(_axis_label(axis, x))
                    if axis.type == "value" and not hasattr(axis, "label"):
                        name = render(x, {"unit": str(axis.opt.get("unit") or "")})
            if name and name != series and series and (
                    len(chart._series)>1 or kind in ("line","scatter","effectScatter")):
                return f"{series} · {name}"
    if kind in ("line","scatter","effectScatter") and name in ("",series):
        angle = getattr(chart.coord_for(renderer.opt), "angle_axis", None)
        if angle is not None and "x" in info:
            from .series_cartesian import _axis_label
            return " · ".join(filter(None, [series,str(_axis_label(angle,info["x"]))]))
    if name and (not series or not str(value).startswith(name + " ")):
        return name
    return series


def item_lines(chart, renderer, info):
    value = value_text(chart, renderer, info)
    kind = renderer.opt.get("type")
    if kind in ("graph", "tree") and info.get("hasValue") is False:
        return [(swatch(renderer, info), "", info["name"] or renderer.name)]
    if kind == "themeRiver" and "x" in info and hasattr(renderer, "_times"):
        if not value.startswith(str(info["x"]) + " "):
            return [(None, "", str(info["x"])), (swatch(renderer, info), info["name"], value)]
    if kind == "parallel" and hasattr(renderer, "_axes") and "value" in info:
        axes = chart._option.get("parallelAxis") or renderer._axes
        title = str(info.get("name") or renderer.name)
        if renderer.name and not title.startswith(renderer.name):
            title = " · ".join((renderer.name, title))
        rows = [(swatch(renderer, info), "", title)]
        fmt = settings(chart, renderer, info)
        for j, desc in enumerate(renderer._axes):
            i = desc.get("index",j)
            if i < len(info["value"]):
                label = axes[i].get("name") if i < len(axes) and isinstance(axes[i], Mapping) else None
                rows.append((None, str(label or desc.get("name") or i+1), render(info["value"][i],fmt)))
        return rows
    if kind == "radar" and hasattr(renderer, "_indicators") and "comparisons" not in info:
        fmt = settings(chart, renderer, info)
        rows = [(swatch(renderer, info), "", info["name"])]
        for axis, sample in zip(renderer._indicators, info["value"]):
            rows.append((None, axis["name"], render(sample, fmt)))
        return rows
    if kind == "radar" and "comparisons" in info and hasattr(renderer, "_group_colors"):
        fmt = settings(chart, renderer, info)
        title = str(info.get("name") or renderer.name)
        rows = [(None, "", title)] if title else []
        for color, (group, sample) in zip(renderer._group_colors, info["comparisons"]):
            rows.append((QColor(color), group, render(sample, fmt)))
        return rows
    if kind == "pie":
        progress = renderer.opt.get("progress")
        if (chart._option.get("chartStyle") and renderer.opt.get("progressFrame")
                and isinstance(progress, dict) and "ratio" in progress):
            ratio = progress["ratio"]
            pct = "—" if ratio is None else f"{ratio:.1%}"
            value = f"{format_value(progress['value'])} / {format_value(progress['target'])}  {pct}"
        elif ("percent" in info and "valueFormat" not in chart.tooltip.opt
              and "valueFormat" not in renderer.opt and not callable(getattr(renderer,"tooltip_value",None))):
            value += f'   ·   {info["percent"]:.1f}%'
    elif kind == "lines" and info.get("value") is None and "coords" in info:
        a, b = info["coords"]
        value = " → ".join("(" + ", ".join(map(format_value, pt)) + ")" for pt in (a, b))
    return [(swatch(renderer, info), item_name(chart, renderer, info, value), value)]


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
    if kind == "bar" and renderer.opt.get("stack") in ("population","percent"):
        i = info.get("dataIndex")
        data = renderer.data_view()
        row = data[i] if isinstance(i, int) and 0<=i<len(data) else None
        if isinstance(row, Mapping) and "rawValue" in row:
            if renderer.opt["stack"]=="population" and "difference" in row:
                value = row["rawValue"]
            elif ("percent" in row and "denominator" in row
                  and "valueFormat" not in chart.tooltip.opt and "valueFormat" not in renderer.opt):
                return render(row["percent"],{"unit":"%"}) + "   ·   " + render(row["rawValue"],fmt)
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


def polar_rows(view, coord, pos):
    """沿最近方位比较各组原始读数。中心没有唯一方位，交还图元命中处理。"""
    from math import atan2, hypot, tau
    from .links import point_distance
    from .series_cartesian import _category_point

    axis = coord.angle_axis
    dx, dy = pos.x() - coord.center.x(), pos.y() - coord.center.y()
    radius = hypot(dx, dy)
    count = len(axis.categories)
    if axis.type != "category" or not count or not 0 < radius <= coord.radius + 1:
        return False
    index = int((atan2(dx, -dy) % tau) * count / tau + .5) % count
    lines = [(None, "", str(axis.categories[index]))]
    distance = float("inf")
    marker = active = None
    for renderer in view._series:
        if (not renderer.visible or view.coord_for(renderer.opt) is not coord
                or renderer.opt.get("type", "line") not in ("line","scatter","effectScatter")
                or renderer.opt.get("chartMode")):
            continue
        sample = _category_point(renderer.data_view(), axis, index)
        if sample is None:
            continue
        x, y, row = sample
        if y is None or not isfinite(y):
            continue
        info = {"x": x, "value": y, "dataIndex": row, "pos": coord.map_point(x, y)}
        gap = point_distance(pos, info)
        if gap <= distance:
            distance, marker, active = gap, info["pos"], len(lines)
        title = renderer.name
        name = _source_name(renderer, info)
        if name and name != title and name != axis.categories[index]:
            title = " · ".join(filter(None, (title, name)))
        lines.append((swatch(renderer, info), title, value_text(view, renderer, info)))
    if active is None:
        return False
    view.tooltip._show_hover(pos, lines, marker_pos=marker, active_row=active)
    return True


def axis_rows(view, coord, pos, candidates, numeric, anchor):
    """只汇总同一横坐标。比较屏幕距离，双纵轴也不直接比较两个不同量纲的数值。"""
    from .links import measured_hit, point_distance
    from .series_field import FieldLayer, MeshField

    selected = None
    best = focus = None
    rows = []
    for renderer, info in candidates:
        if isinstance(renderer, (FieldLayer, MeshField)):
            rows.append((renderer, info, None, None))
            continue
        x = info.get("x") if numeric else None
        slot = x if isinstance(x, Real) else None
        point = info.get("pos")
        distance = point_distance(pos, info)
        # 稀疏曲线的端点可能离鼠标很远。用所见笔画选系列，数值继续来自原始采样。
        rank = (2, distance)
        kind = renderer.opt.get("type", "line")
        if not info.get("missing") and kind in ("line","scatter","effectScatter"):
            match = measured_hit(view, renderer, pos, axis=True)
            if match and match[0] is not None:
                delta, hit = match
                # 横坐标重复时区分同一列的不同纵坐标，非重复点沿用原始数据反查。
                if (slot is not None and hit.get("x") == slot
                        and point_distance(pos, hit) < distance and point_distance(pos, hit)<=100):
                    info, point = hit, hit["pos"]
                # 远离图元时仍按邻近横坐标选列，再比较同列曲线。不能拿异步采样
                # 的远端点挤掉当前列，也不能用一个倾斜线段的端点来比曲线距离。
                rank = (0 if delta <= 100. else 2, delta)
        elif info.get("rect") is not None and info["rect"].contains(pos):
            rank = (1, 0.)
        if slot is not None:
            px = coord.x_axis.map(slot, coord.plot.left(), coord.plot.right())
            gap = abs(px-pos.x())
            # 精确指向缺测行时保留缺测文字，不能借用相邻时刻的数据。
            score = ((-1,0.) if info.get("missing") and _near(slot,anchor)
                     else rank if rank[0]==0 else (2,gap))
            key = score, gap, slot
            if best is None or key < best:
                best, selected = key, slot
        rows.append((renderer, info, rank, slot))

    lines = []
    marker = active = None
    for renderer, info, rank, slot in rows:
        if selected is not None and slot is not None and slot != selected:
            continue
        color = swatch(renderer, info)
        point = info.get("pos")
        if (rank is not None and point is not None
                and (not isinstance(coord,GridCoord) or coord.plot.contains(point))
                and (focus is None or rank <= focus)):
            focus, marker, active = rank, point, len(lines)
        label = str(info.get("series") or renderer.name)
        source = _source_name(renderer, info)
        if source and source != label and source != info.get("x") and source != info.get("name"):
            label = " · ".join(filter(None, (label,source)))
        lines.append((color, label, value_text(view, renderer, info)))
    return lines, selected, marker, active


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
