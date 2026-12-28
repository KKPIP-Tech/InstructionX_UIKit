# -*- coding: utf-8 -*-
"""按提交版本导出原始行、视窗内的数据和当前几何的聚合结果。"""

from copy import deepcopy
from math import isfinite
from numbers import Real

import numpy as np

from .axes import GridCoord
from .core import parse_data_point
from .data import NumericBuffer, _series_position
from .extensions import direct, native
from .field_data import Field


def _copy(value):
    if isinstance(value, NumericBuffer):
        return value.to_list()
    return deepcopy(value)


def _bounds(axis):
    if axis.type == "category":
        first = axis.window_offset()
        return first, first + axis._band_count() - 1
    return (axis.vmin, axis.vmax) if axis.vmin <= axis.vmax else (axis.vmax, axis.vmin)


def _contains(axis, value):
    if axis.type == "category":
        return value is not None and (not isinstance(value, Real) or isfinite(value)) and (
            0 <= axis.local_index(value) < axis._band_count())
    lo,hi = _bounds(axis)
    return isinstance(value, Real) and lo <= value <= hi


def _overlap(axis, a, b):
    lo,hi = _bounds(axis)
    return a is not None and b is not None and a <= hi and b >= lo


def _row_inside(r, c, i, row):
    """保留窗口内的缺测项，不用绘制采样或插值点代替原始行。"""
    kind = r.opt.get("type")
    a, b = c.x_axis, c.y_axis
    data = row.get("value") if isinstance(row, dict) else row
    if kind == "vectorField" and isinstance(row, dict) and data is None:
        return _contains(a, row.get("x")) and _contains(b, row.get("y"))
    if kind in ("rangeArea", "rangeBar", "errorBar"):
        if kind == "rangeBar" and c._horizontal_bars:
            a, b = b, a
        if data is None and isinstance(row, dict):
            data = (row.get("x", i), row.get("low"), row.get("high"))
        if data is None:
            return _contains(a, i)
        lo, hi = data[-2:]
        return _contains(a, data[0]) and (lo is None or hi is None or _overlap(b, lo, hi))
    if kind in ("candlestick", "boxplot"):
        if data is None:
            return _contains(a, i)
        n = 4 if kind == "candlestick" else 5
        if not isinstance(data, (list, tuple, np.ndarray)) or len(data) < n:
            return _contains(a, i)
        x = data[0] if len(data) > n else i
        if (kind=="boxplot" and getattr(r,"_box_style",False) and isinstance(row,dict)
                and any(_contains(b,y) for y in row.get("outliers",()))):
            return _contains(a,x)
        lo, hi = data[-2:] if n == 4 else (data[-5], data[-1])
        return _contains(a, x) and (lo is None or hi is None or _overlap(b, lo, hi))
    if kind == "histogram":
        if r.opt.get("binMode") == "samples":
            edges = r.opt["edges"]
            return _contains(a, data) and edges[0] <= data <= edges[-1]
        return _overlap(a, data[0], data[1])
    if kind in ("bar", "pictorialBar") and c._horizontal_bars:
        a, b = b, a
    x, y = parse_data_point(row, i)
    if kind == "heatmap" and isinstance(data, (list, tuple, np.ndarray)) and len(data) >= 2:
        x, y = data[:2]
    return _contains(a, x) and (y is None or _contains(b, y))


def _grid_values(c, field):
    """物理坐标按样本中心筛选。输出保留原始数组的行、列号及有效位。"""
    xmin,xmax = _bounds(c.x_axis)
    ymin,ymax = _bounds(c.y_axis)
    if isinstance(field, Field):
        x, y = field.world(field.x[None, :], field.y[:, None])
        mask = ((x >= xmin) & (x <= xmax)
                & (y >= ymin) & (y <= ymax))
        j, i = np.nonzero(mask)
        col, row = field.source(i, j)
        order = np.lexsort((col, row))
        j, i = j[order], i[order]
        indices = np.column_stack((row[order], col[order]))
        xy = np.column_stack((x[j, i], y[j, i]))
    else:
        j, i = np.nonzero(((field.t >= xmin) & (field.t <= xmax))[:, None] &
                          ((field.f >= ymin) & (field.f <= ymax))[None, :])
        indices = np.column_stack((j, i))
        xy = np.column_stack((field.t[j], field.f[i]))
    return dict(sourceIndices=indices, coordinates=xy, valid=field.valid[j, i],
                data=field.values[j, i], selection="sampleCenters")


def _hits(r):
    for path, info in r._hits:
        # 六边形入桶前已按样本原点裁剪。边界样本所属桶可能刚好与绘图区相切。
        if (r.opt.get("type") == "hexbin" or path.boundingRect().intersects(r._geometry.plot)
                or r._geometry.plot.contains(info["pos"])):
            yield info


