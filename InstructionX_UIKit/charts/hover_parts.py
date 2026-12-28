# -*- coding: utf-8 -*-
"""图表标注与辅助控件的读数，数据点和标注共用格式设置。"""

from numbers import Real

from .axes import GridCoord
from .readout import item_lines, render, settings, swatch, value_text


def _at_column(chart, pos, layer):
    """在所属面板取原始值。参考线不是实际样本，不为缺测填值。"""
    c = chart.coord_for(layer.opt)
    if not isinstance(c, GridCoord) or not c.plot.contains(pos) or c._horizontal_bars:
        return None
    x = c.invert_x(pos)
    if c.x_axis.type == "category":
        return layer.value_at_index(int(x))
    lookup = getattr(layer, "_nearest_value", None)
    return lookup(c, x) if lookup else None


def annotation(chart, pos):
    """标注点的旗标与原始点共用锚点。跨系列时只与标注所属系列比较。"""
    from .components import MarkLineComponent, MarkPointComponent
    for component in reversed(chart._components):
        if type(component) is not MarkPointComponent or not component._visible():
            continue
        hit = component.hit_test(pos)
        if hit:
            r = component._renderer()
            chart.tooltip.show_at(pos, item_lines(chart, r, hit), marker_pos=hit["pos"], active_row=0)
            return True
    for component in reversed(chart._components):
        if type(component) is not MarkLineComponent or not component._visible():
            continue
        hit = component.hit_test(pos)
        if not hit:
            continue
        r = component._renderer()
        rows = []
        actual = _at_column(chart, pos, r) if hit["orient"] == "h" else None
        marker = None
        if actual:
            marker = actual.get("pos")
            c = component._coord()
            if c.x_axis.type == "category":
                i = int(c.invert_x(pos))
                labels = c.x_axis.categories
                if 0 <= i < len(labels):
                    rows.append((None, "", str(labels[i])))
            rows.append((swatch(r, actual), r.name, value_text(chart, r, actual)))
        active = len(rows)-1 if marker is not None else None
        config = settings(chart, r, hit) if hit["orient"] == "h" else {}
        rows.append((hit["color"], hit["label"], render(hit["value"], config)))
        if actual and isinstance(actual.get("value"), Real) and isinstance(hit["value"], Real):
            diff = float(actual["value"])-float(hit["value"])
            rows.append((None, "Δ", ("+" if diff > 0 else "") + render(diff, config)))
        chart.tooltip.show_at(pos, rows, marker_pos=marker, active_row=active)
        return True
    return False


def area(chart, pos):
    """区间填充在数据背后，不遮挡实际命中项。"""
    from .components import MarkAreaComponent
    for component in reversed(chart._components):
        if type(component) is not MarkAreaComponent or not component._visible():
            continue
        hit = component.hit_test(pos)
        if hit:
            tooltip = chart.tooltip
            rows = list(tooltip._lines)
            marker, active = tooltip._marker_pos, tooltip._active_row
            r = component._renderer()
            if not rows and (sample := _at_column(chart, pos, r)):
                marker = sample.get("pos")
                if marker is not None:
                    active = 0
                name = sample.get("name") or r.name
                c = component._coord()
                if c.x_axis.type == "category":
                    i = int(c.invert_x(pos))
                    if 0 <= i < len(c.x_axis.categories):
                        name = " · ".join(filter(None, (r.name, str(c.x_axis.categories[i]))))
                rows.append((swatch(r, sample), name, value_text(chart, r, sample)))
            rows.append((None, hit["label"], " – ".join(map(str, hit["bounds"]))))
            chart.tooltip.show_at(pos, rows, marker_pos=marker, active_row=active)
            return
