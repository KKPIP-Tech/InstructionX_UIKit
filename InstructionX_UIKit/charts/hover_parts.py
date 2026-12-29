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
            chart.tooltip._show_hover(pos, item_lines(chart, r, hit), marker_pos=hit["pos"], active_row=0)
            return True
    for component in reversed(chart._components):
        if type(component) is not MarkLineComponent or not component._visible():
            continue
        hit = component.hit_test(pos)
        if not hit:
            continue
        r = component._renderer()
        from .links import target
        match = target(chart, pos, tolerant=True)
        rows, active, marker = [], None, None
        horizontal = hit["orient"] == "h"
        actual = None
        if chart.tooltip.trigger == "axis":
            chart._tooltip_axis(pos)
            rows = list(chart.tooltip._lines)
            marker, active = chart.tooltip._marker_pos, chart.tooltip._active_row
            if horizontal:
                actual = _at_column(chart, pos, r)
        elif match:
            layer, sample = match
            rows = item_lines(chart, layer, sample)
            marker = sample.get("pos")
            if layer is r and horizontal:
                actual = sample
                if marker is None:
                    column = _at_column(chart, pos, r)
                    if column and column.get("dataIndex") == sample.get("dataIndex"):
                        marker = column.get("pos")
            if marker is not None and rows[0][0] is not None:
                active = 0
        elif horizontal and r.opt.get("type", "line") in ("bar", "pictorialBar", "line"):
            actual = _at_column(chart, pos, r)
            if actual:
                marker = actual.get("pos")
                c = component._coord()
                if c.x_axis.type == "category":
                    i = int(c.invert_x(pos))
                    labels = c.x_axis.categories
                    if 0 <= i < len(labels):
                        rows.append((None, "", str(labels[i])))
                if marker is not None:
                    active = len(rows)
                rows.append((swatch(r, actual), r.name, value_text(chart, r, actual)))
        config = settings(chart, r, hit) if horizontal else {}
        if not horizontal and isinstance(component._coord(), GridCoord):
            config = {"unit": component._coord().x_axis.opt.get("unit") or ""}
        axis = "y" if horizontal else "x"
        # 未命名的零轴和截止频率也要区分于同色的系列数值。
        label = hit["label"] or axis
        rows.append((hit["color"], label, render(hit["value"], config)))
        if actual and isinstance(actual.get("value"), Real) and isinstance(hit["value"], Real):
            diff = float(actual["value"])-float(hit["value"])
            rows.append((None, "Δ", ("+" if diff > 0 else "") + render(diff, config)))
        chart.tooltip._show_hover(pos, rows, marker_pos=marker, active_row=active)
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
            chart.tooltip._show_hover(pos, rows, marker_pos=marker, active_row=active)
            return


def _panel(chart, pos, text, color=None):
    """辅助控件不绘制数据十字线。长标题在图内折行。"""
    from PySide6.QtGui import QFontMetricsF
    from .axes import chart_font
    from ..theme import T
    fm = QFontMetricsF(chart_font(T("font.xs")))
    limit = max(1, int(chart.width() - 42))
    rows = []
    bound = max(1, int(chart.height() / (fm.height()+3)) + 1)
    for part in str(text).splitlines():
        while part and len(rows) < bound:
            n = min(len(part), limit)
            if fm.horizontalAdvance(part[:n]) > limit:
                lo, hi = 1, n
                while lo < hi:
                    mid = (lo+hi+1)//2
                    if fm.horizontalAdvance(part[:mid]) <= limit:
                        lo = mid
                    else:
                        hi = mid-1
                n = lo
            rows.append((color if not rows else None, "", part[:n]))
            part = part[n:]
    chart.tooltip._show_hover(pos, rows, crosshair=False)
    return True


def controls(chart, pos):
    from ..i18n import tr
    from .interact import ChartTimeline, ToolboxComponent, DataZoomComponent
    if chart.legend.shown:
        name = chart.legend.hit_test(pos)
        if name is not None:
            return _panel(chart, pos, name, chart.legend._item_color(name))
    if chart.title.text and pos.y() < chart.title.height():
        from PySide6.QtGui import QFontMetricsF
        from .axes import chart_font
        from ..theme import T
        title = chart.title
        if (QFontMetricsF(chart_font(T("font.title.md"), T("font.weight.semibold"))).horizontalAdvance(
                title.text) > chart.width()-16 or
                QFontMetricsF(chart_font(T("font.sm"))).horizontalAdvance(title.subtext) > chart.width()-16):
            return _panel(chart, pos, title.text+"\n"+title.subtext)
    for comp in reversed(chart._components):
        if type(comp) is ChartTimeline and comp._node_pts:
            if comp._play_rect.adjusted(-3,-3,3,3).contains(pos):
                return _panel(chart, pos, tr(chart, "chart.pause" if comp.playing else "chart.play"))
            i = min(range(len(comp._node_pts)), key=lambda j: abs(comp._node_pts[j].x()-pos.x()))
            d = pos-comp._node_pts[i]
            if d.x()**2 + d.y()**2 <= 100 or (
                    comp._band.contains(pos) and d.y()>=8 and abs(d.x())<=40):
                return _panel(chart, pos, comp.labels[i])
        elif type(comp) is ToolboxComponent:
            keys = {"saveAsImage":"chart.save", "dataZoom":"chart.toggle_zoom", "restore":"chart.restore"}
            for name, rect in comp._buttons:
                if rect.adjusted(-2,-2,2,2).contains(pos):
                    features = comp.opt.get("feature")
                    options = features.get(name) if isinstance(features, dict) else None
                    title = options.get("title") if isinstance(options, dict) else None
                    return _panel(chart, pos, title or tr(chart, keys[name]))
        elif type(comp) is DataZoomComponent and comp.has_slider and not comp._track.isNull():
            if comp._track.adjusted(-5,-7,5,7).contains(pos):
                return _panel(chart, pos, f"{comp.start:.1f}% – {comp.end:.1f}%")
    return False