def _subset(r, data):
    c = r.chart.coord_for(r.opt)
    kind = r.opt.get("type")
    layer = direct(r)
    domain = {}
    if isinstance(c, GridCoord) and (not layer or r.grid):
        domain = dict(xRange=_bounds(c.x_axis), yRange=_bounds(c.y_axis))
        if layer:
            f = getattr(r, "_field", None)
            if kind == "spectrogram":
                f = getattr(r, "_spectrum", None)
            if isinstance(f, Field) or kind == "spectrogram" and f is not None:
                return {**domain, **_grid_values(c, f)}
    if kind == "vectorField" and isinstance(data, dict) and "stations" in data:
        data = data["stations"]
    if not isinstance(data, (list, np.ndarray, tuple, NumericBuffer)):
        return dict(selection="object", data=_copy(data), **domain)
    if kind in ("map","heatmap") and native(kind) and hasattr(r,"_cell_rows"):
        ids = sorted(r._cell_rows)
    elif domain and layer and kind == "hexbin":
        # 复用有限值和视窗筛选后的原行号。空绘图区没有分桶，也不沿用上一帧。
        cells = r._hits
        ids = []
        if cells:
            ids = list(range(len(cells.codes))) if cells.ids is None else cells.ids.tolist()
    elif domain and layer and kind in {"eventRaster", "statusTimeline", "gantt", "footprint",
                                     "volumeProfile", "renko", "beeswarm"}:
        ids = sorted({int(i) for hit in _hits(r) for i in hit.get("sourceIndices", [hit["index"]])
                      if 0 <= i < len(data)})
    elif domain and (layer or native(kind)) and kind in {
            "line", "scatter", "effectScatter", "bar", "pictorialBar", "candlestick", "boxplot",
            "heatmap", "rangeArea", "rangeBar", "errorBar", "histogram", "vectorField"} and (
            r.opt.get("chartMode") not in ("smith", "ternary", "rose", "correlation")):
        ids = [i for i, row in enumerate(data) if _row_inside(r, c, i, row)]
    else:
        # 非直角坐标或未知插件不臆测字段含义，保留完整的逻辑对象。
        return dict(data=_copy(data), selection="series", **domain)
    values = data[ids] if isinstance(data, np.ndarray) else [_copy(data[i]) for i in ids]
    return dict(selection="rows", sourceIndices=ids, data=values, **domain)


def _summary(r):
    if hasattr(r,"_quote_groups"):
        from .financial import make_info
        c = r.chart.coord_for(r.opt)
        groups = [make_info(r,c,part) for part in r._quote_groups]
        for entry in groups:
            entry.pop("pos")
        return dict(selection="buckets",count=len(groups),data=_copy(groups))
    if direct(r) and r.opt.get("type") in {
            "hexbin", "histogram", "eventRaster", "footprint", "volumeProfile", "marimekko",
            "upset", "beeswarm", "renko"}:
        groups = [{k: _copy(v) for k, v in hit.items() if k not in ("pos", "series")}
                  for hit in _hits(r)]
        return dict(selection="buckets", count=len(groups), data=groups)
    sample = _subset(r, _input(r)[1])
    data = sample["data"]
    if sample["selection"] == "object":
        return dict(selection="object", count=int(data is not None))
    out = dict(selection="summary", count=len(data))
    if sample["selection"] == "sampleCenters":
        selected = data[sample["valid"]]
        out["validCount"] = len(selected)
        if len(selected):
            out.update(minimum=selected.min(axis=0).tolist(), maximum=selected.max(axis=0).tolist())
    elif r.opt.get("type") in ("line", "bar", "pictorialBar", "scatter", "effectScatter"):
        lo, hi, valid = float("inf"), float("-inf"), 0
        for i, row in enumerate(data):
            _, y = parse_data_point(row, i)
            if y is not None:
                lo, hi, valid = min(lo, y), max(hi, y), valid+1
        out["validCount"] = valid
        if valid:
            out.update(minimum=lo, maximum=hi)
    return out


def _input(r):
    opt = r.opt
    index = r._series_index
    if "fieldRef" in opt and direct(r):
        from .series_field import _source
        entries = r.chart._option["series"]
        opt = _source(opt, entries)
        index = next(i for i, row in enumerate(entries) if row is opt)
    return index, opt.get("data", opt.get("nodes", []))


def snapshot(chart, scope, series):
    if scope not in ("raw", "visible", "summary"):
        raise ValueError("scope 必须为 raw、visible 或 summary")
    renderers = chart.series_renderers
    if series is not None:
        i = _series_position(renderers, series)
        if i < 0:
            raise KeyError(series)
        renderers = (renderers[i],)
    if scope != "raw":
        chart._layout_all()
    result = []
    for r in renderers:
        if scope != "raw" and not r.visible:
            continue
        index, data = _input(r)
        item = dict(name=r.name, type=r.opt.get("type"), seriesIndex=r._series_index,
                    sourceGeneration=chart._frames.source_generation(index),
                    sourceSeriesIndex=index, visible=r.visible,
                    revision=chart._frames.version(index, r._stream_revision),
                    sourceOffset=chart._frames.offset(index))
        if scope == "summary":
            item.update(_summary(r))
        elif scope == "visible":
            item.update(_subset(r, data))
        else:
            item.update(data=_copy(data), selection="raw")
        if scope != "summary" and "links" in r.opt:
            item["links"] = _copy(r.opt["links"])
        result.append(item)
    return dict(scope=scope, generation=chart._frames.display_generation(),
                lastFrame=chart._frames.display_frame(), series=result)
